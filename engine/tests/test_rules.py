from datetime import date

import pandas as pd
import pytest

from aa_engine.rules import apply_rules, evaluate_rule
from aa_engine.types import RuleSpec

TODAY = date(2026, 10, 20)


def test_gt_rule_marks_and_counts():
    df = pd.DataFrame({"v": ["10", "0", "-5", ""]})
    out, ch = apply_rules(df, [RuleSpec(key="r1", label="Value above 0", column="v", op="gt", value=0)], TODAY)
    assert out["_breaks_r1"].tolist() == [False, True, True, False] and "2 rows" in ch[0].text
    assert "_breaks_r1" not in df.columns


def test_after_column_and_remove():
    df = pd.DataFrame({"o": ["2026-05-04", "2026-05-04"], "d": ["2026-05-06", "2026-05-01"]})
    out, ch = apply_rules(df, [RuleSpec(key="r2", label="Delivery after order", column="d", op="after_column", other_column="o", action="remove")], TODAY)
    assert len(out) == 1 and ch[0].rows_removed == 1


def test_not_future_uses_given_today():
    df = pd.DataFrame({"d": ["2026-10-21", "2026-10-20"]})
    assert evaluate_rule(df, RuleSpec(key="r", label="x", column="d", op="not_future"), TODAY).tolist() == [True, False]


def test_rule_with_zero_breaks_still_logged():
    out, ch = apply_rules(pd.DataFrame({"v": ["5"]}), [RuleSpec(key="r", label="x", column="v", op="gt", value=0)], TODAY)
    assert len(ch) == 1 and ch[0].text.startswith("0 rows")


def mk(op, **kw):
    return RuleSpec(key="r", label="x", column="v", op=op, **kw)


@pytest.mark.parametrize("op,kw,expected", [
    ("ge", {"value": 0}, [False, False, True, False]),
    ("lt", {"value": 5}, [True, True, False, False]),
    ("le", {"value": 5}, [True, False, False, False]),
    ("between", {"value": 1, "value2": 5}, [True, False, True, False]),
])
def test_numeric_ops_with_mixed_floats(op, kw, expected):
    df = pd.DataFrame({"v": pd.Series(["10", 5.0, "-5", ""], dtype=object)})
    assert evaluate_rule(df, mk(op, **kw), TODAY).tolist() == expected


def test_not_blank():
    df = pd.DataFrame({"v": ["a", " ", ""]})
    assert evaluate_rule(df, mk("not_blank"), TODAY).tolist() == [False, True, True]


def test_blank_action_and_ignore():
    df = pd.DataFrame({"v": ["1", "-1"]})
    out, ch = apply_rules(df, [mk("gt", value=0, action="blank")], TODAY)
    assert out["v"].tolist() == ["1", ""] and ch[0].kind == "fix"
    out, ch = apply_rules(df, [mk("gt", value=0, action="ignore")], TODAY)
    assert out.equals(df) and ch[0].kind == "keep" and "1 row" in ch[0].text


def test_missing_column_raises():
    with pytest.raises(ValueError, match="column v is not in the data"):
        evaluate_rule(pd.DataFrame({"a": ["1"]}), mk("gt", value=0), TODAY)


def test_unreadable_numbers_not_breaks_but_reported():
    df = pd.DataFrame({"v": ["abc", "x1", "50", ""]})
    out, ch = apply_rules(df, [mk("between", value=10, value2=100)], TODAY)
    assert out["_breaks_r"].tolist() == [False] * 4
    assert len(ch) == 1 and "2 values could not be read as numbers and were not checked." in ch[0].text


def test_unreadable_dates_reported():
    df = pd.DataFrame({"v": ["junk", "2026-01-01"]})
    _, ch = apply_rules(df, [mk("not_future")], TODAY)
    assert "1 value could not be read as dates and was not checked." in ch[0].text


def test_not_future_compares_calendar_days():
    df = pd.DataFrame({"v": ["2026-10-20 15:00", "2026-10-21 00:00"]})
    assert evaluate_rule(df, mk("not_future"), TODAY).tolist() == [False, True]
