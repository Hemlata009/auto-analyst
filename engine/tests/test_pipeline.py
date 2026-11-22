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
    assert stale_stages(old, new, groups) == {"shape"}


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
