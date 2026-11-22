"""Pipeline: load -> clean -> rules -> shape (hiding personal columns is the last step, logged under "columns"), driven only by a RunConfig and today's date.

Inside clean the order is: blank tokens, extra spaces, leave-out rows (logged under "shape"),
saved spelling merges, blank-means-something, copies, fills, empty columns, unusual values.

Same files + same settings + same `today` always give the same table and the same change log.
A choice that points at a column the file does not have is skipped and listed in `RunResult.skipped`
(a settings file saved last month must never crash on this month's file).

Choices that only matter for later analysis or display are stored in the settings but not applied
here: `fy` (financial year start), `numfmt` (how big numbers are shown), `sensitive` (how sensitive
columns may be used in analysis). Nothing in the table changes for them.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import ValidationError

from . import clean, rules as rules_mod, tidy
from .errors import LoadError
from .load import inspect_file, join_tables, load_table
from .options import _key_columns
from .packs import blank_token_scope, load_pack, never_fill_columns
from .parsing import parse_number_series
from .profile import Profile, profile_table
from .types import Change, OptionGroup, RowFilter, RunConfig, StageId, rule_problem

STAGE_ORDER: list[StageId] = ["upload", "columns", "clean", "rules", "shape"]
SETTINGS_VERSION = 1
# The only methods allowed on never-fill columns: they do not invent values.
_SAFE_FOR_NEVER_FILL = {"review", "keep", "drop", "lookup"}  # lookup copies an exact listed value
_TIMEZONES = {"ist": "Asia/Kolkata"}


@dataclass
class RunResult:
    df: pd.DataFrame
    changes: dict[StageId, list[Change]]
    rows_in: int
    rows_out: int
    skipped: list[str]
    renamed: dict[str, str] = field(default_factory=dict)   # old column name -> new simple name


@dataclass
class Mismatch:
    kind: Literal["missing", "new", "new_personal", "type_changed"]
    column: str
    detail: str


def _as_list(v) -> list[str]:
    if v is None:
        return []
    return [v] if isinstance(v, str) else list(v)


class _Run:
    def __init__(self, config: RunConfig, today: date):
        self.cfg = config
        self.today = today
        self.pack = load_pack(config.pack)
        self.ch = config.choices
        self.changes: dict[StageId, list[Change]] = {s: [] for s in STAGE_ORDER}
        self.skipped: list[str] = []
        self.new_personal: list[str] = []
        self.renamed: dict[str, str] = {}

    def log(self, stage: StageId, changes: list[Change]) -> None:
        self.changes[stage].extend(changes)

    def skip(self, what: str, column: str, why: str = "column not found") -> None:
        self.skipped.append(f"Skipped '{what}' for {column}: {why}")

    def has(self, df: pd.DataFrame, what: str, column: str) -> bool:
        if column in df.columns:
            return True
        self.skip(what, column)
        return False

    def try_step(self, what: str, column: str, fn, df: pd.DataFrame, stage: StageId):
        """Run one stage function; a ValueError (missing column etc.) becomes a skip, not a crash."""
        try:
            out, ch = fn(df)
        except ValueError as e:
            self.skip(what, column, str(e))
            return df
        self.log(stage, ch)
        return out

    # ---- upload
    def load(self, files: list[Path]) -> tuple[pd.DataFrame, int]:
        if not 1 <= len(files) <= 2:
            raise ValueError("Please give one or two files to work on.")
        ch = self.ch
        drop_junk = ch.get("junk", "drop") != "keep"
        df, changes = self._load_first(files[0], drop_junk)
        self.log("upload", changes)
        if len(files) == 2:
            right, rch = load_table(files[1], drop_junk=drop_junk)
            # Rows dropped from the second file are not rows of the joined table, so they are not counted.
            self.log("upload", [c.model_copy(update={"rows_removed": 0}) for c in rch])
            on = [c.strip() for c in str(ch.get("join", "")).split(",") if c.strip()]
            if on and all(c in df.columns and c in right.columns for c in on):
                df, jch, _ = join_tables(df, right, on, ch.get("joinHow", "left"))  # type: ignore[arg-type]
                self.log("upload", jch)
            else:
                self.skipped.append("Skipped 'Join the two files': the column to join on was not chosen "
                                    "or is not in both files, so only the first file is used")
        removed = sum(c.rows_removed for c in self.changes["upload"])
        # Columns the settings do not know about that look personal are hidden like the known ones.
        unknown = [c for c in df.columns if c not in self.cfg.roles]
        if unknown:
            self.new_personal = profile_table(df[unknown]).personal
        return df.reset_index(drop=True), len(df) + removed

    def _load_first(self, path: Path, drop_junk: bool):
        """Load the main file. "Find them for me" (or no choice) finds the header row again on every
        file; a saved header row or sheet that this file does not have is skipped, not a crash."""
        ch = self.ch
        choice = ch.get("header")
        header = 0 if choice == "row1" else None if choice in (None, "auto") else self.cfg.header_row
        sheet = ch.get("sheet") or self.cfg.sheet
        for _ in range(3):   # at most: stale sheet, then stale header row, then plain detection
            try:
                df, changes = load_table(path, sheet=sheet, header_row=header, drop_junk=drop_junk)
            except LoadError as e:
                if e.code != "sheet_not_found" or sheet is None:
                    raise
                used = inspect_file(path).sheet
                self.skipped.append(f"Skipped 'Which sheet?': this file has no sheet called '{sheet}', "
                                    f"so the first sheet with data ('{used}') was used")
                sheet = None
                continue
            except ValueError as e:
                if header is None:
                    raise
                self.skipped.append(f"Skipped 'Where are the column names?': {e} The column names were found again.")
                header = None
                continue
            return df, changes
        raise AssertionError("unreachable")  # pragma: no cover

    # ---- columns
    def columns(self, df: pd.DataFrame) -> pd.DataFrame:
        mode = self.ch.get("pii")
        new = [c for c in self.new_personal if c in df.columns]
        if new:
            mode = mode or "mask"
            self.log("columns", [Change(stage="columns", kind="flag", column=c,
                                        text=f"{c} is new in this file and looks like personal details, "
                                             f"so it is treated like the other personal columns ({mode}).")
                                 for c in new])
        if mode:
            personal = [c for c, r in self.cfg.roles.items() if r == "personal"]
            for c in personal:
                self.has(df, "Personal details", c)
            present = [c for c in personal if c in df.columns] + new
            if present:
                df, ch = tidy.mask_personal(df, present, mode)  # type: ignore[arg-type]
                self.log("columns", ch)
        return df

    # ---- clean
    def clean(self, df: pd.DataFrame) -> pd.DataFrame:
        ch, pack = self.ch, self.pack
        tokens = [t for t in _as_list(ch.get("blanks")) if t != "empty"]
        if ch.get("dashzero") == "zero":
            hit = df.apply(lambda s: s.map(lambda v: isinstance(v, str) and v.strip() == "-"))
            n = int(hit.to_numpy().sum())
            if n:
                df = df.mask(hit, "0")
                self.log("clean", [Change(stage="clean", kind="fix",
                                          text=f'Read {n} cells written "-" as 0 (a dash means zero here)')])
        elif ch.get("dashzero") == "blank" and "-" not in tokens:
            tokens.append("-")
        for tok in dict.fromkeys(tokens):
            df, c = clean.apply_blank_tokens(df, [tok], self._token_columns(df, tok))
            self.log("clean", c)

        # Order matters: tidy spaces first so "Pune " and "Pune" are one value for copies, fills and
        # spelling; then leave out test/staff/spam rows so they never feed medians, limits or copies.
        if ch.get("trim") == "trim":
            df, c = clean.trim_text(df)
            self.log("clean", c)
        df = self.exclusions(df)
        df = self.spelling(df)

        active: list[str] = []
        for key in ch:
            if key.startswith("blankmeans:"):
                col = key.split(":", 1)[1]
                if not self.has(df, "A blank means something", col):
                    continue
                active.append(col)
                if ch[key] == "active":
                    meaning = next((m for p, m in pack.blank_means_active.items() if re.search(p, col.lower())),
                                   "Still active")
                    blank = df[col].fillna("").astype(str).str.strip() == ""
                    df = df.copy()
                    df[f"{col}_status"] = blank.map({True: meaning, False: f"Has {col}"}).astype(object)
                    self.log("clean", [Change(stage="clean", kind="fix", column=col,
                                              text=f'{int(blank.sum())} blank {col} cells mean "{meaning}": '
                                                   f"added the column {col}_status and left {col} unfilled")])

        mode = ch.get("dup")
        if mode:
            key = _key_columns(pack, list(df.columns)) if mode == "key" else None
            if mode == "key" and key is None:
                self.skipped.append("Skipped 'What counts as a copy?': the key columns were not found")
            else:
                df = self.try_step("What counts as a copy?", ", ".join(key or []),
                                   lambda d: clean.remove_duplicates(d, mode, key, ch.get("dupKeep", pack.keep_default),
                                                                     pack.duplicate_window_seconds),
                                   df, "clean").reset_index(drop=True)

        never = never_fill_columns(pack, df.columns, self.cfg.roles)
        group_by = next((c for c, r in self.cfg.roles.items() if r == "category" and c in df.columns), None)
        for key, val in ch.items():
            if key[:4] in ("num:", "cat:") and key[4:] in never and val not in _SAFE_FOR_NEVER_FILL:
                self.skipped.append(f"Did not fill {key[4:]}: money, ratings, survey answers and written comments are never guessed.")
                continue
            if key.startswith("num:"):
                col = key[4:]
                if not self.has(df, "Blank numbers", col):
                    continue
                lookup = None
                if val == "lookup":
                    lookup = self._lookup(df, col)
                    if lookup is None:
                        self.skip("Blank numbers", col, "no list to look the values up from")
                        continue
                grp = group_by if ch.get("numGroup") == "grp" and val in ("median", "mean") else None
                df = self.try_step("Blank numbers", col,
                                   lambda d: clean.fill_numbers(d, col, val, group_by=grp,  # type: ignore[arg-type]
                                                                mark=ch.get("mark", "on") == "on", lookup=lookup),
                                   df, "clean").reset_index(drop=True)
            elif key.startswith("cat:"):
                col = key[4:]
                if self.has(df, "Blank categories", col):
                    df = self.try_step("Blank categories", col,
                                       lambda d: clean.fill_categories(d, col, val),  # type: ignore[arg-type]
                                       df, "clean").reset_index(drop=True)

        if ch.get("empty") == "drop":
            keep = active + [c for c in df.columns if any(re.search(p, c.lower()) for p in pack.keep_mostly_empty)]
            df, c = clean.drop_mostly_empty(df, 0.6, keep)
            self.log("clean", c)

        k = 3.0 if ch.get("outHow") == "loose" else 1.5
        og = group_by if ch.get("outHow") == "group" else None
        for key, val in ch.items():
            if key.startswith("out:"):
                col = key[4:]
                if self.has(df, "Unusual values", col):
                    df = self.try_step("Unusual values", col,
                                       lambda d: clean.handle_outliers(d, col, val, k, og),  # type: ignore[arg-type]
                                       df, "clean").reset_index(drop=True)
        return df

    def exclusions(self, df: pd.DataFrame) -> pd.DataFrame:
        """"Leave out these rows". The choice is shown (and logged) under "shape", but it runs at the
        start of cleaning on the raw text, so left-out rows never shape fills, limits or copies.
        stale_stages therefore treats a change here as making "clean" stale (_RUNS_IN)."""
        ch = self.ch
        if "exclude" in ch:
            chosen = set(_as_list(ch["exclude"]))
            filters: list[RowFilter] = [f for f in self.cfg.exclude if f.key in chosen]
        else:
            filters = list(self.cfg.exclude)
        for f in filters:
            if not self.has(df, f"Leave out: {f.label}", f.column):
                continue
            df, c = tidy.exclude_rows(df, [f])
            self.log("shape", c)
        return df.reset_index(drop=True)

    def _token_columns(self, df: pd.DataFrame, tok: str) -> list[str] | None:
        """Where a blank token applies: the pack's column patterns if it limits the token; otherwise
        every column, except that "0" never blanks number columns (zero is usually a real number)."""
        scope = blank_token_scope(self.pack, tok)
        if scope is not None:
            return [c for c in df.columns if any(re.search(p, str(c).lower()) for p in scope)]
        if tok.strip() == "0":
            return [c for c in df.columns if self.cfg.roles.get(c) not in ("number", "measure")]
        return None

    def spelling(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply only the merges saved in the settings (never worked out again here)."""
        ch = self.ch
        cols = list(dict.fromkeys([k[6:] for k, v in ch.items() if k.startswith("spell:") and v == "merge"]
                                  + [c for c in self.cfg.spelling if ch.get(f"spell:{c}", "merge") == "merge"]))
        for col in cols:
            if not self.has(df, "Same thing, spelled differently", col):
                continue
            mapping = self.cfg.spelling.get(col)
            if not mapping:
                self.skip("Same thing, spelled differently", col, "no list of merges was saved, so nothing was merged")
                continue
            df = self.try_step("Same thing, spelled differently", col,
                               lambda d: clean.apply_spelling(d, col, mapping), df, "clean")
            new = {v: c for v, c in clean.spelling_mapping(df[col]).items() if v != c}
            if new:
                shown = ", ".join(f"'{v}' looks like '{c}'" for v, c in sorted(new.items())[:5])
                more = f" and {len(new) - 5} more" if len(new) > 5 else ""
                self.skipped.append(f"Did not merge new spellings in {col} that your saved settings do not "
                                    f"list: {shown}{more}. Check them in 'Same thing, spelled differently'.")
        return df

    def _lookup(self, df: pd.DataFrame, col: str):
        key = next((k for p, k in self.pack.fill_lookup.items()
                    if re.search(p, col.lower()) and k in df.columns), None)
        if key is None:
            return None
        nums, _ = parse_number_series(df[col])
        med = nums.groupby(df[key]).median().dropna()
        return key, {k: float(v) for k, v in med.items()}

    # ---- rules
    def rules(self, df: pd.DataFrame) -> pd.DataFrame:
        for r in self.cfg.rules:
            spec = r.model_copy(update={"action": self.ch.get(f"rule:{r.key}", r.action)})
            problem = rule_problem(spec)
            if problem:
                self.skip(r.label, r.column, problem)
                continue
            try:
                df, ch = rules_mod.apply_rules(df, [spec], self.today)
            except (ValueError, TypeError) as e:
                self.skip(r.label, r.column, str(e) or "the rule could not be checked")
                continue
            df = df.reset_index(drop=True)
            self.log("rules", ch)
        return df

    # ---- shape
    def shape(self, df: pd.DataFrame) -> pd.DataFrame:
        ch, pack = self.ch, self.pack
        roles = dict(self.cfg.roles)
        df, c = tidy.apply_types(df, roles, dayfirst=ch.get("dateRead", "dayfirst") == "dayfirst",
                                 text_numbers="leave" if ch.get("numtext") == "leave" else "fix")
        self.log("shape", c)

        if ch.get("tz") in _TIMEZONES and pack.timezone_from:
            cols = [n for n, r in roles.items() if r == "date" and n in df.columns
                    and (not pack.time_columns or any(re.search(p, n.lower()) for p in pack.time_columns))]
            if cols:
                df, c = tidy.convert_timezone(df, cols, pack.timezone_from, _TIMEZONES[ch["tz"]])
                self.log("shape", c)
            else:
                self.skipped.append("Skipped 'Show times in India time': no time column found")

        wanted = [dict(x) for x in self.cfg.calculated]
        pick = ch.get("calc")
        if pick and pick != "none" and not any(x.get("name") == pick for x in wanted):
            wanted += [dict(s) for s in pack.calc_suggestions if s["name"] == pick]
        for spec in wanted:
            try:
                df, c = tidy.add_calculated(df, spec["name"], spec["left"], spec["op"], spec["right"])
            except ValueError:
                self.skip(f"Add {spec['name']}", f"{spec['left']} / {spec['right']}")
                continue
            self.log("shape", c)

        # Personal details are hidden last, so exclusion filters and rules see the real values.
        df = self.columns(df)

        if ch.get("names") == "clean":
            df, c, mapping = tidy.simple_names(df)
            self.renamed = {o: n for o, n in mapping.items() if o != n}
            self.log("shape", c)
        return df.reset_index(drop=True)


