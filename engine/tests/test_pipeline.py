from datetime import date

import pandas as pd
import pytest

from aa_engine import (
    build_options, default_config, inspect_file, load_pack, load_table, profile_table,
)
from aa_engine.pipeline import (
    STAGE_ORDER, check_settings, load_settings, run_pipeline, save_settings, stale_stages,
)

TODAY = date(2026, 10, 20)


def test_pipeline_is_deterministic(samples):
    cfg = default_config(profile_table(load_table(samples["sales"])[0]), load_pack("sales"))
    a = run_pipeline([samples["sales"]], cfg, TODAY)
    b = run_pipeline([samples["sales"]], cfg, TODAY)
    pd.testing.assert_frame_equal(a.df, b.df)
    assert a.changes == b.changes


def test_row_accounting_adds_up(samples):
    cfg = default_config(profile_table(load_table(samples["survey"])[0]), load_pack("survey"))
    r = run_pipeline([samples["survey"]], cfg, TODAY)
    assert r.rows_in - r.rows_out == sum(c.rows_removed for cs in r.changes.values() for c in cs)
    assert set(r.changes) == set(STAGE_ORDER)


def test_settings_round_trip(tmp_path, samples):
    cfg = default_config(profile_table(load_table(samples["ops"])[0]), load_pack("ops"))
    save_settings(cfg, tmp_path / "s.json")
    assert load_settings(tmp_path / "s.json") == cfg


def test_unknown_settings_version_is_plain_error(tmp_path):
    p = tmp_path / "s.json"
    p.write_text('{"version": 99, "pack": "sales"}', encoding="utf-8")
    with pytest.raises(ValueError, match="version"):
        load_settings(p)


def test_settings_on_changed_file_reports_mismatch_and_still_runs(tmp_path, samples):   # Review Focus 5
    df, _ = load_table(samples["sales"])
    df["age"] = ["31" if i % 7 else "" for i in range(len(df))]   # sample has no age column; add one with blanks
    cfg = default_config(profile_table(df), load_pack("sales"), df)
    assert "num:age" in cfg.choices
    old = tmp_path / "this_month.csv"
    df.to_csv(old, index=False)
    changed = df.rename(columns={"age": "customer_age"}).drop(columns=["city"])
    p = tmp_path / "next_month.csv"
    changed.to_csv(p, index=False)
    mism = check_settings(cfg, profile_table(load_table(p)[0]))
    assert {(m.kind, m.column) for m in mism} >= {("missing", "age"), ("missing", "city"), ("new", "customer_age")}
    r = run_pipeline([p], cfg, TODAY)
    assert any("age" in s for s in r.skipped)
    assert any("city" in s for s in r.skipped)


def test_type_change_reported(tmp_path, samples):
    df, _ = load_table(samples["sales"])
    cfg = default_config(profile_table(df), load_pack("sales"))
    df["quantity"] = ["abc"] * len(df)
    mism = check_settings(cfg, profile_table(df))
    assert ("type_changed", "quantity") in {(m.kind, m.column) for m in mism}


def test_stale_stages(samples):
    prof = profile_table(load_table(samples["sales"])[0])
    pack = load_pack("sales")
    groups = build_options(prof, pack)
    old = default_config(prof, pack)
    new = old.model_copy(deep=True)
    new.choices["trim"] = "leave"
    assert stale_stages(old, new, groups) == {"clean", "rules", "shape"}
    assert stale_stages(old, old.model_copy(deep=True), groups) == set()
    new = old.model_copy(deep=True)
    new.roles["city"] = "ignore"
    assert stale_stages(old, new, groups) == {"columns", "clean", "rules", "shape"}
    new = old.model_copy(deep=True)
    new.exclude = []
    assert stale_stages(old, new, groups) == {"clean", "rules", "shape"}   # exclusions run before cleaning (I2)


