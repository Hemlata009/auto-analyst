"""Tidy stage: types, dates, names, exclusions, calculated columns, personal data."""
import hashlib
import re
from typing import Literal

import pandas as pd

import janitor  # noqa: F401  (registers clean_names on DataFrame)

from aa_engine.parsing import count_time_offsets, parse_date_series, parse_number_series
from aa_engine.types import Change, Role, RowFilter

_NUMBER_ROLES = {"number", "measure"}


def _need(df: pd.DataFrame, cols: list[str]) -> None:
    for c in cols:
        if c not in df.columns:
            raise ValueError(f"The column '{c}' was not found in your data.")


def _is_float(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and not pd.isna(v)


def _to_numbers(s: pd.Series) -> tuple[pd.Series, int]:
    direct = s.map(_is_float)
    out = pd.Series(float("nan"), index=s.index, dtype="float64")
    out[direct] = s[direct].astype("float64")
    bad = 0
    rest = ~direct
    if rest.any():
        parsed, bad = parse_number_series(s[rest])
        out[rest] = parsed
    return out, bad


_PLAIN_NUMBER = re.compile(r"^\s*[-+]?\d+(\.\d+)?\s*$")


def _leave_text_numbers(s: pd.Series) -> tuple[pd.Series, int, str | None]:
    """"Leave as is" for numbers written as text: plain numbers become numbers, cells such as
    "₹1,25,000" or "(1,200)" keep their text, so they stay out of totals."""
    text = s.map(lambda v: isinstance(v, str) and v.strip() != "" and not _PLAIN_NUMBER.match(v))
    if not text.any():
        return _to_numbers(s)[0], 0, None
    nums, _ = _to_numbers(s.where(~text, ""))
    out = nums.astype(object)
    out[text] = s[text]
    return out, int(text.sum()), str(s[text].iloc[0]).strip()


def apply_types(df: pd.DataFrame, roles: dict[str, Role], dayfirst: bool = True,
                text_numbers: Literal["fix", "leave"] = "fix"):
    out = df.copy()
    changes: list[Change] = []
    for col, role in roles.items():
        if col not in out.columns:
            continue
        if role == "ignore":
            out = out.drop(columns=[col])
            changes.append(Change(stage="shape", kind="drop", column=col,
                                  text=f"Left out the column {col} as you asked."))
        elif role in _NUMBER_ROLES and text_numbers == "leave":
            out[col], left, example = _leave_text_numbers(out[col])
            text = f"Read {col} as numbers."
            if left:
                text += (f" As you asked, left {left} values written as text (like '{example}') as they are, "
                         "so they are not in totals.")
            changes.append(Change(stage="shape", kind="fix", column=col, text=text))
        elif role in _NUMBER_ROLES:
            out[col], bad = _to_numbers(out[col])
            text = f"Read {col} as numbers."
            if bad:
                text += f" {bad} values in {col} could not be read as numbers and were left blank."
            changes.append(Change(stage="shape", kind="fix", column=col, text=text))
        elif role == "date":
            offsets = count_time_offsets(out[col])
            out[col], bad = parse_date_series(out[col], dayfirst=dayfirst)
            text = f"Read {col} as dates."
            if bad:
                text += f" {bad} values in {col} could not be read as dates and were left blank."
            if offsets:
                text += (" 1 time had a time-zone offset; kept its local time." if offsets == 1 else
                         f" {offsets} times had a time-zone offset; kept their local time.")
            changes.append(Change(stage="shape", kind="fix", column=col, text=text))
    return out, changes


def convert_timezone(df: pd.DataFrame, columns: list[str], from_tz: str, to_tz: str):
    _need(df, columns)
    out = df.copy()
    changes = []
    for col in columns:
        s = pd.to_datetime(out[col])
        if s.dt.tz is None:
            s = s.dt.tz_localize(from_tz)
        out[col] = s.dt.tz_convert(to_tz).dt.tz_localize(None)
        changes.append(Change(stage="shape", kind="fix", column=col,
                              text=f"Moved times in {col} from {from_tz} to {to_tz}, so dates near midnight may shift a day."))
    return out, changes


# Marker columns the engine adds next to a column; they are renamed with that column.
_MARKER_SUFFIXES = ("_was_blank", "_unusual", "_status")


def simple_names(df: pd.DataFrame):
    """Simple style names for the user's columns (pyjanitor clean_names; our code only resolves
    collisions). Engine columns starting with "_" stay as they are, and marker columns such as
    "Order Value_was_blank" follow their column ("order_value_was_blank")."""
    old = [str(c) for c in df.columns]
    present = set(old)

    def base_of(c: str):
        for suf in _MARKER_SUFFIXES:
            if c.endswith(suf) and c[: -len(suf)] in present:
                return c[: -len(suf)], suf
        return None

    user = [c for c in old if not c.startswith("_") and base_of(c) is None]
    cleaned = dict(zip(user, pd.DataFrame(columns=user).clean_names(strip_underscores=True).columns))
    seen: set[str] = {c for c in old if c.startswith("_")}
    mapping: dict[str, str] = {c: c for c in seen}

    def unique(name: str) -> str:
        cand, n = name, 1
        while cand in seen:
            n += 1
            cand = f"{name}_{n}"
        seen.add(cand)
        return cand

    for c in user:
        mapping[c] = unique(str(cleaned[c]))

    def resolve(c: str) -> str:
        if c not in mapping:
            base, suf = base_of(c)  # type: ignore[misc]
            mapping[c] = unique(resolve(base) + suf)
        return mapping[c]

    for c in old:
        resolve(c)
    out = df.copy()
    out.columns = [mapping[c] for c in old]
    renamed = {o: n for o, n in mapping.items() if o != n}
    changes = []
    if renamed:
        first = next(o for o in old if o in renamed)
        changes.append(Change(stage="shape", kind="fix",
                              text=f"Gave {len(renamed)} columns simpler names (for example {first} became {renamed[first]})."))
    return out, changes, {c: mapping[c] for c in old}


def _filter_mask(s: pd.Series, f: RowFilter) -> pd.Series:
    # Capitals and extra spaces are ignored: "Test", " TEST2" and "test" all match "TEST".
    t = s.astype("string").str.strip().str.casefold()
    vals = [str(v).strip().casefold() for v in ([f.value] if isinstance(f.value, str) else f.value)]
    if f.op == "eq":
        m = t == vals[0]
    elif f.op == "in":
        m = t.isin(vals)
    elif f.op == "startswith":
        m = t.str.startswith(vals[0])
    else:
        m = t.str.contains(vals[0], regex=False)
    return m.fillna(False).astype(bool)


def exclude_rows(df: pd.DataFrame, filters: list[RowFilter]):
    _need(df, [f.column for f in filters])
    out = df.copy()
    changes = []
    for f in filters:
        m = _filter_mask(out[f.column], f)
        n = int(m.sum())
        out = out[~m]
        changes.append(Change(stage="shape", kind="drop", rows_removed=n, column=f.column,
                              text=f"Removed {n} rows: {f.label}."))
    return out.reset_index(drop=True), changes


def add_calculated(df: pd.DataFrame, name: str, left: str, op: Literal["add", "sub", "mul", "div", "days_between"], right: str):
    _need(df, [left, right])
    out = df.copy()
    extra = ""
    if op == "days_between":
        def _dates(s):
            if pd.api.types.is_datetime64_any_dtype(s):
                return s, 0
            return parse_date_series(s)
        a, bad_a = _dates(out[left])
        b, bad_b = _dates(out[right])
        res = (b - a).dt.days.astype("float64")
        bad = bad_a + bad_b
        if bad:
            extra += f" {bad} values could not be read as dates, so those rows are blank."
    else:
        a, bad_a = _to_numbers(out[left])
        b, bad_b = _to_numbers(out[right])
        bad = bad_a + bad_b
        if bad:
            extra += f" {bad} values could not be read as numbers, so those rows are blank."
        if op == "add":
            res = a + b
        elif op == "sub":
            res = a - b
        elif op == "mul":
            res = a * b
        else:
            zero = b == 0
            res = a / b.where(~zero)
            z = int(zero.sum())
            if z:
                extra += f" {z} rows had a zero in {right}, so the result was left blank."
    out[name] = res
    return out, [Change(stage="shape", kind="fix", column=name,
                        text=f"Added a new column {name} calculated from {left} and {right} ({op.replace('_', ' ')}).{extra}")]


def _mask_value(v) -> str:
    text = str(v).strip()
    # 10 hex characters (about a trillion codes): two different people practically never share one.
    tag = hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]
    if "@" in text:
        local, domain = text.split("@", 1)
        base = f"{local[:1]}****@{domain}"
    else:
        digits = re.sub(r"\D", "", text)
        if len(digits) >= 7 and len(digits) >= len(re.sub(r"\s", "", text)) - 3:
            base = f"{digits[:2]}{'x' * (len(digits) - 4)}{digits[-2:]}"
        else:
            base = f"{text[:1]}****"
    return f"{base}#{tag}"


def mask_personal(df: pd.DataFrame, columns: list[str], mode: Literal["mask", "remove", "keep"]):
    _need(df, columns)
    out = df.copy()
    changes = []
    for col in columns:
        if mode == "remove":
            out = out.drop(columns=[col])
            text = f"Removed the personal column {col}."
        elif mode == "mask":
            out[col] = out[col].map(lambda v: v if pd.isna(v) or str(v).strip() == "" else _mask_value(v))
            text = f"Hid the personal details in {col}; the same person still gets the same code, so counting still works."
        else:
            text = f"Kept the personal column {col} as it is, as you asked."
        changes.append(Change(stage="columns", kind="keep" if mode == "keep" else "fix", column=col, text=text))
    return out, changes


_STYLES = {"iso": "%Y-%m-%d", "dmy": "%d/%m/%Y", "mdy": "%m/%d/%Y"}


def format_dates_for_export(df: pd.DataFrame, style: Literal["iso", "dmy", "mdy", "long"]) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            if style == "long":
                out[col] = out[col].map(lambda d: None if pd.isna(d) else f"{d.day} {d.strftime('%B %Y')}")
            else:
                out[col] = out[col].dt.strftime(_STYLES[style])
    return out
