import pandas as pd

from aa_engine.clean import (
    apply_blank_tokens, apply_spelling, drop_mostly_empty, fill_categories, fill_dates,
    fill_numbers, handle_outliers, remove_duplicates, suggest_spelling_groups, trim_text,
)


def test_blank_tokens_counted_per_token():
    df = pd.DataFrame({"city": ["NA", "Pune", "n/a", "-"]})
    out, ch = apply_blank_tokens(df, ["na", "n/a", "-"])
    assert list(out["city"]) == ["", "Pune", "", ""] and sorted(c.text for c in ch)[0].startswith("Treated")
    assert len(ch) == 3


def test_duplicates_by_key_keep_last():
    df = pd.DataFrame({"t": ["T1", "T1", "T2"], "status": ["Open", "Closed", "Open"]})
    out, ch = remove_duplicates(df, "key", key=["t"], keep="last")
    assert list(out["status"]) == ["Closed", "Open"] and ch[0].rows_removed == 1


def test_duplicates_exact_and_keep_mode():
    df = pd.DataFrame({"a": ["1", "1", "2"]})
    out, ch = remove_duplicates(df, "exact")
    assert len(out) == 2 and ch[0].rows_removed == 1
    out, ch = remove_duplicates(df, "keep")
    assert len(out) == 3 and ch[0].kind == "keep"


def test_fill_numbers_median_marks_filled():
    df = pd.DataFrame({"age": ["30", "", "40", "50"]})
    out, _ = fill_numbers(df, "age", "median")
    assert out.loc[1, "age"] == 40 and out["age_was_blank"].tolist() == [False, True, False, False]


def test_fill_numbers_mean_zero_drop_keep():
    df = pd.DataFrame({"x": ["10", "", "20"]})
    assert fill_numbers(df, "x", "mean")[0].loc[1, "x"] == 15
    assert fill_numbers(df, "x", "zero", mark=False)[0].loc[1, "x"] == 0
    out, ch = fill_numbers(df, "x", "drop")
    assert len(out) == 2 and ch[0].rows_removed == 1
    out, ch = fill_numbers(df, "x", "keep")
    assert out.loc[1, "x"] == "" and ch[0].kind == "keep"


def test_fill_numbers_group_median():
    df = pd.DataFrame({"g": ["a", "a", "a", "b", "b"], "x": ["1", "3", "", "10", ""]})
    out, _ = fill_numbers(df, "x", "median", group_by="g")
    assert out.loc[2, "x"] == 2 and out.loc[4, "x"] == 10


def test_fill_numbers_similar():
    df = pd.DataFrame({"a": [str(i) for i in range(10)], "b": [str(i * 2) for i in range(10)],
                       "x": ["", "2", "4", "6", "8", "10", "12", "14", "16", "18"]})
    out, ch = fill_numbers(df, "x", "similar")
    assert 0 < float(out.loc[0, "x"]) < 18 and "similar" in ch[0].text


def test_fill_numbers_review_never_invents_money():
    df = pd.DataFrame({"amount": ["100", "", "300"]})
    out, ch = fill_numbers(df, "amount", "review")
    assert out.loc[1, "amount"] == "" and bool(out.loc[1, "_review"]) and ch[0].kind == "flag"


def test_fill_numbers_lookup_from_plan_price():
    df = pd.DataFrame({"plan": ["Basic", "Premium"], "fee": ["", "999"]})
    out, _ = fill_numbers(df, "fee", "lookup", lookup=("plan", {"Basic": 199.0}))
    assert out.loc[0, "fee"] == 199.0


def test_fill_categories():
    df = pd.DataFrame({"c": ["a", "a", "", "b"]})
    assert fill_categories(df, "c", "frequent")[0].loc[2, "c"] == "a"
    assert fill_categories(df, "c", "unknown")[0].loc[2, "c"] == "Unknown"
    out, ch = fill_categories(df, "c", "drop")
    assert len(out) == 3 and ch[0].rows_removed == 1


