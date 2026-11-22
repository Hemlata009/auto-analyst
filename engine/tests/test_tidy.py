import pandas as pd
import pytest
from aa_engine.tidy import (apply_types, convert_timezone, simple_names, exclude_rows, add_calculated,
                            mask_personal, format_dates_for_export)
from aa_engine.types import RowFilter


def test_apply_types_converts_and_reports_failures():
    df = pd.DataFrame({"amt": ["₹1,250", "oops"], "d": ["04/05/2026", "46146"], "id": ["007", "008"]})
    out, ch = apply_types(df, {"amt": "number", "d": "date", "id": "label"})
    assert out.loc[0, "amt"] == 1250.0 and out["d"].tolist() == [pd.Timestamp("2026-05-04")] * 2
    assert out.loc[0, "id"] == "007" and any("could not be read" in c.text for c in ch)
    assert df.loc[0, "amt"] == "₹1,250"


def test_apply_types_floats_and_missing_and_ignore():
    df = pd.DataFrame({"amt": pd.Series([1250.0, "3", ""], dtype=object), "x": [1, 2, 3]})
    out, ch = apply_types(df, {"amt": "number", "x": "ignore", "gone": "number"})
    assert out["amt"].iloc[0] == 1250.0 and out["amt"].iloc[1] == 3.0 and pd.isna(out["amt"].iloc[2])
    assert "x" not in out.columns
    assert not any("could not be read" in c.text for c in ch)


def test_utc_to_ist_moves_the_day():
    df = pd.DataFrame({"t": pd.to_datetime(["2026-10-14T18:45:00"])})
    out, _ = convert_timezone(df, ["t"], "UTC", "Asia/Kolkata")
    assert out.loc[0, "t"] == pd.Timestamp("2026-10-15 00:15:00")
    with pytest.raises(ValueError):
        convert_timezone(df, ["nope"], "UTC", "Asia/Kolkata")


def test_simple_names_handles_collisions():
    out, _, mapping = simple_names(pd.DataFrame(columns=["Order Value", "order-value", "Q1: How likely?"]))
    assert list(out.columns) == ["order_value", "order_value_2", "q1_how_likely"]
    assert mapping["order-value"] == "order_value_2"


def test_exclude_rows_startswith():
    df = pd.DataFrame({"cid": ["TEST1", "C2", "TEST3"]})
    out, ch = exclude_rows(df, [RowFilter(key="test", label="Test orders", column="cid", op="startswith", value="TEST")])
    assert list(out["cid"]) == ["C2"] and ch[0].rows_removed == 2
    with pytest.raises(ValueError):
        exclude_rows(df, [RowFilter(key="k", label="l", column="zz", op="eq", value="a")])


def test_divide_by_zero_blank():
    df = pd.DataFrame({"v": [10.0, 5.0], "q": [2.0, 0.0]})
    out, ch = add_calculated(df, "unit", "v", "div", "q")
    assert out.loc[0, "unit"] == 5.0 and pd.isna(out.loc[1, "unit"]) and "1" in ch[0].text


def test_days_between():
    df = pd.DataFrame({"a": pd.to_datetime(["2026-01-01"]), "b": pd.to_datetime(["2026-01-11"])})
    out, _ = add_calculated(df, "gap", "a", "days_between", "b")
    assert out.loc[0, "gap"] == 10.0


def test_mask_is_stable_for_counting():
    df = pd.DataFrame({"email": ["riya.k@gmail.com", "riya.k@gmail.com", "amit@yahoo.in"]})
    out, _ = mask_personal(df, ["email"], "mask")
    assert out.loc[0, "email"] == out.loc[1, "email"] and out.loc[0, "email"].startswith("r****@gmail.com#")
    assert out["email"].nunique() == 2


def test_mask_phone_remove_keep():
    df = pd.DataFrame({"p": ["9876543221", None], "n": ["Riya", "Amit"]})
    out, ch = mask_personal(df, ["p"], "mask")
    assert out.loc[0, "p"].startswith("98xxxxxx21#") and pd.isna(out.loc[1, "p"])
    assert ch[0].stage == "columns"
    out, _ = mask_personal(df, ["p", "n"], "remove")
    assert list(out.columns) == []
    out, ch = mask_personal(df, ["n"], "keep")
    assert out.equals(df)


def test_format_dates():
    df = pd.DataFrame({"d": pd.to_datetime(["2026-05-04"])})
    assert format_dates_for_export(df, "dmy").loc[0, "d"] == "04/05/2026"
    assert format_dates_for_export(df, "long").loc[0, "d"] == "4 May 2026"


def test_add_calculated_reads_currency_text_and_counts_unreadable():
    df = pd.DataFrame({"a": ["₹1,250", "oops", ""], "b": ["2", "3", "4"]})
    out, ch = add_calculated(df, "s", "a", "add", "b")
    assert out.loc[0, "s"] == 1252.0 and pd.isna(out.loc[1, "s"])
    assert "1 values could not be read as numbers" in ch[0].text


def test_days_between_text_dates_counts_unreadable():
    df = pd.DataFrame({"a": ["01/01/2026", "bad"], "b": ["11/01/2026", "11/01/2026"]})
    out, ch = add_calculated(df, "gap", "a", "days_between", "b")
    assert out.loc[0, "gap"] == 10.0 and pd.isna(out.loc[1, "gap"])
    assert "could not be read as dates" in ch[0].text


def test_convert_timezone_accepts_tz_aware_z_strings():
    df = pd.DataFrame({"t": ["2026-10-14T18:45:00Z"]})
    out, _ = convert_timezone(df, ["t"], "UTC", "Asia/Kolkata")
    assert out.loc[0, "t"] == pd.Timestamp("2026-10-15 00:15:00")


def test_simple_names_leaves_engine_columns_and_keeps_markers_with_their_column():   # I7
    cols = ["Order Value", "Review", "_review", "_breaks_s_value", "Order Value_was_blank", "Order Value_unusual",
            "Exit Date", "Exit Date_status"]
    out, ch, mapping = simple_names(pd.DataFrame(columns=cols))
    assert list(out.columns) == ["order_value", "review", "_review", "_breaks_s_value", "order_value_was_blank",
                                 "order_value_unusual", "exit_date", "exit_date_status"]
    assert mapping["Exit Date_status"] == "exit_date_status" and mapping["_review"] == "_review"


def test_mask_tag_is_long_enough_to_avoid_collisions():   # I8
    emails = [f"user{i}@gmail.com" for i in range(3000)]
    out, ch = mask_personal(pd.DataFrame({"e": emails}), ["e"], "mask")
    tags = out["e"].str.split("#").str[1]
    assert tags.str.len().eq(10).all() and tags.nunique() == 3000 and out.loc[0, "e"].startswith("u****@gmail.com#")


def test_exclude_rows_ignores_case_and_spaces():   # D4
    df = pd.DataFrame({"cid": ["test1", " TEST2", "C3", "Spam ", "x"], "cat": ["a", "b", "c", "SPAM", " test "]})
    f = [RowFilter(key="t", label="Test", column="cid", op="startswith", value="TEST"),
         RowFilter(key="s", label="Spam", column="cat", op="in", value=["Spam", "Test"])]
    out, ch = exclude_rows(df, f)
    assert list(out["cid"]) == ["C3"] and [c.rows_removed for c in ch] == [2, 2]
    out, _ = exclude_rows(df, [RowFilter(key="e", label="e", column="cid", op="eq", value="spam"),
                               RowFilter(key="c", label="c", column="cat", op="contains", value="TES")])
    assert list(out["cid"]) == ["test1", " TEST2", "C3"]
