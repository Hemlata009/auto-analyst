import pandas as pd
import pytest

from aa_engine.load import load_table
from aa_engine.packs import detect_pack, list_packs, load_pack
from aa_engine.profile import profile_table

IDS = ["sales", "marketing", "churn", "hr", "finance", "survey", "ops"]


@pytest.mark.parametrize("pid", IDS)
def test_each_sample_detects_its_pack(samples, pid):
    df, _ = load_table(samples[pid])
    assert detect_pack(profile_table(df))[0] == pid


def test_unknown_data_is_generic():
    assert detect_pack(profile_table(pd.DataFrame({"x": ["1"], "y": ["a"]})))[0] == "generic"


def test_no_date_sample_is_generic(samples):
    df, _ = load_table(samples["no_date"])
    assert detect_pack(profile_table(df))[0] == "generic"


def test_all_packs_load_in_order():
    assert [p.id for p in list_packs()] == IDS
    assert load_pack("survey").keep_default == "last" and load_pack("finance").dash_means_zero
    assert load_pack("marketing").timezone_from == "UTC" and load_pack("generic").id == "generic"


def test_time_zone_columns_come_from_pack_data():   # pack-specific names live in YAML, not in code
    assert load_pack("marketing").time_columns == ["utc", "timestamp"]
    import inspect
    from aa_engine import pipeline
    assert "timestamp" not in inspect.getsource(pipeline)
