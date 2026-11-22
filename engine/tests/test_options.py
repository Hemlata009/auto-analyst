import pytest

from aa_engine.load import inspect_file, load_table
from aa_engine.options import build_options, default_config
from aa_engine.packs import load_pack
from aa_engine.profile import profile_table
from aa_engine.types import recommended_value


def test_never_fill_money_offers_no_guessing(samples):
    df, _ = load_table(samples["finance"]); prof = profile_table(df)
    g = next(g for g in build_options(prof, load_pack("finance")) if g.key == "num:amount")
    assert [c.value for c in g.choices] == ["review", "keep", "drop"] and recommended_value(g) == "review"


def test_survey_blank_tokens_defaults(samples):
    df, _ = load_table(samples["survey"]); g = next(g for g in build_options(profile_table(df), load_pack("survey")) if g.key == "blanks")
    assert "n/a" in recommended_value(g) and "prefer not to say" not in recommended_value(g) and "0" not in recommended_value(g)


def test_options_only_for_problems_present(samples):
    df, _ = load_table(samples["marketing"]); keys = {g.key for g in build_options(profile_table(df), load_pack("marketing"))}
    assert "header" not in keys and "tz" in keys and "dup" in keys


def test_default_config_is_complete(samples):
    df, _ = load_table(samples["hr"]); prof = profile_table(df); pack = load_pack("hr")
    cfg = default_config(prof, pack); groups = build_options(prof, pack)
    assert set(cfg.choices) == {g.key for g in groups if not g.key.startswith("rule:")} and cfg.choices["blankmeans:exit_date"] == "active"


def test_finance_dash_and_dup(samples):
    df, _ = load_table(samples["finance"]); keys = {g.key: g for g in build_options(profile_table(df), load_pack("finance"))}
    assert [c.value for c in keys["dashzero"].choices] == ["zero", "blank"] and recommended_value(keys["dashzero"]) == "zero"
    assert recommended_value(keys["dup"]) == "key" and [c.value for c in keys["dup"].choices] == ["exact", "key", "keep"]
    assert "-" not in [c.value for c in keys["blanks"].choices]


def test_ops_and_churn_blank_means(samples):
    df, _ = load_table(samples["ops"]); g = {g.key: g for g in build_options(profile_table(df), load_pack("ops"))}
    assert recommended_value(g["blankmeans:resolved_at"]) == "active" and "0" in recommended_value(g["blanks"])
    assert recommended_value(g["dupKeep"]) == "last" and recommended_value(g["dup"]) == "key"
    df, _ = load_table(samples["churn"]); keys = {g.key for g in build_options(profile_table(df), load_pack("churn"))}
    assert "blankmeans:cancel_date" in keys


def test_extra_evidence_adds_header_junk_spell_trim(samples):
    df, _ = load_table(samples["sales"]); info = inspect_file(samples["sales"])
    keys = {g.key for g in build_options(profile_table(df), load_pack("sales"), df, info)}
    assert {"header", "junk", "pii", "spell:city", "dateRead", "numtext", "out:order_value"} <= keys
    assert default_config(profile_table(df), load_pack("sales"), df, info).header_row == info.header_row


@pytest.mark.parametrize("pid", ["sales", "marketing", "churn", "hr", "finance", "survey", "ops"])
def test_every_pack_builds_and_configs_validate(samples, pid):
    df, _ = load_table(samples[pid]); prof = profile_table(df)
    groups = build_options(prof, load_pack(pid)); cfg = default_config(prof, load_pack(pid))
    assert len({g.key for g in groups}) == len(groups)
    assert cfg.pack == pid and cfg.roles and all(r.column in df.columns for r in cfg.rules)


def test_calc_group_and_sheet(samples):
    df, _ = load_table(samples["sales"]); g = {g.key: g for g in build_options(profile_table(df), load_pack("sales"))}
    assert [c.value for c in g["calc"].choices] == ["none", "unit_price"] and recommended_value(g["calc"]) == "unit_price"
    df, _ = load_table(samples["ops"]); g = {g.key: g for g in build_options(profile_table(df), load_pack("ops"))}
    assert "days_to_resolve" in [c.value for c in g["calc"].choices]
    df, _ = load_table(samples["survey"]); assert "calc" not in {g.key for g in build_options(profile_table(df), load_pack("survey"))}
    from aa_engine.load import FileInfo
    info = inspect_file(samples["sales"]); info.sheets = ["Data", "Other"]
    s = next(g for g in build_options(profile_table(df), load_pack("survey"), None, info) if g.key == "sheet")
    assert [c.value for c in s.choices] == ["Data", "Other"] and recommended_value(s) == "Data"


def test_marketing_key_dup_offered(samples):
    df, _ = load_table(samples["marketing"]); g = {g.key: g for g in build_options(profile_table(df), load_pack("marketing"))}
    assert [c.value for c in g["dup"].choices] == ["exact", "key", "keep"] and recommended_value(g["dup"]) == "key"


def test_default_config_stores_exact_spelling_mapping(samples):   # C1
    df, _ = load_table(samples["survey"]); pack = load_pack("survey")
    cfg = default_config(profile_table(df), pack, df)
    assert cfg.choices["spell:q2_satisfaction"] == "merge"
    assert cfg.spelling["q2_satisfaction"] == {"satisfied": "Satisfied", "SATISFIED": "Satisfied",
                                               "Satisifed": "Satisfied", "Neutrl": "Neutral",
                                               "unsatisfied": "Unsatisfied"}


def _cfg_with_blanks(samples, tmp_path, name, col):
    raw, _ = load_table(samples[name]); raw.loc[list(range(3, 13)), col] = ""
    return build_options(profile_table(raw), load_pack(name), raw)


def test_generic_pack_never_guesses_money(tmp_path):   # I1
    import pandas as pd
    df = pd.DataFrame({"item": [f"I{i}" for i in range(9)], "unit_price": ["10", "", "30", "12", "", "9", "8", "7", "6"]})
    g = next(g for g in build_options(profile_table(df), load_pack("generic"), df) if g.key == "num:unit_price")
    assert [c.value for c in g.choices] == ["review", "keep", "drop"]


def test_churn_fee_lookup_still_offered_but_no_guess(samples, tmp_path):   # I1
    g = next(g for g in _cfg_with_blanks(samples, tmp_path, "churn", "monthly_fee") if g.key == "num:monthly_fee")
    assert [c.value for c in g.choices] == ["lookup", "review", "keep", "drop"] and recommended_value(g) == "lookup"


def test_none_is_not_ticked_as_blank():   # I9: "None" can be a real category
    import pandas as pd
    df = pd.DataFrame({"discount": ["None", "Festive", "None", "Coupon"] * 3, "x": ["na", "1", "2", "3"] * 3})
    g = next(g for g in build_options(profile_table(df), load_pack("generic"), df) if g.key == "blanks")
    assert "none" not in recommended_value(g) and "na" in recommended_value(g)