def test_fill_dates_modes():
    df = pd.DataFrame({"d": ["2026-05-01", "", "2026-05-03"]})
    assert fill_dates(df, "d", "ffill")[0].loc[1, "d"] == "2026-05-01"
    out, ch = fill_dates(df, "d", "drop")
    assert len(out) == 2 and ch[0].rows_removed == 1


def test_outliers_flag_keeps_values():
    df = pd.DataFrame({"v": [str(x) for x in [10, 11, 12, 13, 500]]})
    out, _ = handle_outliers(df, "v", "flag")
    assert out["v_unusual"].tolist() == [False] * 4 + [True] and len(out) == 5


def test_outliers_cap_and_drop():
    df = pd.DataFrame({"v": [str(x) for x in [10, 11, 12, 13, 500]]})
    out, _ = handle_outliers(df, "v", "cap")
    assert float(out.loc[4, "v"]) < 500
    out, ch = handle_outliers(df, "v", "drop")
    assert len(out) == 4 and ch[0].rows_removed == 1


def test_mostly_empty_respects_keep():
    df = pd.DataFrame({"po": ["", "", "x"], "a": ["1", "2", "3"]})
    assert "po" in drop_mostly_empty(df, 0.6, keep=["po"])[0].columns and "po" not in drop_mostly_empty(df, 0.6)[0].columns


def test_trim_text_counts():
    df = pd.DataFrame({"c": [" a  b ", "ok"]})
    out, ch = trim_text(df)
    assert out.loc[0, "c"] == "a b" and "1" in ch[0].text


def test_spelling_groups_deterministic():
    s = pd.Series(["Mumbai", "mumbai", "Mumbai ", "Mumbai", "Pune"])
    g = suggest_spelling_groups(s)
    assert g[0].canonical == "Mumbai" and set(g[0].variants) == {"mumbai", "Mumbai "} and g[0].cells == 4


def test_spelling_fuzzy_and_apply():
    s = pd.Series(["Bangalore"] * 3 + ["Bangalor"])
    g = suggest_spelling_groups(s)
    assert g[0].canonical == "Bangalore" and g[0].variants == ["Bangalor"]
    out, ch = apply_spelling(pd.DataFrame({"c": list(s)}), "c", {"Bangalor": "Bangalore"})
    assert set(out["c"]) == {"Bangalore"} and "1" in ch[0].text


def test_fill_dates_leave_is_default_and_logged():
    df = pd.DataFrame({"d": ["2026-05-01", ""]})
    out, ch = fill_dates(df, "d")
    assert out.loc[1, "d"] == "" and ch[0].kind == "keep"


def test_inputs_not_mutated():
    df = pd.DataFrame({"city": [" Pune "]}); trim_text(df)
    assert df.loc[0, "city"] == " Pune "


def test_similar_without_other_number_columns_says_so():
    df = pd.DataFrame({"x": ["1", "", "3"], "c": ["a", "b", "c"]})
    out, ch = fill_numbers(df, "x", "similar")
    assert out.loc[1, "x"] == 2 and "no other number columns" in ch[0].text and "similar rows" not in ch[0].text


def test_median_on_column_without_numbers_keeps_blank():
    df = pd.DataFrame({"x": ["", "", ""]})
    out, ch = fill_numbers(df, "x", "median")
    assert list(out["x"]) == ["", "", ""] and ch[0].kind == "keep" and "nan" not in ch[0].text
    out, ch = fill_numbers(df.assign(g=["a", "a", "b"]), "x", "mean", group_by="g")
    assert ch[0].kind == "keep"


def test_duplicates_key_errors_are_plain():
    import pytest
    df = pd.DataFrame({"a": ["1"]})
    with pytest.raises(ValueError, match="order_id: that column is not in the data"):
        remove_duplicates(df, "key", key=["order_id"])
    with pytest.raises(ValueError):
        remove_duplicates(df, "key", key=None)
    with pytest.raises(ValueError):
        remove_duplicates(df, "key", key=[])


