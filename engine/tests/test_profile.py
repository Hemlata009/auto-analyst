from aa_engine.load import load_table
from aa_engine.profile import profile_table
from fixtures.make_samples import MANIFEST


def test_sales_profile_matches_manifest(samples):
    df, _ = load_table(samples["sales"]); p = profile_table(df); m = MANIFEST["sales"]
    assert p.exact_duplicates == m["exact_dups"]
    assert p.columns["order_date"].role_guess == "date" and p.columns["order_date"].excel_serials == m["excel_serials"]
    assert p.columns["order_value"].numbers_as_text == m["numbers_as_text"]
    assert set(p.personal) == {"customer_email", "customer_phone"}
    assert p.columns["store_code"].role_guess == "label"   # R3: store_code replaces pin_code
    assert p.columns["city"].blank_like.get("na", 0) == m["blank_tokens"]["na"]


def test_hr_sensitive_columns(samples):
    df, _ = load_table(samples["hr"]); p = profile_table(df)
    assert set(p.sensitive) == {"gender", "date_of_birth"}


def test_profile_never_guesses_measure(samples):
    df, _ = load_table(samples["finance"]); p = profile_table(df)
    assert all(c.role_guess != "measure" for c in p.columns.values())