def run_pipeline(files: list[Path], config: RunConfig, today: date) -> RunResult:
    run = _Run(config, today)
    df, rows_in = run.load([Path(f) for f in files])
    df = run.clean(df)
    df = run.rules(df)
    df = run.shape(df)
    return RunResult(df=df, changes=run.changes, rows_in=rows_in, rows_out=len(df), skipped=run.skipped,
                     renamed=run.renamed)


# ---------------------------------------------------------------- stale stages

# Used when a choice key has no OptionGroup (the groups were built without the optional evidence).
_KEY_STAGE: dict[str, StageId] = {
    "sheet": "upload", "header": "upload", "junk": "upload", "join": "upload", "joinHow": "upload",
    "pii": "columns", "sensitive": "columns", "fy": "columns", "numfmt": "columns",
    "blanks": "clean", "dashzero": "clean", "dup": "clean", "dupKeep": "clean", "blankmeans": "clean",
    "num": "clean", "numGroup": "clean", "mark": "clean", "cat": "clean", "spell": "clean", "trim": "clean",
    "empty": "clean", "out": "clean", "outHow": "clean", "rule": "rules",
    "dateRead": "shape", "numtext": "shape", "names": "shape", "tz": "shape", "exclude": "clean", "calc": "shape",
}


# Choices shown under one stage but run earlier: a change makes the earlier stage stale.
_RUNS_IN: dict[str, StageId] = {"exclude": "clean"}


