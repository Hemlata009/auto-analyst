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


def _role(values, name="col"):
    import pandas as pd
    return profile_table(pd.DataFrame({name: values})).columns[name].role_guess


def test_alphanumeric_column_is_not_number():
    assert _role(["u0", "u1", "u2", "u3", "u4"]) != "number"


def test_label_header_without_underscore():
    assert _role([str(100001 + i * 7) for i in range(20)], "orderid") == "label"
    assert _role([str(560001 + (i % 5)) for i in range(20)], "pincode") == "label"


def test_only_person_name_headers_are_personal():
    vals = ["Asha Rao", "Ben Cole", "Chen Wu", "Dev Rao"] * 3
    for h in ["name", "full_name", "first_name", "customer_name", "username"]:
        assert _role(vals, h) == "personal"
    for h in ["company_name", "product_name", "store_name", "city_name", "brand_name"]:
        assert _role(vals, h) != "personal"


def test_numeric_headers_ending_in_label_letters_stay_number():
    vals = [str(10.5 + i * 3.25) for i in range(20)]
    for h in ["amount_paid", "paid", "valid"]:
        assert _role(vals, h) == "number"


def test_label_headers_variants():
    vals = [str(100001 + i * 7) for i in range(20)]
    for h in ["orderid", "pincode", "postcode", "order_id", "zip_code"]:
        assert _role(vals, h) == "label"


def test_five_digit_money_is_not_a_date():   # C2
    salaries = ["45000", "52000", "61000", "38000", "47500", "70000", "29000", "55000"]
    assert _role(salaries, "salary") == "number"
    assert _role(["25000", "31000", "27999", "40250"] * 3, "order_value") == "number"
    assert _role(salaries, "col") == "number"


def test_excel_day_numbers_are_dates_with_date_header_or_other_dates():   # C2
    serials = ["46146", "46147", "46150", "46200", "46210", "46220"]
    assert _role(serials, "order_date") == "date"
    assert _role(serials, "opened_at") == "date"
    assert _role(serials + ["2026-05-04", "2026-05-09"], "col") == "date"


def test_sales_order_date_with_serials_is_still_date(samples):   # C2
    df, _ = load_table(samples["sales"]); p = profile_table(df)
    assert p.columns["order_date"].role_guess == "date" and p.columns["order_value"].role_guess == "number"


def test_comment_headers_with_sentences_are_text():   # I1
    vals = ["The delivery was late but the staff were kind", "Too slow to load on my phone today"] * 4
    assert _role(vals, "comments") == "text" and _role(vals, "feedback") == "text"
