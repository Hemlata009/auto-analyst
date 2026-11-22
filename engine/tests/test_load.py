import pandas as pd
import pytest

from aa_engine.errors import LoadError
from aa_engine.load import inspect_file, join_tables, load_table
from fixtures.make_samples import MANIFEST


def test_sales_title_and_junk_rows_detected(samples):
    info = inspect_file(samples["sales"])
    assert info.title_rows == MANIFEST["sales"]["title_rows"] and len(info.junk_rows) == MANIFEST["sales"]["junk_rows"]
    df, changes = load_table(samples["sales"])
    assert len(df) == MANIFEST["sales"]["rows"] and any(c.kind == "drop" for c in changes)


def test_text_is_kept_raw(samples):
    df, _ = load_table(samples["sales"])
    assert df["store_code"].str.startswith("0").any() and (df == "NA").any().any()
    assert not df["order_date"].str.contains(r"\.0$").any()


def test_manifest_counts_match_files(samples):
    df, _ = load_table(samples["sales"])
    assert int(df["order_date"].str.fullmatch(r"4\d{4}").sum()) == MANIFEST["sales"]["excel_serials"]
    for tok, n in MANIFEST["sales"]["blank_tokens"].items():
        if tok in ("na", "n/a", "null"):
            assert int((df["city"].str.lower() == tok).sum()) == n
    assert {"customer_email", "customer_phone"} <= set(df.columns)
    hr, _ = load_table(samples["hr"])
    assert {"gender", "date_of_birth"} <= set(hr.columns)
    for k in ("marketing", "churn", "finance", "survey", "ops"):
        d, _ = load_table(samples[k])
        assert len(d) == MANIFEST[k]["rows"]
        assert 150 <= len(d) <= 400


def test_duplicate_and_empty_headers_renamed(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text("amount,amount,\n1,2,3\n", encoding="utf-8")
    df, changes = load_table(p)
    assert list(df.columns) == ["amount", "amount_2", "column_3"] and len(changes) == 2


@pytest.mark.parametrize("name,code", [("locked", "password_protected"), ("empty_rows", "no_rows")])
def test_problem_files_raise_plain_errors(samples, name, code):
    with pytest.raises(LoadError) as e:
        inspect_file(samples[name])
    assert e.value.code == code and len(e.value.message) > 20


def test_too_large_refused(tmp_path, monkeypatch):
    p = tmp_path / "big.csv"
    p.write_text("a\n1\n")
    monkeypatch.setattr("aa_engine.load.MAX_BYTES", 3)
    with pytest.raises(LoadError) as e:
        inspect_file(p)
    assert e.value.code == "too_large" and "100 MB" in e.value.message


def test_unsupported_type(tmp_path):
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF")
    with pytest.raises(LoadError) as e:
        inspect_file(p)
    assert e.value.code == "unsupported_type"


def test_semicolon_csv_and_latin1(tmp_path):
    p = tmp_path / "s.csv"
    p.write_bytes("name;city\nJosé;Pune\n".encode("latin-1"))
    df, _ = load_table(p)
    assert df.loc[0, "name"] == "José" and inspect_file(p).delimiter == ";"


def test_join_reports_match_rate_and_multiplication():
    left = pd.DataFrame({"cid": ["001", "002", "003"]})
    right = pd.DataFrame({"cid": ["001", "001", "002"], "x": ["a", "b", "c"]})
    out, changes, stats = join_tables(left, right, on=["cid"])
    assert stats == {"match_rate": pytest.approx(2 / 3), "unmatched": 1, "rows_multiplied": 1} and len(out) == 4
    assert any(c.kind == "flag" for c in changes)
