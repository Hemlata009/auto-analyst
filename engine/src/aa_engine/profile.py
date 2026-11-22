"""Profiler: facts about a loaded text table plus a guess of each column's role."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from .parsing import count_date_styles, parse_date_series, parse_number_series
from .types import Role

BLANK_LIKE_TOKENS = ["na", "n/a", "null", "none", "-", "?", "(not set)", "prefer not to say", "999", "0"]

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_PHONE = re.compile(r"^[6-9]\d{9}$")
_PAN = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
_PERSONAL_HEADER = re.compile(r"(?<![a-z0-9])(email|phone|mobile|pan|aadhaar)(?![a-z0-9])")
_PERSON_NAME_HEADER = re.compile(
    r"(name|full name|first name|last name|customer name|employee name|contact name|user ?name|"
    r"candidate name|respondent name)")
_SENSITIVE_HEADER = re.compile(
    r"(?<![a-z0-9])(gender|sex|religion|caste|marital|date of birth|dob|age band|disability)(?![a-z0-9])")
_LABEL_HEADER = re.compile(
    r"((^|[_\s-])(id|no|number|code)$)|"
    r"((order|user|cust|customer|emp|employee|txn|invoice|ticket|pin|zip|post|product|sku|item|account)(id|no|code)$)")
# Headers that say "this is a date or time": only then may a column of bare Excel day numbers be a date.
_DATE_HEADER = re.compile(r"(date|dob|timestamp)|((^|[_\s-])(day|time|at|on|when)([_\s-]|$))")
_COMMENT_HEADER = re.compile(r"(comment|feedback|remark|note|description|reason)")
_PLAIN_NUMBER = re.compile(r"^[-+]?\d+(\.\d+)?$")
_SERIAL = re.compile(r"^\d{5}$")
_LEADING_ZERO = re.compile(r"^0\d+$")
_BLANK_SET = {t.lower() for t in BLANK_LIKE_TOKENS}


@dataclass
class ColumnProfile:
    name: str
    role_guess: Role
    blank_pct: float
    blank_like: dict[str, int]
    n_unique: int
    examples: list[str]
    date_styles: int
    excel_serials: int
    numbers_as_text: int
    outliers: int


@dataclass
class Profile:
    n_rows: int
    n_cols: int
    columns: dict[str, ColumnProfile]
    exact_duplicates: int
    personal: list[str] = field(default_factory=list)
    sensitive: list[str] = field(default_factory=list)


def _text(s: pd.Series) -> pd.Series:
    return s.map(lambda v: "" if pd.isna(v) else str(v).strip()).astype("object")


def _header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def _share(values: pd.Series, test) -> float:
    return float(values.map(test).mean()) if len(values) else 0.0


def _is_personal_value(v: str) -> bool:
    phone = re.sub(r"[\s-]", "", v)
    phone = phone[3:] if phone.startswith("+91") else phone
    return bool(_EMAIL.match(v) or _PHONE.match(phone) or _PAN.match(v))


def _looks_like_dates(name: str, nb: pd.Series) -> bool:
    """Date-likeness without trusting bare 5-digit numbers: 45000 is a salary far more often than a
    day count. Excel day numbers count as dates only if the header looks like a date, or other
    date styles appear in the same column."""
    n = len(nb)
    bad_plain = parse_date_series(nb, allow_excel_serial=False)[1]
    if bad_plain / n <= 0.2:
        return True
    bad_all = parse_date_series(nb)[1]
    if bad_all / n > 0.2:
        return False
    other_dates = n - bad_plain
    return bool(_DATE_HEADER.search(str(name).lower())) or other_dates >= max(1, 0.05 * n)


def _guess_role(name: str, nb: pd.Series) -> Role:
    h = _header(name)
    if _PERSONAL_HEADER.search(h) or _PERSON_NAME_HEADER.fullmatch(h) or (len(nb) and _share(nb, _is_personal_value) >= 0.6):
        return "personal"
    if _SENSITIVE_HEADER.search(h):
        return "sensitive"
    if len(nb) == 0:
        return "category"
    is_date = _looks_like_dates(name, nb)
    is_num = (parse_number_series(nb)[1] / len(nb)) <= 0.2
    # Unique ratio only marks IDs among plain text; numbers and dates are naturally near-unique.
    unique_text = nb.nunique() / len(nb) >= 0.9 and not is_date and not is_num
    if unique_text or _LABEL_HEADER.search(str(name).lower()) or _share(nb, lambda v: bool(_LEADING_ZERO.match(v))) >= 0.5:
        return "label"
    if is_date:
        return "date"
    if is_num:
        return "number"
    median_len = nb.str.len().median()
    if median_len > 40 or (median_len > 20 and _COMMENT_HEADER.search(str(name).lower())):
        return "text"
    return "category"


def profile_table(df: pd.DataFrame) -> Profile:
    cols: dict[str, ColumnProfile] = {}
    for name in df.columns:
        s = _text(df[name])
        empty = s == ""
        tokens = s.str.lower().where(s.str.lower().isin(_BLANK_SET))
        blank_like = {str(k): int(v) for k, v in tokens.value_counts().items()}
        nb = s[~empty & tokens.isna()]
        role = _guess_role(str(name), nb)
        serials = styles = nas = outliers = 0
        if role == "date":
            styles = count_date_styles(nb)
            serials = int(nb.map(lambda v: bool(_SERIAL.match(v)) and 20000 <= int(v) <= 80000).sum())
        elif role == "number":
            nas = int((~nb.map(lambda v: bool(_PLAIN_NUMBER.match(v)))).sum())
            nums = parse_number_series(nb)[0].dropna()
            if len(nums) >= 4:
                q1, q3 = nums.quantile([0.25, 0.75])
                iqr = q3 - q1
                outliers = int(((nums < q1 - 1.5 * iqr) | (nums > q3 + 1.5 * iqr)).sum())
        cols[str(name)] = ColumnProfile(
            name=str(name), role_guess=role, blank_pct=float(empty.mean()) if len(s) else 0.0,
            blank_like=blank_like, n_unique=int(nb.nunique()), examples=list(nb.drop_duplicates().head(3)),
            date_styles=styles, excel_serials=serials, numbers_as_text=nas, outliers=outliers)
    return Profile(
        n_rows=len(df), n_cols=df.shape[1], columns=cols, exact_duplicates=int(df.duplicated().sum()),
        personal=[n for n, c in cols.items() if c.role_guess == "personal"],
        sensitive=[n for n, c in cols.items() if c.role_guess == "sensitive"])