def stale_stages(old: RunConfig, new: RunConfig, groups: list[OptionGroup]) -> set[StageId]:
    """The first stage whose settings differ, plus every later stage."""
    stage_of = {g.key: g.stage for g in groups}
    stage_of.update(_RUNS_IN)
    hit: set[StageId] = set()
    if old.pack != new.pack or old.sheet != new.sheet or old.header_row != new.header_row:
        hit.add("upload")
    if old.roles != new.roles:
        hit.add("columns")
    if old.rules != new.rules:
        hit.add("rules")
    if old.exclude != new.exclude:
        hit.add(_RUNS_IN["exclude"])
    if old.calculated != new.calculated:
        hit.add("shape")
    if old.spelling != new.spelling:
        hit.add("clean")
    for key in set(old.choices) | set(new.choices):
        if old.choices.get(key) != new.choices.get(key):
            stage = stage_of.get(key) or _KEY_STAGE.get(key.split(":", 1)[0])
            if stage in STAGE_ORDER:
                hit.add(stage)
    if not hit:
        return set()
    first = min(STAGE_ORDER.index(s) for s in hit)
    return set(STAGE_ORDER[first:])


# ---------------------------------------------------------------- settings file

def save_settings(config: RunConfig, path: Path) -> None:
    Path(path).write_text(config.model_dump_json(indent=2), encoding="utf-8")


