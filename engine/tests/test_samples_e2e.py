from datetime import date

import pandas as pd
import pytest
from fixtures.make_samples import MANIFEST

from aa_engine import default_config, inspect_file, load_pack, load_table, profile_table
from aa_engine.pipeline import run_pipeline

TODAY = date(2027, 1, 1)   # after every sample date, so only real problems are removed

# Rows the default settings must remove, from MANIFEST: loader junk + copies + other injected repeats.
# MANIFEST double_fired / dup_invoices / repeat_* count EXTRA rows on top of exact_dups (checked in make_samples).
def _expected_removed(name: str) -> int:
    m = MANIFEST[name]
    extra = m.get("double_fired", 0) + m.get("dup_invoices", 0) + m.get("repeat_emails", 0) + m.get("repeat_ticket_rows", 0)
    return m["junk_rows"] + m["exact_dups"] + extra


@pytest.mark.parametrize("name", ["sales", "marketing", "churn", "hr", "finance", "survey", "ops"])
def test_default_run_resolves_manifest_problems(samples, name):
    path = samples[name]
    pack = load_pack(name)
    raw, _ = load_table(path)
    cfg = default_config(profile_table(raw), pack, raw, inspect_file(path))
    r = run_pipeline([path], cfg, TODAY)
    m = MANIFEST[name]
    removed = sum(c.rows_removed for cs in r.changes.values() for c in cs)
    assert r.rows_in - r.rows_out == removed == _expected_removed(name)
    assert r.rows_in == m["rows"] + m["junk_rows"]
    assert not r.df.astype(str).duplicated().any()
    for tok, rec in pack.blank_tokens.items():
        if rec and tok in cfg.choices.get("blanks", []):
            hit = r.df.apply(lambda s: s.map(lambda v: isinstance(v, str) and v.strip().lower() == tok))
            assert not hit.any().any(), tok
    for col, role in cfg.roles.items():
        if role == "date" and col in r.df.columns:
            assert pd.api.types.is_datetime64_any_dtype(r.df[col]), col


def test_never_fill_columns_get_no_invented_values(samples):
    path = samples["finance"]
    raw, _ = load_table(path)
    cfg = default_config(profile_table(raw), load_pack("finance"), raw, inspect_file(path))
    assert cfg.choices["num:amount"] == "review"
    r = run_pipeline([path], cfg, TODAY)
    assert r.df["amount"].isna().sum() == MANIFEST["finance"]["blank_amounts"]
    assert r.df["_review"].sum() == MANIFEST["finance"]["blank_amounts"]
