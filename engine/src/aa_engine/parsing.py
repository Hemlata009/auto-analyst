"""Parsing helpers: numbers, dates and blank tokens. Libraries do the heavy lifting."""
from __future__ import annotations

import re

import pandas as pd
from price_parser import Price

_COMMA_DECIMAL = re.compile(r"\d,\d{1,2}$")  # "12,5", "1.234,56" (not "1,234" or "1,25,000")
_DOT_DECIMAL = re.compile(r"\.\d+$")  # "1,234.56", "3.5"


_UNIT_TEXT = re.compile(r"rs\.?|inr|/month|/mo|p\.a\.|per annum", re.IGNORECASE)


def _clean_str(v) -> str:
    return "" if pd.isna(v) else str(v).strip()


def detect_decimal_comma(values: pd.Series) -> bool:
    comma = dot = False
    for v in values:
        t = re.sub(r"[^\d.,]", "", _clean_str(v))
        if _COMMA_DECIMAL.search(t):
            comma = True
        elif _DOT_DECIMAL.search(t):
            dot = True
    return comma and not dot


def parse_number(text: str, decimal_comma: bool = False) -> float | None:
    t = _clean_str(text)
    if not t:
        return None
    # Gap in price-parser: it returns None for "12%", so drop the percent sign first.
    # Known currency/unit text is allowed; any other letter means this is not a number ("u1", "A1").
    if re.search(r"[A-Za-z]", _UNIT_TEXT.sub("", t)):
        return None
    price = Price.fromstring(t.replace("%", ""), decimal_separator="," if decimal_comma else ".")
    if price.amount is None:
        return None
    value = float(price.amount)
    # Gap in price-parser: it drops the sign, so add it here.
    negative = (t.startswith("(") and t.endswith(")")) or re.match(r"^[^\d]*[-\u2212]\s*[^\d]*\d", t)
    return -abs(value) if negative else value


def parse_number_series(values: pd.Series, decimal_comma: bool | None = None) -> tuple[pd.Series, int]:
    if decimal_comma is None:
        decimal_comma = detect_decimal_comma(values)
    out, bad = [], 0
    for v in values:
        if not _clean_str(v):
            out.append(float("nan"))
            continue
        n = parse_number(v, decimal_comma)
        if n is None:
            bad += 1
            out.append(float("nan"))
        else:
            out.append(n)
    return pd.Series(out, index=values.index, dtype="float64"), bad


_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\S.*)?$")
_TIME = r"( \d{1,2}:\d{2}(:\d{2})?)?"
_SLASH = re.compile(r"^\d{1,2}/\d{1,2}/(\d{4}|\d{2})" + _TIME + "$")
_DASH = re.compile(r"^\d{1,2}-\d{1,2}-(\d{4}|\d{2})" + _TIME + "$")
_LONG = re.compile(r"^\d{1,2} [A-Za-z]+,? \d{4}$")
_MONTH_FIRST = re.compile(r"^[A-Za-z]+\.? \d{1,2},? \d{4}$")   # "May 4, 2026", "September 4 2026"
_SERIAL = re.compile(r"^\d{5}$")
# An ISO time with a time-zone offset at the end: "2026-05-04 00:30+05:30", "...T10:00:00Z".
_OFFSET = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?)\s*(Z|[+-]\d{2}(:?\d{2})?)$", re.I)


def _style(t: str) -> str | None:
    if _ISO.match(t):
        return "iso"
    if _SLASH.match(t):
        return "slash"
    if _DASH.match(t):
        return "dash"
    if _LONG.match(t):
        return "long"
    if _MONTH_FIRST.match(t):
        return "month_first"
    if _SERIAL.match(t) and 20000 <= int(t) <= 80000:
        return "serial"
    return None


def count_date_styles(values: pd.Series) -> int:
    return len({s for s in (_style(_clean_str(v)) for v in values) if s})


def count_time_offsets(values: pd.Series) -> int:
    """How many values are ISO times that carry a time-zone offset (parsing keeps their local time)."""
    return int(sum(1 for v in values if _OFFSET.match(_clean_str(v))))


def _numeric_format(t: str, dayfirst: bool) -> str:
    """strptime format for one d/m/y (or m/d/y) value with optional time. Two-digit years use %y,
    whose standard pivot reads 00-68 as 2000-2068 and 69-99 as 1969-1999."""
    sep = "/" if "/" in t else "-"
    date_part, _, time_part = t.partition(" ")
    year = "%Y" if len(date_part.rsplit(sep, 1)[1]) == 4 else "%y"
    fmt = sep.join(["%d", "%m"] if dayfirst else ["%m", "%d"]) + sep + year
    if time_part:
        fmt += " %H:%M:%S" if time_part.count(":") == 2 else " %H:%M"
    return fmt


def _by_format(sub: pd.Series, formats: pd.Series) -> pd.Series:
    """pandas parses each group of values that share one exact format."""
    parsed = pd.Series(pd.NaT, index=sub.index, dtype="datetime64[ns]")
    for fmt in sorted(set(formats)):
        m = formats == fmt
        parsed[m] = pd.to_datetime(sub[m], format=fmt, errors="coerce").astype("datetime64[ns]")
    return parsed


def parse_date_series(values: pd.Series, dayfirst: bool = True,
                      allow_excel_serial: bool = True) -> tuple[pd.Series, int]:
    texts = pd.Series([_clean_str(v) for v in values], index=values.index, dtype="object")
    styles = texts.map(_style)
    out = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    for style in ("iso", "slash", "dash", "long", "month_first", "serial"):
        mask = styles == style
        if style == "serial" and not allow_excel_serial:
            continue
        if not mask.any():
            continue
        sub = texts[mask]
        if style == "iso":
            # Keep the clock time written in the file and drop any offset ("00:30+05:30" stays 00:30);
            # moving times between zones is the separate, explicit time-zone choice.
            local = sub.map(lambda t: m.group(1) if (m := _OFFSET.match(t)) else t)
            parsed = pd.to_datetime(local, format="ISO8601", errors="coerce")
        elif style in ("slash", "dash"):
            parsed = _by_format(sub, sub.map(lambda t: _numeric_format(t, dayfirst)))
        elif style in ("long", "month_first"):
            cleaned = sub.str.replace(",", "", regex=False).str.replace(".", "", regex=False)
            order = "%d {m} %Y" if style == "long" else "{m} %d %Y"
            parsed = pd.to_datetime(cleaned, format=order.format(m="%B"), errors="coerce")
            retry = parsed.isna()
            if retry.any():
                parsed[retry] = pd.to_datetime(cleaned[retry], format=order.format(m="%b"), errors="coerce")
        else:
            parsed = pd.to_datetime(sub.astype("int64"), unit="D", origin="1899-12-30", errors="coerce")
        out[mask] = parsed.astype("datetime64[ns]")
    bad = int((out.isna() & (texts != "")).sum())
    return out, bad


def is_blank_like(text: str, tokens: set[str]) -> bool:
    t = _clean_str(text).lower()
    return t == "" or t in {x.lower() for x in tokens}
