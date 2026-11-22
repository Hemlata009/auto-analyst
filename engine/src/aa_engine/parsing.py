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
_SLASH = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
_DASH = re.compile(r"^\d{1,2}-\d{1,2}-\d{4}$")
_LONG = re.compile(r"^\d{1,2} [A-Za-z]+,? \d{4}$")
_SERIAL = re.compile(r"^\d{5}$")


def _style(t: str) -> str | None:
    if _ISO.match(t):
        return "iso"
    if _SLASH.match(t):
        return "slash"
    if _DASH.match(t):
        return "dash"
    if _LONG.match(t):
        return "long"
    if _SERIAL.match(t) and 20000 <= int(t) <= 80000:
        return "serial"
    return None


def count_date_styles(values: pd.Series) -> int:
    return len({s for s in (_style(_clean_str(v)) for v in values) if s})


def parse_date_series(values: pd.Series, dayfirst: bool = True,
                      allow_excel_serial: bool = True) -> tuple[pd.Series, int]:
    texts = pd.Series([_clean_str(v) for v in values], index=values.index, dtype="object")
    styles = texts.map(_style)
    out = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    dmy = "%d/%m/%Y" if dayfirst else "%m/%d/%Y"
    for style in ("iso", "slash", "dash", "long", "serial"):
        mask = styles == style
        if style == "serial" and not allow_excel_serial:
            continue
        if not mask.any():
            continue
        sub = texts[mask]
        if style == "iso":
            parsed = pd.to_datetime(sub, format="ISO8601", utc=True, errors="coerce").dt.tz_convert(None)
        elif style == "slash":
            parsed = pd.to_datetime(sub, format=dmy, errors="coerce")
        elif style == "dash":
            parsed = pd.to_datetime(sub, format=dmy.replace("/", "-"), errors="coerce")
        elif style == "long":
            cleaned = sub.str.replace(",", "", regex=False)
            parsed = pd.to_datetime(cleaned, format="%d %B %Y", errors="coerce")
            retry = parsed.isna()
            if retry.any():
                parsed[retry] = pd.to_datetime(cleaned[retry], format="%d %b %Y", errors="coerce")
        else:
            parsed = pd.to_datetime(sub.astype("int64"), unit="D", origin="1899-12-30", errors="coerce")
        out[mask] = parsed.astype("datetime64[ns]")
    bad = int((out.isna() & (texts != "")).sum())
    return out, bad


def is_blank_like(text: str, tokens: set[str]) -> bool:
    t = _clean_str(text).lower()
    return t == "" or t in {x.lower() for x in tokens}