def test_skipped_choices_do_not_crash_pipeline(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"))
    cfg.choices["num:zzz"] = "median"
    cfg.choices["spell:qqq"] = "merge"
    r = run_pipeline([p], cfg, TODAY)
    assert len(r.skipped) == 2 and r.rows_out == 2
    assert "Skipped 'Blank numbers' for zzz: column not found" in r.skipped


def test_exclusion_sees_raw_emails_then_emails_are_masked(tmp_path):
    from aa_engine.types import RowFilter
    p = tmp_path / "s.csv"
    p.write_text("respondent_id,email,score\n1,a@gmail.com,5\n2,boss@ourstore.in,6\n3,c@yahoo.com,7\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.roles["email"] = "personal"
    cfg.choices["pii"] = "mask"
    cfg.exclude = [RowFilter(key="staff", label="Staff", column="email", op="contains", value="@ourstore.in")]
    cfg.choices["exclude"] = ["staff"]
    r = run_pipeline([p], cfg, TODAY)
    assert r.rows_out == 2 and r.rows_in - r.rows_out == 1
    assert all("****" in e and "gmail" in e or "****" in e for e in r.df["email"])
    assert not any("ourstore" in e for e in r.df["email"])
    assert any(c.stage == "columns" for c in r.changes["columns"])


def test_never_fill_guard_refuses_guessing_from_settings(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("respondent_id,q2_satisfaction\n1,Good\n2,\n3,Good\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("survey"), df)
    cfg.choices["cat:q2_satisfaction"] = "frequent"
    r = run_pipeline([p], cfg, TODAY)
    assert "Did not fill q2_satisfaction: money, ratings, survey answers and written comments are never guessed." in r.skipped
    assert (r.df["q2_satisfaction"] == "").sum() == 1


def test_pipeline_applies_only_stored_spelling_and_lists_new_ones(tmp_path):   # C1
    p = tmp_path / "x.csv"
    p.write_text("city\n" + "Mumbai\n" * 10 + "Chennai\n" * 10 + "mumbai\nChenai\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.spelling = {"city": {"mumbai": "Mumbai"}}   # saved last month: Chenai was not there yet
    cfg.choices["spell:city"] = "merge"
    cfg.choices["dup"] = "keep"
    r = run_pipeline([p], cfg, TODAY)
    assert sorted(r.df["city"].unique()) == ["Chenai", "Chennai", "Mumbai"]
    assert any("Chenai" in s and "Chennai" in s for s in r.skipped)


def test_text_columns_are_never_filled_even_if_settings_ask(tmp_path):   # I1
    p = tmp_path / "x.csv"
    p.write_text("id,remark\n1,ok\n2,\n3,ok\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.roles["remark"] = "text"
    cfg.choices["cat:remark"] = "frequent"
    r = run_pipeline([p], cfg, TODAY)
    assert any("Did not fill remark" in s for s in r.skipped) and (r.df["remark"] == "").sum() == 1


def test_extra_spaces_are_tidied_before_copies_fills_and_spelling(tmp_path):   # I2
    p = tmp_path / "x.csv"
    p.write_text("id,city\n1,Pune\n1,Pune \n2, Pune\n3,Delhi\n4,Delhi\n5,\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.choices.update({"trim": "trim", "dup": "exact", "cat:city": "frequent"})
    r = run_pipeline([p], cfg, TODAY)
    assert r.rows_out == 5 and list(r.df["city"]) == ["Pune", "Pune", "Delhi", "Delhi", "Delhi"]


def test_exclusions_run_before_fills_so_test_rows_do_not_shape_medians(tmp_path):   # I2
    from aa_engine.types import RowFilter
    p = tmp_path / "x.csv"
    p.write_text("order_id,qty\nTEST1,1000\nTEST2,1000\nTEST3,1000\nA1,1\nA2,2\nA3,3\nA4,\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.exclude = [RowFilter(key="t", label="Test orders", column="order_id", op="startswith", value="TEST")]
    cfg.choices.update({"num:qty": "median", "exclude": ["t"]})
    r = run_pipeline([p], cfg, TODAY)
    assert r.rows_out == 4 and r.df["qty"].tolist() == [1.0, 2.0, 3.0, 2.0]
    assert any("Test orders" in c.text for c in r.changes["shape"])


def test_exclusion_changes_make_cleaning_stale(samples):   # I2: exclusions run before cleaning
    prof = profile_table(load_table(samples["sales"])[0]); pack = load_pack("sales")
    old = default_config(prof, pack); new = old.model_copy(deep=True)
    new.choices["exclude"] = []
    assert stale_stages(old, new, build_options(prof, pack)) == {"clean", "rules", "shape"}


def test_ops_zero_is_blank_only_in_csat(tmp_path):   # I9
    p = tmp_path / "t.csv"
    p.write_text("ticket_id,opened_at,resolved_at,csat,priority,reopened\n"
                 + "".join(f"T{i},2026-08-0{1 + i % 9} 10:00,2026-08-0{1 + i % 9} 12:00,{i % 6},Low,{i % 3}\n"
                           for i in range(30)), encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("ops"), df)
    assert "0" in cfg.choices["blanks"]
    r = run_pipeline([p], cfg, TODAY)
    assert r.df["csat"].isna().sum() == 5 and (r.df["reopened"] == 0).sum() == 10


def test_zero_token_never_blanks_number_columns_unless_pack_says(tmp_path):   # I9
    p = tmp_path / "x.csv"
    p.write_text("item,qty,region\n" + "".join(f"I{i},{i % 4},{'0' if i % 5 == 0 else 'North'}\n"
                                              for i in range(20)), encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.choices["blanks"] = ["empty", "0"]
    r = run_pipeline([p], cfg, TODAY)
    assert (r.df["qty"] == 0).sum() == 5 and (r.df["region"] == "").sum() == 4


def _xlsx(path, sheets):
    from openpyxl import Workbook
    wb = Workbook(); wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path)
    return path


def test_reused_settings_find_the_header_again(tmp_path):   # I3
    a = _xlsx(tmp_path / "a.xlsx", {"Data": [["Report"], ["by Ops"], ["id", "city"], ["1", "Pune"], ["2", "Delhi"]]})
    df, _ = load_table(a)
    cfg = default_config(profile_table(df), load_pack("generic"), df, inspect_file(a))
    assert cfg.header_row == 2 and cfg.choices["header"] == "auto"
    b = _xlsx(tmp_path / "b.xlsx", {"Data": [["id", "city"], ["3", "Pune"], ["4", "Delhi"], ["5", "Agra"]]})
    r = run_pipeline([b], cfg, TODAY)
    assert list(r.df.columns[:2]) == ["id", "city"] and r.rows_out == 3


def test_saved_header_row_past_the_end_falls_back_to_detection(tmp_path):   # I3
    p = tmp_path / "x.csv"
    p.write_text("id,city\n1,Pune\n2,Delhi\n", encoding="utf-8")
    with pytest.raises(ValueError, match="row 51"):
        load_table(p, header_row=50)
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.header_row = 50
    cfg.choices["header"] = "fixed"
    r = run_pipeline([p], cfg, TODAY)
    assert r.rows_out == 2 and any("row 51" in s for s in r.skipped)


def test_missing_sheet_falls_back_to_first_sheet_with_data(tmp_path):   # I3
    from aa_engine import LoadError
    p = _xlsx(tmp_path / "x.xlsx", {"Empty": [], "May": [["id", "city"], ["1", "Pune"], ["2", "Delhi"]]})
    assert inspect_file(p).sheet == "May"
    with pytest.raises(LoadError) as e:
        inspect_file(p, sheet="April")
    assert e.value.code == "sheet_not_found"
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    cfg.sheet = "April"
    r = run_pipeline([p], cfg, TODAY)
    assert r.rows_out == 2 and any("April" in s and "May" in s for s in r.skipped)


def test_new_personal_column_next_month_is_masked_and_reported(tmp_path):   # I10
    a = tmp_path / "a.csv"
    a.write_text("order_id,city\n1,Pune\n2,Delhi\n3,Agra\n", encoding="utf-8")
    df, _ = load_table(a)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    assert "pii" not in cfg.choices
    b = tmp_path / "b.csv"
    b.write_text("order_id,city,contact\n1,Pune,asha@gmail.com\n2,Delhi,ben@yahoo.com\n3,Agra,9876543210\n",
                 encoding="utf-8")
    mism = check_settings(cfg, profile_table(load_table(b)[0]))
    assert ("new_personal", "contact") in {(m.kind, m.column) for m in mism}
    r = run_pipeline([b], cfg, TODAY)
    assert all("****" in v or "xxxx" in v for v in r.df["contact"]) and not any("asha@" in v for v in r.df["contact"])
    assert any("contact" in c.text and "new" in c.text for c in r.changes["columns"])


def test_run_result_lists_renamed_columns(tmp_path):   # I7
    p = tmp_path / "x.csv"
    p.write_text("Order ID,Order Value,Review\nA1,10,ok\nA2,,ok\nA3,30,bad\n", encoding="utf-8")
    df, _ = load_table(p)
    cfg = default_config(profile_table(df), load_pack("generic"), df)
    assert cfg.choices["names"] == "clean" and cfg.choices["num:Order Value"] == "review"
    r = run_pipeline([p], cfg, TODAY)
    assert r.renamed == {"Order ID": "order_id", "Order Value": "order_value", "Review": "review"}
    assert {"_review", "order_value", "review"} <= set(r.df.columns)


def test_invalid_settings_file_gives_plain_error(tmp_path):   # D2
    from pydantic import ValidationError
    p = tmp_path / "s.json"
    p.write_text('{"version": 1, "pack": "sales", "rules": [{"key": "x", "op": "gt"}]}', encoding="utf-8")
    with pytest.raises(ValueError, match="settings file") as e:
        load_settings(p)
    assert not isinstance(e.value, ValidationError)


def test_numtext_leave_keeps_only_text_numbers_as_written(samples):   # D3
    df, _ = load_table(samples["sales"])
    cfg = default_config(profile_table(df), load_pack("sales"), df)
    cfg.choices["numtext"] = "leave"
    r = run_pipeline([samples["sales"]], cfg, date(2027, 1, 1))
    texts = [v for v in r.df["order_value"] if isinstance(v, str)]
    assert sorted(texts) == sorted(["₹1,25,000", "(1,200)", "₹2,50,000", "1,500", "(800)", "₹95,000"])
    assert sum(isinstance(v, float) and v == v for v in r.df["order_value"]) > 150
    assert pd.api.types.is_float_dtype(r.df["quantity"])
    assert any("left 6" in c.text for c in r.changes["shape"])
