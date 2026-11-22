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


@pytest.mark.parametrize("name,col", [("finance", "amount"), ("survey", "q2_satisfaction"), ("hr", "salary")])
def test_never_fill_cells_stay_blank_in_every_pack(samples, tmp_path, name, col):
    pack = load_pack(name)
    raw, _ = load_table(samples[name])
    if name == "hr":   # hr never_fill is ^rating$; the sample has no rating column, so add one
        col = "rating"
        raw[col] = [str(1 + i % 5) for i in range(len(raw))]
    blanks = list(range(3, 13))
    raw.loc[blanks, col] = ""
    p = tmp_path / f"{name}.csv"
    raw.to_csv(p, index=False)
    cfg = default_config(profile_table(raw), pack, raw, inspect_file(p))
    assert col in "".join(k for k in cfg.choices if k.endswith(col)) and cfg.choices[
        f"num:{col}" if f"num:{col}" in cfg.choices else f"cat:{col}"] == "review"
    r = run_pipeline([p], cfg, TODAY)
    blank = r.df[col].isna() | (r.df[col].astype(str).str.strip() == "")
    assert blank.sum() >= 1 and r.df.loc[blank, "_review"].all() and r.df["_review"].sum() == blank.sum()
    assert not any("Filled" in c.text and col in c.text for cs in r.changes.values() for c in cs)


def _default_run(samples, name):
    path = samples[name]
    raw, _ = load_table(path)
    cfg = default_config(profile_table(raw), load_pack(name), raw, inspect_file(path))
    return raw, cfg, run_pipeline([path], cfg, TODAY)


def test_survey_satisfaction_answers_keep_their_meaning(samples):   # C1
    raw, cfg, r = _default_run(samples, "survey")
    before = raw["q2_satisfaction"].str.strip().str.lower().value_counts()
    after = r.df["q2_satisfaction"].value_counts()
    removed = len(raw) - r.rows_out   # rows removed as copies; compare shares, not exact counts
    assert set(after.index) == {"Satisfied", "Neutral", "Unsatisfied"}
    assert after["Satisfied"] >= before["satisfied"] - removed
    assert after["Unsatisfied"] <= before["unsatisfied"]


def test_five_digit_salaries_stay_money_after_a_default_run(samples, tmp_path):   # C2
    raw, _ = load_table(samples["hr"])
    raw["salary"] = [str(30000 + (i * 137) % 40000) for i in range(len(raw))]
    p = tmp_path / "hr.csv"
    raw.to_csv(p, index=False)
    cfg = default_config(profile_table(raw), load_pack("hr"), raw, inspect_file(p))
    assert cfg.roles["salary"] == "number"
    r = run_pipeline([p], cfg, TODAY)
    assert pd.api.types.is_float_dtype(r.df["salary"]) and r.df["salary"].min() >= 30000


@pytest.mark.parametrize("name,col", [("sales", "order_value"), ("marketing", "spend"), ("hr", "salary"),
                                      ("ops", "csat"), ("survey", "comments"), ("finance", "amount")])
def test_money_ratings_and_comments_are_never_filled_by_default(samples, tmp_path, name, col):   # I1
    raw, _ = load_table(samples[name])
    raw.loc[list(range(3, 13)), col] = ""
    p = tmp_path / f"{name}.csv"
    raw.to_csv(p, index=False)
    cfg = default_config(profile_table(raw), load_pack(name), raw, inspect_file(p))
    key = f"num:{col}" if f"num:{col}" in cfg.choices else f"cat:{col}"
    assert cfg.choices[key] == "review", cfg.choices.get(key)
    r = run_pipeline([p], cfg, TODAY)
    assert not any(c.text.startswith("Filled") and c.column == col for cs in r.changes.values() for c in cs)
    blank = r.df[col].isna() | (r.df[col].astype(str).str.strip() == "")
    assert blank.sum() >= 1 and r.df.loc[blank, "_review"].all()


# ---- I12: value-level checks for every pack on the default settings
# The spelling problems make_samples injects, written as typo -> real value.
INTENDED_MERGES = {
    "sales": {"city": {"Mumbay": "Mumbai", "Dehli": "Delhi", "pune": "Pune", "Chenai": "Chennai",
                       "MUMBAI ": "Mumbai", "delhi": "Delhi"}},
    "marketing": {"source": {"Googel": "google", "FaceBook": "facebook", "newsltter": "newsletter",
                             "GOOGLE": "google"}},
    "churn": {"plan": {"basic": "Basic", "PRO": "Pro", "Pro ": "Pro", "Tem": "Team"}},
    "hr": {"department": {"sales": "Sales", "Tehc": "Tech", "OPS": "Ops", "Hr ": "HR"}},
    "finance": {"vendor": {"acme ltd": "Acme Ltd", "Globex ": "Globex", "Initec": "Initech", "UMBRELLA": "Umbrella"}},
    "survey": {"q2_satisfaction": {"satisfied": "Satisfied", "Satisifed": "Satisfied", "SATISFIED": "Satisfied",
                                   "Neutrl": "Neutral", "unsatisfied": "Unsatisfied"}},
    "ops": {},
}
NUMBER_COLUMNS = {
    "sales": ["quantity", "order_value"], "marketing": ["sessions", "spend"], "churn": ["monthly_fee"],
    "hr": ["salary"], "finance": ["amount", "tax"], "survey": ["duration_seconds", "q1_score"], "ops": ["csat"],
}
PACKS = ["sales", "marketing", "churn", "hr", "finance", "survey", "ops"]


def _tidy(v) -> str:
    return " ".join(str(v).split())


def _values(s: pd.Series) -> set[str]:
    return {_tidy(v) for v in s.fillna("") if _tidy(v)}


@pytest.mark.parametrize("name", PACKS)
def test_category_values_change_only_by_intended_merges(samples, name):
    raw, cfg, r = _default_run(samples, name)
    tokens = {t.lower() for t in cfg.choices.get("blanks", []) if t != "empty"}
    intended = INTENDED_MERGES[name]
    merged = 0
    for col, role in cfg.roles.items():
        if role != "category" or col not in r.df.columns:
            continue
        mapping = {_tidy(k): v for k, v in cfg.spelling.get(col, {}).items()}
        assert mapping.items() <= {_tidy(k): v for k, v in intended.get(col, {}).items()}.items(), col
        merged += len(mapping)
        before = {mapping.get(v, v) for v in _values(raw[col]) if v.lower() not in tokens}
        assert _values(r.df[col]) == before, col
    if intended:
        assert merged * 2 >= sum(len(m) for m in intended.values())


@pytest.mark.parametrize("name", PACKS)
def test_number_columns_stay_numbers_and_never_fill_columns_are_not_filled(samples, name):
    from aa_engine.packs import never_fill_columns
    raw, cfg, r = _default_run(samples, name)
    for col in NUMBER_COLUMNS[name]:
        assert cfg.roles[col] in ("number", "measure"), (col, cfg.roles[col])
        assert pd.api.types.is_float_dtype(r.df[col]), col
    never = never_fill_columns(load_pack(name), [c for c in r.df.columns if c in raw.columns], cfg.roles)
    assert set(NUMBER_COLUMNS[name]) - {"quantity", "sessions", "tax", "duration_seconds", "q1_score"} <= never
    for col in never:
        assert f"{col}_was_blank" not in r.df.columns, col
        assert not any(c.column == col and c.text.startswith("Filled") for cs in r.changes.values() for c in cs), col
        filled = r.df[col].notna() & (r.df[col].astype(str).str.strip() != "")
        written = raw[col].fillna("").str.strip() != ""
        assert int(filled.sum()) <= int(written.sum()), col
