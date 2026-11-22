"""Turn a data profile plus a use-case pack into the choice groups shown to the user."""
from __future__ import annotations

import re

import pandas as pd

from .clean import spelling_mapping, suggest_spelling_groups
from .load import FileInfo
from .packs import Pack, never_fill_columns
from .profile import Profile
from .types import Choice, OptionGroup, RowFilter, RuleSpec, RunConfig, recommended_value

# Pre-ticked blank tokens. "none" is not here: "None" is often a real answer (no discount, no plan).
_SAFE_BLANKS = {"na", "n/a", "null", "-", "?", "(not set)"}
_SIMPLE_NAME = re.compile(r"^[a-z0-9_]+$")
_ACTION_LABEL = {"mark": "Mark those rows", "remove": "Remove those rows",
                 "blank": "Blank the value", "ignore": "Ignore this rule"}


def _c(value, label, help="", rec=False) -> Choice:
    return Choice(value=value, label=label, help=help, recommended=rec)


def _match(patterns: list[str], names) -> list[str]:
    return [n for n in names if any(re.search(p, n.lower()) for p in patterns)]


def _key_columns(pack: Pack, names) -> list[str] | None:
    if not pack.duplicate_key:
        return None
    found = []
    for p in pack.duplicate_key:
        hit = _match([p], names)
        if not hit:
            return None
        found.append(hit[0])
    return found


def _usable_rules(pack: Pack, cols) -> list[RuleSpec]:
    return [r for r in pack.rule_suggestions
            if r.column in cols and (r.other_column is None or r.other_column in cols)]


