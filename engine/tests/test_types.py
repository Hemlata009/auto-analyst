from aa_engine.errors import LoadError
from aa_engine.types import Choice, OptionGroup, RunConfig, recommended_value


def test_runconfig_round_trips_through_json():
    cfg = RunConfig(pack="sales", roles={"age": "number"}, choices={"dup": "exact", "blanks": ["empty", "na"]})
    assert RunConfig.model_validate_json(cfg.model_dump_json()) == cfg


def test_recommended_value_single_and_multi():
    single = OptionGroup(key="dup", stage="clean", label="x", choices=[Choice(value="a", label="A"), Choice(value="b", label="B", recommended=True)])
    multi = OptionGroup(key="blanks", stage="clean", label="x", multi=True, choices=[Choice(value="e", label="E", recommended=True), Choice(value="z", label="Z"), Choice(value="n", label="N", recommended=True)])
    assert recommended_value(single) == "b"
    assert recommended_value(multi) == ["e", "n"]


def test_recommended_value_skips_disabled_when_none_recommended():
    g = OptionGroup(key="p", stage="shape", label="x", choices=[Choice(value="a", label="A", disabled_reason="no data"), Choice(value="b", label="B")])
    assert recommended_value(g) == "b"


def test_load_error_carries_code_and_message():
    e = LoadError("empty", "This file has column names but no data rows.")
    assert e.code == "empty" and "no data rows" in str(e)
