"""Business checks. pandera Checks decide pass/fail; our code maps failures to breaks and Changes."""
from __future__ import annotations

from datetime import date

import pandas as pd
import pandera.pandas as pa

from aa_engine.parsing import parse_date_series, parse_number_series
from aa_engine.types import Change, RuleSpec


def _text(s: pd.Series) -> pd.Series:
    # Cells may already be floats (after cleaning): turn non-null values into text first.
    return s.map(lambda v: v if isinstance(v, str) or pd.isna(v) else str(v))


def _breaks(values: pd.Series, check: pa.Check) -> pd.Series:
    """True where `check` fails. Cells with no value (NaN/NaT) are skipped by pandera and never break."""
    passed = check(values).check_output
    return ~passed.reindex(values.index, fill_value=True).astype(bool)


def _numeric_check(rule: RuleSpec) -> pa.Check:
    v, v2 = rule.value, rule.value2
    if rule.op == "gt":
        return pa.Check.greater_than(v)
    if rule.op == "ge":
        return pa.Check.greater_than_or_equal_to(v)
    if rule.op == "lt":
        return pa.Check.less_than(v)
    if rule.op == "le":
        return pa.Check.less_than_or_equal_to(v)
    return pa.Check.in_range(v, v2)  # between, both ends allowed


def evaluate_rule(df: pd.DataFrame, rule: RuleSpec, today: date) -> pd.Series:
    """Boolean series, True = this row breaks the rule."""
    for col in (rule.column, rule.other_column if rule.op == "after_column" else None):
        if col is not None and col not in df.columns:
            raise ValueError(f"Can't check '{rule.label}': the column {col} is not in the data.")
    raw = _text(df[rule.column])
    if rule.op == "not_blank":
        stripped = raw.fillna("").str.strip()
        return _breaks(stripped, pa.Check(lambda s: s != "", ignore_na=False))
    if rule.op == "not_future":
        dates, _ = parse_date_series(raw)
        return _breaks(dates, pa.Check(lambda s: s.dt.normalize() <= pd.Timestamp(today)))
    if rule.op == "after_column":
        dates, _ = parse_date_series(raw)
        other, _ = parse_date_series(_text(df[rule.other_column]))
        gap_days = (dates - other).dt.days.astype("float64")  # NaN when either is blank
        return _breaks(gap_days, pa.Check.greater_than_or_equal_to(0))
    numbers, _ = parse_number_series(raw)
    return _breaks(numbers, _numeric_check(rule))


def _unreadable(df: pd.DataFrame, rule: RuleSpec) -> str:
    """Sentence about non-blank cells that could not be read (empty if none)."""
    if rule.op == "not_blank":
        return ""
    is_date = rule.op in ("not_future", "after_column")
    cols = [rule.column] + ([rule.other_column] if rule.op == "after_column" else [])
    total = 0
    for c in cols:
        raw = _text(df[c])
        parsed, _ = parse_date_series(raw) if is_date else parse_number_series(raw)
        nonblank = raw.fillna("").astype(str).str.strip() != ""
        total += int((parsed.isna() & nonblank).sum())
    if not total:
        return ""
    kind = "dates" if is_date else "numbers"
    noun = "value" if total == 1 else "values"
    return f" {total} {noun} could not be read as {kind} and {'was' if total == 1 else 'were'} not checked."


def _rows(n: int) -> str:
    return f"{n} row" if n == 1 else f"{n} rows"


def apply_rules(df: pd.DataFrame, rules: list[RuleSpec], today: date) -> tuple[pd.DataFrame, list[Change]]:
    out = df.copy()
    changes: list[Change] = []
    for rule in rules:
        breaks = evaluate_rule(out, rule, today)
        n = int(breaks.sum())
        note = _unreadable(out, rule)
        base = f"{_rows(n)} break the rule '{rule.label}'" if n != 1 else f"1 row breaks the rule '{rule.label}'"
        if rule.action == "mark":
            out[f"_breaks_{rule.key}"] = breaks.to_numpy()
            changes.append(Change(stage="rules", kind="flag", text=f"{base}; marked in the column _breaks_{rule.key}.{note}", column=rule.column))
        elif rule.action == "remove":
            out = out[~breaks].reset_index(drop=True)
            changes.append(Change(stage="rules", kind="drop", text=f"{base}; removed.{note}", rows_removed=n, column=rule.column))
        elif rule.action == "blank":
            out[rule.column] = out[rule.column].astype("object").mask(breaks, "")
            changes.append(Change(stage="rules", kind="fix", text=f"{base}; those cells in {rule.column} were emptied.{note}", column=rule.column))
        else:
            changes.append(Change(stage="rules", kind="keep", text=f"{base}; kept as they are.{note}", column=rule.column))
    return out, changes
