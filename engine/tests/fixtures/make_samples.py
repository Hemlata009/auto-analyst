"""Seeded sample-file generator. One small realistic file per pack, with exact injected problem counts.

MANIFEST holds the counts. Fixed counts are written literally; counts that depend on the final row
set (rows, and a few derived ones) are filled in by the generators, deterministically for a seed.
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import msoffcrypto
from openpyxl import Workbook

PASSWORD = "test"
_COMMON = ("rows", "exact_dups", "junk_rows", "title_rows", "excel_serials", "numbers_as_text",
           "outliers", "spelling_variants", "pii_columns")


def _base() -> dict:
    d = {k: 0 for k in _COMMON}
    d["blank_tokens"] = {}
    return d


MANIFEST: dict[str, dict] = {
    "sales": {**_base(), "exact_dups": 5, "junk_rows": 3, "title_rows": 2, "excel_serials": 12,
              "numbers_as_text": 6, "outliers": 3, "spelling_variants": 6, "pii_columns": 2,
              "blank_tokens": {"na": 4, "n/a": 3, "null": 3, "-": 3, "999": 2, "0": 2}},
    "marketing": {**_base(), "exact_dups": 4, "outliers": 2, "spelling_variants": 4,
                  "blank_tokens": {"-": 5}, "double_fired": 6, "not_set": 9, "direct": 0},
    "churn": {**_base(), "exact_dups": 3, "title_rows": 1, "spelling_variants": 4,
              "blank_cancel": 0},
    "hr": {**_base(), "exact_dups": 2, "outliers": 2, "spelling_variants": 4, "pii_columns": 2,
           "monthly_salaries": 20, "blank_exit": 0},
    "finance": {**_base(), "exact_dups": 3, "junk_rows": 1, "title_rows": 1, "numbers_as_text": 5,
                "outliers": 2, "spelling_variants": 4, "blank_tokens": {"-": 6}, "dash_cells": 6,
                "dup_invoices": 5, "blank_amounts": 4},
    "survey": {**_base(), "exact_dups": 2, "spelling_variants": 5, "pii_columns": 1,
               "blank_tokens": {"n/a": 6}, "speeders": 7, "repeat_emails": 8},
    "ops": {**_base(), "exact_dups": 2, "outliers": 2, "blank_tokens": {"0": 12},
            "repeat_ticket_rows": 10, "open_tickets": 25},
}


class _Pool:
    """Hands out distinct row indexes so injected problems never overlap."""

    def __init__(self, rng: random.Random, n: int):
        self.idx = rng.sample(range(n), n)

    def take(self, k: int) -> list[int]:
        out, self.idx = self.idx[:k], self.idx[k:]
        return out


def _finish(rng, rows, pool, n_dups):
    """Append exact copies of rows the injections never touched, then shuffle."""
    rows = list(rows)
    rows += [dict(rows[i]) for i in pool.take(n_dups)]
    rng.shuffle(rows)
    return rows


def _write_xlsx(path, header, rows, title=(), blank_at=None, trailing=()):
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    for t in title:
        ws.append([t])
    ws.append(header)
    for i, r in enumerate(rows):
        if blank_at is not None and i == blank_at:
            ws.append([])
        ws.append([r[h] for h in header])
    for t in trailing:
        ws.append(t)
    wb.save(path)


def _write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow([r[h] for h in header])


def _d(rng, start, span):
    return start + timedelta(days=rng.randrange(span))


def _sales(rng, out):
    n = 195
    cities = ["Mumbai", "Delhi", "Pune", "Chennai", "Kolkata"]
    prods = {"Pen": 12.5, "Notebook": 80.0, "Bag": 650.0, "Lamp": 799.0, "Chair": 3200.0}
    rows = []
    for i in range(n):
        p = rng.choice(list(prods))
        q = rng.randint(1, 20)
        rows.append({"order_id": f"ORD{1000 + i}", "order_date": _d(rng, date(2026, 1, 1), 365),
                     "store_code": f"{rng.randint(100, 9999):05d}", "city": rng.choice(cities), "product": p,
                     "quantity": q, "order_value": round(q * prods[p] * rng.uniform(0.9, 1.1), 2),
                     "customer_email": f"cust{i}@example.com",
                     "customer_phone": f"9{rng.randint(10**8, 10**9 - 1)}"})
    pool = _Pool(rng, n)
    for i in pool.take(12):   # Excel serial numbers stored as plain numbers (46146 = 4 May 2026)
        rows[i]["order_date"] = (rows[i]["order_date"] - date(1899, 12, 30)).days
    for i, t in zip(pool.take(6), ["₹1,25,000", "(1,200)", "₹2,50,000", "1,500", "(800)", "₹95,000"]):
        rows[i]["order_value"] = t
    for i, v in zip(pool.take(3), [9_500_000, 8_800_000, 12_000_000]):
        rows[i]["order_value"] = v
    for tok, k in (("NA", 4), ("N/A", 3), ("null", 3)):
        for i in pool.take(k):
            rows[i]["city"] = tok
    for i, v in zip(pool.take(6), ["Mumbay", "Dehli", "pune", "Chenai", "MUMBAI ", "delhi"]):
        rows[i]["city"] = v
    for tok, k in (("-", 3), ("999", 2), ("0", 2)):
        for i in pool.take(k):
            rows[i]["quantity"] = tok if tok == "-" else int(tok)
    rows = _finish(rng, rows, pool, 5)
    MANIFEST["sales"]["rows"] = len(rows)
    p = out / "sales.xlsx"
    _write_xlsx(p, list(rows[0]), rows, title=["Orders Jan-May 2026", "Prepared by Sales Ops"], blank_at=50,
                trailing=[["Total", "", "", "", "", "", 123456], ["Notes: values in INR"]])
    return p


def _marketing(rng, out):
    n = 176
    srcs = ["google", "facebook", "newsletter", "(direct)", "bing"]
    rows = []
    for i in range(n):
        t = datetime(2026, 10, 1) + timedelta(seconds=rng.randrange(31 * 86400))
        rows.append({"event_id": f"E{i:05d}", "user_id": f"U{rng.randint(1, 80):03d}",
                     "timestamp_utc": t.isoformat(sep=" "), "source": rng.choice(srcs),
                     "medium": "organic", "campaign": rng.choice(["diwali", "launch", "brand"]),
                     "sessions": rng.randint(1, 9), "spend": round(rng.uniform(100, 900), 2)})
    pool = _Pool(rng, n)
    for i in pool.take(9):
        rows[i]["source"] = "(not set)"
    for i in pool.take(5):
        rows[i]["spend"] = "-"
    for i in pool.take(2):
        rows[i]["spend"] = 250000
    for i, v in zip(pool.take(4), ["Googel", "FaceBook", "newsltter", "GOOGLE"]):
        rows[i]["source"] = v
    extra = []
    for i in pool.take(6):   # double-fired: same user, one second later, new event id
        r = dict(rows[i])
        r["event_id"] = "X" + r["event_id"]
        r["timestamp_utc"] = (datetime.fromisoformat(r["timestamp_utc"]) + timedelta(seconds=1)).isoformat(sep=" ")
        extra.append(r)
    rows += extra
    rows = _finish(rng, rows, pool, 4)
    m = MANIFEST["marketing"]
    m["rows"] = len(rows)
    m["direct"] = sum(r["source"] == "(direct)" for r in rows)
    p = out / "marketing.csv"
    _write_csv(p, list(rows[0]), rows)
    return p


def _churn(rng, out):
    n = 207
    rows = []
    for i in range(n):
        rows.append({"customer_id": f"C{i:04d}", "signup_date": _d(rng, date(2025, 1, 1), 500), "cancel_date": None,
                     "plan": rng.choice(["Basic", "Pro", "Team"]), "monthly_fee": rng.choice([299, 599, 1499]),
                     "country": rng.choice(["India", "UAE", "USA"])})
    pool = _Pool(rng, n)
    for i in pool.take(57):
        rows[i]["cancel_date"] = rows[i]["signup_date"] + timedelta(days=rng.randint(20, 300))
    for i, v in zip(pool.take(4), ["basic", "PRO", "Pro ", "Tem"]):
        rows[i]["plan"] = v
    rows = _finish(rng, rows, pool, 3)
    m = MANIFEST["churn"]
    m["rows"] = len(rows)
    m["blank_cancel"] = sum(r["cancel_date"] is None for r in rows)
    p = out / "churn.xlsx"
    _write_xlsx(p, list(rows[0]), rows, title=["Subscriptions 2026"])
    return p


def _hr(rng, out):
    n = 158
    rows = []
    for i in range(n):
        rows.append({"employee_id": f"EMP{i:04d}", "department": rng.choice(["Sales", "Ops", "Tech", "HR"]),
                     "gender": rng.choice(["F", "M", "Other"]), "date_of_birth": _d(rng, date(1970, 1, 1), 9000),
                     "join_date": _d(rng, date(2015, 1, 1), 3500), "exit_date": None,
                     "salary": rng.randint(30, 120) * 10000, "pay_period": "Yearly",
                     "city": rng.choice(["Pune", "Delhi", "Mumbai"])})
    pool = _Pool(rng, n)
    for i in pool.take(28):
        rows[i]["exit_date"] = rows[i]["join_date"] + timedelta(days=rng.randint(100, 2000))
    for i in pool.take(20):
        rows[i]["salary"] = rows[i]["salary"] // 12
        rows[i]["pay_period"] = "Monthly"
    for i, v in zip(pool.take(2), [9_900_000, 12_500_000]):
        rows[i]["salary"] = v
    for i, v in zip(pool.take(4), ["sales", "Tehc", "OPS", "Hr "]):
        rows[i]["department"] = v
    rows = _finish(rng, rows, pool, 2)
    m = MANIFEST["hr"]
    m["rows"] = len(rows)
    m["blank_exit"] = sum(r["exit_date"] is None for r in rows)
    m["monthly_salaries"] = sum(r["pay_period"] == "Monthly" for r in rows)
    p = out / "hr.xlsx"
    _write_xlsx(p, list(rows[0]), rows)
    return p


def _finance(rng, out):
    n = 162
    vendors = ["Acme Ltd", "Globex", "Initech", "Umbrella"]
    rows = []
    for i in range(n):
        rows.append({"invoice_no": f"INV-{2000 + i}", "vendor": rng.choice(vendors),
                     "invoice_date": _d(rng, date(2026, 1, 1), 300), "amount": rng.randint(50, 900) * 100,
                     "currency": rng.choice(["INR", "INR", "USD"]), "tax": rng.choice([0, 18, 12])})
    pool = _Pool(rng, n)
    for i in pool.take(6):
        rows[i]["tax"] = "-"
    for i, v in zip(pool.take(5), ["(45,000)", "(1,200)", "(9,999)", "(300)", "(75,000)"]):
        rows[i]["amount"] = v
    for i in pool.take(4):
        rows[i]["amount"] = None
    for i, v in zip(pool.take(2), [48_000_000, 51_000_000]):
        rows[i]["amount"] = v
    for i, v in zip(pool.take(4), ["acme ltd", "Globex ", "Initec", "UMBRELLA"]):
        rows[i]["vendor"] = v
    extra = []
    for i in pool.take(5):   # same vendor + invoice_no + amount, different date
        r = dict(rows[i])
        r["invoice_date"] = r["invoice_date"] + timedelta(days=3)
        extra.append(r)
    rows += extra
    rows = _finish(rng, rows, pool, 3)
    MANIFEST["finance"]["rows"] = len(rows)
    p = out / "finance.xlsx"
    _write_xlsx(p, list(rows[0]), rows, title=["Vendor invoices FY26"], trailing=[["Grand Total"]])
    return p


def _survey(rng, out):
    n = 205
    rows = []
    for i in range(n):
        rows.append({"respondent_id": f"R{i:04d}", "email": f"person{i}@example.com",
                     "submitted_at": (datetime(2026, 9, 1) + timedelta(minutes=rng.randrange(40000))).isoformat(sep=" "),
                     "duration_seconds": rng.randint(120, 900), "q1_score": rng.randint(0, 10),
                     "q2_satisfaction": rng.choice(["Satisfied", "Neutral", "Unsatisfied"]),
                     "gender": rng.choice(["Female", "Male", "Prefer not to say"]),
                     "comments": rng.choice(["Good", "Too slow", "Loved it", "Okay"])})
    pool = _Pool(rng, n)
    for i in pool.take(7):
        rows[i]["duration_seconds"] = rng.randint(5, 25)
    for i in pool.take(6):
        rows[i]["comments"] = "N/A"
    for i, v in zip(pool.take(5), ["satisfied", "Satisifed", "SATISFIED", "Neutrl", "unsatisfied"]):
        rows[i]["q2_satisfaction"] = v
    for i in pool.take(8):   # same person answers again
        r = dict(rows[i])
        r["respondent_id"] = "Z" + r["respondent_id"]
        r["q1_score"] = rng.randint(0, 10)
        rows.append(r)
    rows = _finish(rng, rows, pool, 2)
    MANIFEST["survey"]["rows"] = len(rows)
    p = out / "survey.csv"
    _write_csv(p, list(rows[0]), rows)
    return p


def _ops(rng, out):
    n = 226
    rows = []
    for i in range(n):
        o = datetime(2026, 8, 1) + timedelta(minutes=rng.randrange(60000))
        rows.append({"ticket_id": f"T{i:05d}", "opened_at": o.isoformat(sep=" "),
                     "resolved_at": (o + timedelta(hours=rng.randint(1, 72))).isoformat(sep=" "),
                     "category": rng.choice(["Billing", "Login", "Bug"]), "priority": rng.choice(["Low", "High"]),
                     "csat": rng.randint(1, 5), "agent": rng.choice(["Asha", "Ravi", "Meena"])})
    pool = _Pool(rng, n)
    for i in pool.take(25):
        rows[i]["resolved_at"] = ""
        rows[i]["csat"] = 3
    for i in pool.take(12):
        rows[i]["csat"] = 0
    for i, v in zip(pool.take(2), [90000, 120000]):   # resolved absurdly long after opening
        rows[i]["resolved_at"] = (datetime.fromisoformat(rows[i]["opened_at"]) + timedelta(hours=v)).isoformat(sep=" ")
    extra = []
    for i in pool.take(10):   # ticket reassigned: same ticket_id, different agent
        r = dict(rows[i])
        r["agent"] = "Ravi" if r["agent"] != "Ravi" else "Asha"
        extra.append(r)
    rows += extra
    rows = _finish(rng, rows, pool, 2)
    MANIFEST["ops"]["rows"] = len(rows)
    p = out / "ops.csv"
    _write_csv(p, list(rows[0]), rows)
    return p


def make_samples(out_dir: Path, seed: int = 7) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    paths = {name: fn(rng, out_dir) for name, fn in [
        ("sales", _sales), ("marketing", _marketing), ("churn", _churn), ("hr", _hr),
        ("finance", _finance), ("survey", _survey), ("ops", _ops)]}

    plain = out_dir / "_plain.xlsx"
    _write_xlsx(plain, ["a", "b"], [{"a": i, "b": i * 2} for i in range(5)])
    locked = out_dir / "locked.xlsx"
    with open(plain, "rb") as src, open(locked, "wb") as dst:
        msoffcrypto.OfficeFile(src).encrypt(PASSWORD, dst)
    plain.unlink()
    paths["locked"] = locked

    paths["empty_rows"] = out_dir / "empty_rows.csv"
    paths["empty_rows"].write_text("order_id,order_date,amount\n", encoding="utf-8")
    rows = [{"item": f"Item{i}", "category": rng.choice(["A", "B", "C"]), "quantity": rng.randint(1, 9),
             "price": round(rng.uniform(5, 500), 2)} for i in range(150)]
    paths["no_date"] = out_dir / "no_date.csv"
    _write_csv(paths["no_date"], list(rows[0]), rows)
    return paths