def build_options(profile: Profile, pack: Pack, df: pd.DataFrame | None = None,
                  info: FileInfo | None = None) -> list[OptionGroup]:
    """Only groups whose trigger exists in the data.

    `df` (spelling, extra spaces) and `info` (sheets, title row, junk rows) are optional extra
    evidence that Task 9's pipeline passes in. Without them the profile-only groups still build and
    the groups that need raw evidence simply do not appear."""
    g: list[OptionGroup] = []
    cols = profile.columns
    names = list(cols)

    def add(key, stage, label, choices, **kw):
        g.append(OptionGroup(key=key, stage=stage, label=label, choices=choices, **kw))

    # ---- upload
    if info is not None and len(info.sheets) > 1:
        add("sheet", "upload", "Which sheet?", [
            _c(s, s, "The first sheet with data." if i == 0 else "Another sheet in the file.", i == 0)
            for i, s in enumerate(info.sheets)], detail=f"{len(info.sheets)} sheets")
    if info is not None and info.title_rows > 0:
        add("header", "upload", "Where are the column names?", [
            _c("auto", "Find them for me", f"The top {info.title_rows} row(s) look like a title. The names are in row {info.header_row + 1}.", True),
            _c("row1", "Row 1", "Row 1 only has a title, so this gives wrong names.")])
    if info is not None and info.junk_rows:
        add("junk", "upload", "Rows that are not data", [
            _c("drop", "Remove them", "Total and note rows would be counted as data.", True),
            _c("keep", "Keep them", "Totals will be wrong.")], detail=info.junk_reason)

    # ---- columns
    if profile.personal:
        add("pii", "columns", "Personal details found", [
            _c("mask", "Hide them", "Shown as r****@gmail.com. Still counts people correctly. Never sent to the AI.", True),
            _c("remove", "Remove the columns", "Safest if you share the results widely."),
            _c("keep", "Keep as is", "Only if you are allowed to use them. Never sent to the AI.")],
            detail=", ".join(profile.personal))
    if profile.sensitive:
        add("sensitive", "columns", "Sensitive columns found", [
            _c("fair", "Use only for fairness checks", "Never used to explain who leaves or who scores low. Only to check treatment is fair.", True),
            _c("never", "Do not use at all"),
            _c("allow", "Allow everywhere", "Risky: results may be unfair or illegal to act on.")],
            detail=", ".join(profile.sensitive))
    dates = [n for n, c in cols.items() if c.role_guess == "date"]
    if dates:
        add("fy", "columns", "Your financial year starts in", [
            _c("apr", "April", "Usual in India. FY 2026-27 runs April 2026 to March 2027.", True),
            _c("jan", "January", "Calendar year.")])
    add("numfmt", "columns", "Show big numbers as", [
        _c("in", "12.5L and 1.4Cr", "Lakh and crore.", True), _c("intl", "1.25M and 14M", "Million.")])

    # ---- clean: blanks
    found: dict[str, int] = {}
    for c in cols.values():
        for tok, k in c.blank_like.items():
            found[tok] = found.get(tok, 0) + k
    if pack.dash_means_zero:
        found.pop("-", None)
    if found or any(c.blank_pct > 0 for c in cols.values()):
        def rec(tok: str) -> bool:
            if tok == "0" and pack.zero_is_blank:
                return bool(_match(pack.zero_is_blank, names))
            return pack.blank_tokens.get(tok, tok in _SAFE_BLANKS)
        ch = [_c("empty", "Empty cells", rec=True)]
        ch += [_c(t, f'"{t}"', f"{found[t]:,} cells", rec(t)) for t in sorted(found)]
        add("blanks", "clean", "What counts as a blank?", ch, multi=True,
            detail="Found these blank-looking values. Values you tick are treated as \"no value\". "
                   "Zero is usually a real number, so it is off unless this kind of data says otherwise.")
    if pack.dash_means_zero and any("-" in c.blank_like for c in cols.values()):
        add("dashzero", "clean", 'What does "-" mean?', [
            _c("zero", "Zero", "Accounting convention: a dash means nothing was spent.", True),
            _c("blank", "A blank", "Treat it as missing.")])

    # ---- clean: copies
    key_cols = _key_columns(pack, names)
    if profile.exact_duplicates > 0 or key_cols:
        ch = [_c("exact", "Exact same row", "Two rows are copies only if every value matches.",
                 pack.duplicate_default == "exact" or not key_cols)]
        if key_cols:
            ch.append(_c("key", f"Same {' + '.join(key_cols)}",
                         "Rows with the same key count as copies even if other values differ.",
                         pack.duplicate_default == "key"))
        ch.append(_c("keep", "Keep every row", "Nothing is removed. Totals may count some things twice."))
        add("dup", "clean", "What counts as a copy?", ch, detail=f"{profile.exact_duplicates:,} exact copies")
        add("dupKeep", "clean", "Which copy to keep?", [
            _c("first", "The first one", "Keeps the row that appears first.", pack.keep_default == "first"),
            _c("last", "The latest one", "Good when later rows are corrections or updates.", pack.keep_default == "last")],
            expert=True)

    # ---- clean: a blank that means something
    active_cols = [c for c in _match(list(pack.blank_means_active), names) if cols[c].blank_pct > 0]
    for col in active_cols:
        meaning = next(m for p, m in pack.blank_means_active.items() if re.search(p, col.lower()))
        add(f"blankmeans:{col}", "clean", f"A blank {col} means", [
            _c("active", meaning, f"Rows that never reached {col} have no value there.", True),
            _c("missing", "Missing data", "Then this cannot be measured for these rows.")],
            detail=f"{cols[col].blank_pct:.0%} blank")

    # ---- clean: blank numbers
    never = never_fill_columns(pack, names, {n: c.role_guess for n, c in cols.items()})
    lookup = {c: k for c in names for p, k in pack.fill_lookup.items()
              if re.search(p, c.lower()) and k in cols}
    num_cols = [n for n, c in cols.items()
                if c.role_guess in ("number", "measure") and c.blank_pct > 0 and n not in active_cols]
    for col in num_cols:
        c = cols[col]
        if col in never:
            # A lookup copies the exact value from a list (fee from the plan price), so it is not a guess.
            ch = [_c("lookup", f"Look up from the {lookup[col]}", "Exact, not a guess.", True)] if col in lookup else []
            ch += [_c("review", "Leave out and mark for review", "Never invent money or scores. These rows are marked so you can check them.", col not in lookup),
                  _c("keep", "Keep them blank", "Kept as empty."),
                  _c("drop", "Remove those rows", f"Loses {c.blank_pct:.1%} of the data.")]
        else:
            ch = []
            if col in lookup:
                ch.append(_c("lookup", f"Look up from the {lookup[col]}", "Exact, not a guess.", True))
            ch += [_c("median", "Middle value", "Not pulled up by a few very large values.", col not in lookup),
                   _c("mean", "Average", "Fills blanks with the average."),
                   _c("similar", "Copy from similar rows", "Guesses each blank from rows that look alike."),
                   _c("drop", "Remove those rows", f"Loses {c.blank_pct:.1%} of the data.")]
        add(f"num:{col}", "clean", "Blank numbers", ch, detail=f"{col}: {c.blank_pct:.1%} blank")
    cat_all = [n for n, c in cols.items() if c.role_guess == "category"]
    if any(n not in never for n in num_cols):
        if cat_all:
            add("numGroup", "clean", "Fill blanks using", [
                _c("all", "All rows", "One value for everyone.", True),
                _c("grp", f"Each {cat_all[0]} separately", "Better when groups differ.")], expert=True)
        add("mark", "clean", "Mark filled values", [
            _c("on", "Yes, add a column", "Adds a column so you can tell real values from filled ones.", True),
            _c("off", "No", "Filled values look like real ones.")], expert=True)

    # ---- clean: blank categories
    for col in cat_all:
        c = cols[col]
        if c.blank_pct > 0 and col not in active_cols:
            top = c.examples[0] if c.examples else "the most common value"
            if col in never:
                add(f"cat:{col}", "clean", "Blank answers", [
                    _c("review", "Leave out and mark for review", "Never invent ratings or answers. These rows are marked so you can check them.", True),
                    _c("keep", "Keep them blank", "Kept as empty."),
                    _c("drop", "Remove those rows", f"Loses {c.blank_pct:.1%} of the data.")],
                    detail=f"{col}: {c.blank_pct:.1%} blank")
                continue
            add(f"cat:{col}", "clean", "Blank categories", [
                _c("frequent", "Most common value", f"Fills blanks with {top}.", True),
                _c("unknown", 'Mark as "Unknown"', "Keeps it honest: they show up as their own group."),
                _c("drop", "Remove those rows")], detail=f"{col}: {c.blank_pct:.1%} blank")

    # ---- clean: spelling and extra spaces (need the table itself)
    if df is not None:
        for col in cat_all:
            if col in df.columns:
                groups = suggest_spelling_groups(df[col])
                if groups:
                    text = " · ".join(" / ".join([x.canonical, *x.variants]) for x in groups[:3])
                    add(f"spell:{col}", "clean", "Same thing, spelled differently", [
                        _c("merge", "Merge them", "Uses one name for each. Only the merges listed here are made; "
                                                  "you can see and undo every one.", True),
                        _c("leave", "Leave as is", "The same thing will appear several times in charts.")], detail=text)
        spaces = 0
        for col in df.columns:
            s = df[col]
            if pd.api.types.is_string_dtype(s) or s.dtype == object:
                t = s.dropna().astype(str)
                spaces += int((t != t.str.strip().str.replace(r" {2,}", " ", regex=True)).sum())
        if spaces:
            add("trim", "clean", "Extra spaces in text", [
                _c("trim", "Remove extra spaces", '"Pune " and "Pune" become the same.', True),
                _c("leave", "Leave as is")], detail=f"{spaces:,} cells")

    # ---- clean: mostly empty columns
    empties = [n for n, c in cols.items() if c.blank_pct > 0.6 and n not in active_cols]
    if empties:
        keep = bool(set(empties) & set(_match(pack.keep_mostly_empty, names)))
        add("empty", "clean", "Mostly empty columns", [
            _c("drop", "Remove if more than 60% blank", "A column this empty usually misleads.", not keep),
            _c("keep", "Keep it", "Needed for audit or checks.", keep)],
            detail=", ".join(f"{c}: {cols[c].blank_pct:.0%} blank" for c in empties))

    # ---- clean: unusual values
    out_cols = [n for n, c in cols.items() if c.outliers > 0]
    for col in out_cols:
        add(f"out:{col}", "clean", f"Unusual {col} values", [
            _c("flag", "Mark them, keep them", "Adds a column saying which rows look unusual. Nothing is changed.", True),
            _c("cap", "Pull down to a limit", "Values above the usual range are set to the limit."),
            _c("drop", "Remove those rows", "Real big values would be lost too.")],
            detail=f"{cols[col].outliers:,} far from the rest")
    if out_cols:
        add("outHow", "clean", 'How strict to be about "unusual"', [
            _c("normal", "Normal (1.5 x spread)", rec=True), _c("loose", "Only extreme (3 x spread)"),
            _c("group", "Within each group", "Better when groups differ.")], expert=True)

    # ---- rules
    for r in _usable_rules(pack, cols):
        add(f"rule:{r.key}", "rules", r.label,
            [_c(a, _ACTION_LABEL[a], rec=(a == r.action)) for a in ("mark", "remove", "blank", "ignore")])

    # ---- shape
    if any(cols[d].date_styles > 1 or cols[d].excel_serials > 0 for d in dates):
        add("dateRead", "shape", "How should 04/05/2026 be read?", [
            _c("dayfirst", "Day first (4 May)", "Most rows already look day-first.", True),
            _c("monthfirst", "Month first (5 April)", "Pick this if the file came from a US system.")])
    if any(c.numbers_as_text > 0 for c in cols.values() if c.role_guess in ("number", "measure")):
        add("numtext", "shape", "Numbers written as text", [
            _c("fix", "Turn into numbers", "So they can be added up. Brackets become negative.", True),
            _c("leave", "Leave as is", "These will be left out of totals.")])
    if any(not _SIMPLE_NAME.match(n) for n in names):
        add("names", "shape", "Column names", [
            _c("clean", "Simple style", '"Order Value" becomes order_value.', True),
            _c("keep", "Keep original")])
    if pack.timezone_from and dates:
        add("tz", "shape", f"Times in the file are {pack.timezone_from}. Show them in", [
            _c("ist", "India time (IST)", "An order at 11pm IST otherwise lands on the next day.", True),
            _c("utc", "Keep UTC", "Days will not match your business days.")])
    ex = [f for f in pack.exclude_suggestions if f.column in cols]
    if ex:
        add("exclude", "shape", "Leave out these rows",
            [*[_c(f.key, f.label, rec=True) for f in ex], _c("none", "Nothing else")],
            multi=True, detail="Rows that are not real business activity.")
    calcs = [s for s in pack.calc_suggestions if s["left"] in cols and s["right"] in cols]
    if calcs:
        add("calc", "shape", "Add a calculated column", [
            _c("none", "None", "No extra columns.", not any(s.get("recommended") for s in calcs)),
            *[_c(s["name"], s["label"], rec=bool(s.get("recommended"))) for s in calcs]])
    return g


def default_config(profile: Profile, pack: Pack, df: pd.DataFrame | None = None,
                   info: FileInfo | None = None) -> RunConfig:
    """Recommended settings. `df` and `info` are passed by Task 9, as for build_options."""
    cols = profile.columns
    choices = {g.key: recommended_value(g) for g in build_options(profile, pack, df, info)
               if not g.key.startswith("rule:")}
    # The exact merges shown to the user are saved; the pipeline applies only these, so a later
    # file's new look-alike values are never merged without the user seeing them.
    spelling = {k[6:]: spelling_mapping(df[k[6:]]) for k, v in choices.items()
                if k.startswith("spell:") and v == "merge" and df is not None}
    return RunConfig(
        pack=pack.id, header_row=info.header_row if info is not None else None,
        roles={n: c.role_guess for n, c in cols.items()}, choices=choices, spelling=spelling,
        rules=[RuleSpec(**r.model_dump()) for r in _usable_rules(pack, cols)],
        exclude=[RowFilter(**f.model_dump()) for f in pack.exclude_suggestions if f.column in cols])