def test_duplicates_by_key_within_seconds():
    df = pd.DataFrame({"user": ["U1", "U1", "U1", "U2", "U1"],
                       "ts": ["2026-10-01 10:00:00", "2026-10-01 10:00:01", "2026-10-01 10:00:09",
                              "2026-10-01 10:00:01", "2026-10-01 10:00:09"],
                       "id": ["a", "b", "c", "d", "e"]})
    out, ch = remove_duplicates(df, "key", key=["user", "ts"], within_seconds=2)
    assert list(out["id"]) == ["a", "c", "d"] and ch[0].rows_removed == 2
    out, ch = remove_duplicates(df, "key", key=["user", "ts"], keep="last", within_seconds=2)
    assert list(out["id"]) == ["b", "d", "e"]


def test_fill_categories_review_and_keep_never_invent():
    df = pd.DataFrame({"q": ["Good", "", "Bad", ""]})
    out, ch = fill_categories(df, "q", "review")
    assert list(out["q"]) == ["Good", "", "Bad", ""] and list(out["_review"]) == [False, True, False, True]
    assert ch[0].kind == "flag"
    out, ch = fill_categories(df, "q", "keep")
    assert list(out["q"]) == ["Good", "", "Bad", ""] and ch[0].kind == "keep" and "_review" not in out.columns


# ---- C1: spelling merges must never join different or opposite values
def _pairs(values):
    return {(v, g.canonical) for g in suggest_spelling_groups(pd.Series(values)) for v in g.variants}


def test_spelling_never_merges_opposites_or_different_numbers():
    vals = (["Satisfied"] * 60 + ["Unsatisfied"] * 75 + ["Neutral"] * 75 + ["Active"] * 30 + ["Inactive"] * 30
            + ["Store 12"] * 20 + ["Store 13"] * 20 + ["Store 14"] * 2 + ["SKU-1001"] * 9 + ["SKU-1002"] * 1
            + ["Honest"] * 20 + ["Dishonest"] * 1 + ["Legal"] * 20 + ["Illegal"] * 1)
    assert _pairs(vals) == set()


def test_spelling_merges_real_typo_next_to_its_opposite():
    vals = ["Satisfied"] * 60 + ["Unsatisfied"] * 75 + ["Neutral"] * 75 + ["Satisifed", "Neutrl", "SATISFIED"]
    assert _pairs(vals) == {("Satisifed", "Satisfied"), ("Neutrl", "Neutral"), ("SATISFIED", "Satisfied")}


def test_spelling_case_space_punctuation_variants_always_group():
    vals = ["Pune"] * 2 + ["PUNE", "pune.", " Pune  "] + ["Delhi"] * 2 + ["delhi"] * 2
    assert _pairs(vals) == {("PUNE", "Pune"), ("pune.", "Pune"), (" Pune  ", "Pune"), ("delhi", "Delhi")}


def test_spelling_short_values_need_close_match():
    # short words one letter apart are usually different things (Bag/Bat, Low/Law), never merged
    assert _pairs(["Bag"] * 20 + ["Bat"] + ["Low"] * 20 + ["Lew"] + ["Pen"] * 20 + ["Pens"]) == set()


def test_spelling_ignores_blank_like_tokens():
    assert _pairs(["Mumbai"] * 5 + ["NA", "N/A", "n/a"]) == set()


def test_apply_spelling_matches_after_trimming():
    out, ch = apply_spelling(pd.DataFrame({"c": ["MUMBAI", "Mumbai", "x"]}), "c", {"MUMBAI ": "Mumbai"})
    assert list(out["c"]) == ["Mumbai", "Mumbai", "x"] and "1 cell" in ch[0].text


def test_window_copies_keep_key_parts_apart():   # D6: ("ab","c") is not ("a","bc")
    df = pd.DataFrame({"u": ["ab", "a"], "e": ["c", "bc"], "t": ["2026-10-01 10:00:00", "2026-10-01 10:00:01"]})
    out, _ = remove_duplicates(df, "key", ["u", "e", "t"], within_seconds=2)
    assert len(out) == 2


def test_mostly_empty_means_more_than_60_percent():   # D7
    df = pd.DataFrame({"x": ["", "", "", "a", "b"], "y": ["", "", "", "", "b"]})
    out, ch = drop_mostly_empty(df, 0.6)
    assert list(out.columns) == ["x"] and len(ch) == 1
