import pandas as pd
import pytest

from aa_engine.parsing import (
    count_date_styles,
    detect_decimal_comma,
    is_blank_like,
    parse_date_series,
    parse_number,
    parse_number_series,
)


@pytest.mark.parametrize("text,expected", [
    ("₹1,25,000", 125000.0), ("(1,200)", -1200.0), ("-1,200", -1200.0), ("12%", 12.0),
    ("₹499/mo", 499.0), ("₹12,50,000 p.a.", 1250000.0), ("1,234.56", 1234.56), ("abc", None), ("", None)])
def test_parse_number(text, expected):
    assert parse_number(text) == expected


def test_decimal_comma_detected_per_column():
    assert detect_decimal_comma(pd.Series(["1.234,56", "12,5", "3,75"])) is True
    assert detect_decimal_comma(pd.Series(["1,234", "1,25,000", "980"])) is False


def test_parse_number_series_counts_failures():
    s, bad = parse_number_series(pd.Series(["1,000", "x", "", "2,500"]))
    assert list(s.iloc[[0, 3]]) == [1000.0, 2500.0] and bad == 1


def test_dates_mixed_styles_dayfirst_and_serials():
    s, bad = parse_date_series(pd.Series(["04/05/2026", "2026-05-04", "46146", "4 May 2026"]), dayfirst=True)
    assert bad == 0 and all(d == pd.Timestamp("2026-05-04") for d in s)


def test_monthfirst_reading():
    s, _ = parse_date_series(pd.Series(["04/05/2026"]), dayfirst=False)
    assert s.iloc[0] == pd.Timestamp("2026-04-05")


def test_year_numbers_are_not_excel_serials():
    s, bad = parse_date_series(pd.Series(["2026", "1999"]))
    assert s.isna().all() and bad == 2


def test_count_date_styles():
    assert count_date_styles(pd.Series(["04/05/2026", "2026-05-04", "45781", "2026-05-05"])) == 3


def test_blank_like():
    assert is_blank_like(" n/a ", {"na", "n/a", "null"}) and is_blank_like("", set()) and not is_blank_like("0", {"na"})


@pytest.mark.parametrize("text,expected", [("u1", None), ("A1", None), ("x9", None), ("Rs 5", 5.0), ("INR 1,200", 1200.0)])
def test_parse_number_rejects_letters(text, expected):
    assert parse_number(text) == expected


def test_offset_times_keep_their_local_clock_time():   # I4
    from aa_engine.parsing import count_time_offsets
    vals = pd.Series(["2026-05-04 00:30+05:30", "2026-05-04T10:00:00Z", "2026-05-04", "2026-05-04 09:15:00-0400"])
    s, bad = parse_date_series(vals)
    assert bad == 0 and list(s) == [pd.Timestamp("2026-05-04 00:30"), pd.Timestamp("2026-05-04 10:00"),
                                    pd.Timestamp("2026-05-04"), pd.Timestamp("2026-05-04 09:15")]
    assert count_time_offsets(vals) == 3


def test_apply_types_reports_offsets():   # I4
    from aa_engine.tidy import apply_types
    out, ch = apply_types(pd.DataFrame({"t": ["2026-05-04 00:30+05:30", "2026-05-04 01:00"]}), {"t": "date"})
    assert out.loc[0, "t"] == pd.Timestamp("2026-05-04 00:30")
    assert "1 time had a time-zone offset; kept its local time" in ch[0].text


def test_common_date_formats_with_times_two_digit_years_and_month_names():   # I5
    vals = pd.Series(["04/05/2026 10:30", "04-05-2026 10:30", "04/05/26", "May 4, 2026", "May 4 2026",
                      "Sep 4, 2026", "September 4, 2026", "04/05/2026 10:30:15", "4-5-26"])
    s, bad = parse_date_series(vals)
    assert bad == 0
    assert list(s) == [pd.Timestamp("2026-05-04 10:30"), pd.Timestamp("2026-05-04 10:30"), pd.Timestamp("2026-05-04"),
                       pd.Timestamp("2026-05-04"), pd.Timestamp("2026-05-04"), pd.Timestamp("2026-09-04"),
                       pd.Timestamp("2026-09-04"), pd.Timestamp("2026-05-04 10:30:15"), pd.Timestamp("2026-05-04")]


def test_two_digit_year_pivot_and_month_first():   # I5
    s, _ = parse_date_series(pd.Series(["01/02/68", "01/02/69", "04/05/26"]), dayfirst=False)
    assert list(s) == [pd.Timestamp("2068-01-02"), pd.Timestamp("1969-01-02"), pd.Timestamp("2026-04-05")]
