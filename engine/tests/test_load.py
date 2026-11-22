from datetime import datetime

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


def _csv(tmp_path, text, name="t.csv"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_generated_header_names_stay_unique(tmp_path):
    df, _ = load_table(_csv(tmp_path, "a,a,a_2\n1,2,3\n"))
    assert len(set(df.columns)) == 3 and df.columns[0] == "a"
    df, _ = load_table(_csv(tmp_path, "Name,,column_2\nx,y,z\n", "u.csv"))
    assert len(set(df.columns)) == 3


def test_year_number_headers_accepted(tmp_path):
    df, _ = load_table(_csv(tmp_path, "Region,2024,2025\nNorth,5,6\n"))
    assert list(df.columns) == ["Region", "2024", "2025"] and len(df) == 1


def test_total_prefix_data_row_kept_but_real_total_dropped(tmp_path):
    df, changes = load_table(_csv(tmp_path, "shop,city,n\nTotal Wine,Pune,3\nAcme,Delhi,4\nTotal,,7\n"))
    assert list(df["shop"]) == ["Total Wine", "Acme"]
    drop = [c for c in changes if c.kind == "drop"]
    assert len(drop) == 1 and "Total" in drop[0].text


def test_no_silent_changes(tmp_path, monkeypatch):
    p = _csv(tmp_path, " a ,b\n1,2,3\n")
    _, changes = load_table(p)
    text = " ".join(c.text for c in changes).lower()
    assert "whitespace" in text or "spaces" in text
    assert "short" in text or "extra" in text or "padded" in text
    monkeypatch.setattr("aa_engine.load._detect_encoding", lambda path: "utf-8")
    p = tmp_path / "l.csv"
    p.write_bytes(b"a,b\n" + "Jos\u00e9,Pune\n".encode() * 40 + b"bad\xff,1\n")
    _, changes = load_table(p)
    assert any("unreadable" in c.text.lower() for c in changes)


def test_excel_conversions_reported(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["when", "n"])
    ws.append([datetime(2026, 5, 4), 3])
    wb.save(tmp_path / "e.xlsx")
    df, changes = load_table(tmp_path / "e.xlsx")
    text = " ".join(c.text for c in changes)
    assert "Excel date" in text
    assert df.loc[0, "when"] == "2026-05-04"


def test_join_key_normalisation_flagged():
    _, changes, stats = join_tables(pd.DataFrame({"k": ["1"]}), pd.DataFrame({"k": ["001"], "x": ["a"]}), on=["k"])
    assert stats["unmatched"] == 0 and any(c.kind == "flag" and "normal" in c.text.lower() for c in changes)


def test_real_xls_loads(tmp_path):
    import xlwt
    wb = xlwt.Workbook()
    ws = wb.add_sheet("S")
    for r, row in enumerate([["name", "qty"], ["a", 1], ["b", 2]]):
        for c, v in enumerate(row):
            ws.write(r, c, v)
    p = tmp_path / "x.xls"
    wb.save(str(p))
    df, changes = load_table(p)
    assert list(df["qty"]) == ["1", "2"] and inspect_file(p).kind == "xls"
    assert any("whole-number" in c.text for c in changes)


def test_text_tsv_xlsm_unsupported(tmp_path):
    for n in ("a.txt", "a.tsv", "a.xlsm"):
        p = tmp_path / n
        p.write_text("a\n1\n")
        with pytest.raises(LoadError) as e:
            inspect_file(p)
        assert e.value.code == "unsupported_type"


def test_line_breaks_inside_quoted_cells_are_kept(tmp_path):   # I6
    p = tmp_path / "x.csv"
    p.write_bytes(b'id,comment,city\r\n1,"line1\nline2",Pune\r\n2,"a\x0cb",Delhi\r\n3,plain,Agra\r\n')
    df, _ = load_table(p)
    assert len(df) == 3 and df.loc[0, "comment"] == "line1\nline2" and df.loc[1, "comment"] == "a\x0cb"
    assert list(df["city"]) == ["Pune", "Delhi", "Agra"]


def test_join_blank_keys_never_match(tmp_path):   # D5
    left = pd.DataFrame({"k": ["1", "", " ", "2"], "a": ["p", "q", "r", "s"]})
    right = pd.DataFrame({"k": ["1", "", "2"], "x": ["A", "BLANK", "B"]})
    out, changes, stats = join_tables(left, right, on=["k"])
    assert len(out) == 4 and list(out["x"].fillna("-")) == ["A", "-", "-", "B"]
    assert stats["unmatched"] == 2 and any("blank" in c.text for c in changes)
    inner, _, _ = join_tables(left, right, on=["k"], how="inner")
    assert list(inner["a"]) == ["p", "s"]