def load_settings(path: Path) -> RunConfig:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError("This settings file could not be read. Please pick a file you saved from Auto Analyst.") from e
    version = data.get("version") if isinstance(data, dict) else None
    if version != SETTINGS_VERSION:
        raise ValueError(f"This settings file was saved by a different version of Auto Analyst "
                         f"(file version {version}, this app reads version {SETTINGS_VERSION}), so it cannot be used. "
                         "Please set your choices again and save a new settings file.")
    try:
        return RunConfig(**data)
    except ValidationError as e:
        first = e.errors()[0]
        where = " > ".join(str(x) for x in first.get("loc", ()))
        raise ValueError(f"This settings file has a setting Auto Analyst cannot use ({where}: {first.get('msg', '')}). "
                         "Please set your choices again and save a new settings file.") from None


def _referenced_columns(config: RunConfig) -> set[str]:
    cols = set(config.roles) | set(config.spelling)
    for key in config.choices:
        if ":" in key and not key.startswith("rule:"):
            cols.add(key.split(":", 1)[1])
    for r in config.rules:
        cols.add(r.column)
        if r.other_column:
            cols.add(r.other_column)
    cols |= {f.column for f in config.exclude}
    return cols


def _family(role: str) -> str:
    return "number" if role in ("number", "measure") else role if role == "date" else "other"


def check_settings(config: RunConfig, profile: Profile) -> list[Mismatch]:
    """Compare saved settings with a new file: missing columns, new columns, columns that changed type."""
    found = set(profile.columns)
    out: list[Mismatch] = []
    for c in sorted(_referenced_columns(config) - found):
        out.append(Mismatch("missing", c, f"Your settings use '{c}' but this file has no column with that name."))
    for c in sorted(found - set(config.roles)):
        if profile.columns[c].role_guess == "personal":
            out.append(Mismatch("new_personal", c, f"This file has a new column '{c}' that looks like personal "
                                                   "details. It will be hidden like your other personal columns."))
        else:
            out.append(Mismatch("new", c, f"This file has a column '{c}' that your settings do not know about."))
    for c, role in config.roles.items():
        if c in found:
            now = profile.columns[c].role_guess
            if _family(role) != "other" and _family(role) != _family(now):
                out.append(Mismatch("type_changed", c, f"'{c}' was {role} last time but now looks like {now}."))
    return out
