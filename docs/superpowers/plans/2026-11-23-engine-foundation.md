# Engine Foundation (Plan 1 of 6) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A tested Python package that takes messy CSV/Excel files and a settings file, and produces a cleaned table plus a step-by-step change log, for all 7 use-case packs.

**Architecture:** Pure Python package `aa_engine` (no web code). Each stage is a module of small functions that take a DataFrame plus explicit options and return `(DataFrame, list[Change])`. A `RunConfig` (the settings file) holds every choice; `run_pipeline` applies stages in a fixed order, so the same files + same config always give the same output. Packs are YAML data that change defaults and suggestions, never code paths.

**Tech Stack:** Python ≥ 3.11 (dev machine: 3.14), pandas ≥ 2.2 (dev: 3.0.3), openpyxl, xlrd, msoffcrypto-tool, charset-normalizer, clevercsv (delimiter detection), price-parser (currency/number text), pyjanitor (`clean_names`), pandera (business checks), scikit-learn (KNN fill), rapidfuzz (spelling groups), pydantic v2, PyYAML, pytest. Each task adds the dependencies it uses to `pyproject.toml`.

**Library-first rule (user, 2026-11-23):** use an existing library for any requirement one handles; write our own code only for the gap the library leaves, and say so in a comment. Checked on Python 3.14: price-parser parses `₹1,25,000`, `₹12,50,000 p.a.`, `12,5` correctly but drops the sign of `(1,200)`/`-1,200` and guesses decimal style per cell; pyjanitor `clean_names` does not de-duplicate collisions.

**Spec:** `docs/superpowers/specs/2026-11-23-auto-analyst-design.md` (sections 5, 8, 8.1, 8.3, 8.5, 8.6, 8.7) plus `docs/use-case-option-matrix.md` and `docs/requirements-review.md` (edge-case table).

**Later plans (not in this one):** 2 Analysis engine (data quality score, EDA, features, descriptive, RCA incl. mix-vs-rate, funnel, cohort, SLA, forecast, guards, month-to-date) · 3 Exports · 4 Backend API + jobs · 5 Frontend · 6 Claude access (API key + MCP server).

## Global Constraints

- Inputs: `.csv`, `.xlsx`, `.xls` only. Auto-detect encoding, delimiter and header row. Multi-sheet Excel: default first non-empty sheet.
- File size limit: **100 MB per file**; refuse larger with a plain message.
- **Every change to data produces a `Change` entry.** No silent changes (anti-goal).
- **Deterministic:** same files + same `RunConfig` + same `today` → identical output (no randomness without a fixed seed; no wall-clock reads inside stages; `today` is passed in).
- **Load everything as text first.** No automatic NA conversion by pandas (`keep_default_na=False`, `dtype=str`): what counts as blank is the user's choice.
- **Never invent money, ratings or survey answers:** packs can mark columns `never_fill`; for those, only "review", "keep blank" or "drop" are offered.
- Defaults from the spec: duplicates = exact row, keep first; numbers = median; categories = most frequent; mostly-empty threshold = 60%; outliers = IQR 1.5×, flag only; trim = on; date reading = day-first when ambiguous; names = simple style (lowercase, underscores); personal details = mask.
- All user-facing text (Change.text, error messages, option labels/help) is plain English without jargon, as in the prototype.
- Code lives in `engine/`; run tests from `engine/` with `python -m pytest`.
- Out of scope here (spec items with no prototype demand yet): split/merge columns, "consistent case" option, z-score outliers, iterative imputation. Add only if a later plan needs them.
- Commit locally after each task (never push). Never commit `.venv/`, generated samples under `engine/tests/fixtures/out/`.

## Review Focus

1. **IDs that look like numbers** (pin codes `00123`, phones, invoice numbers) must keep leading zeros and never be summed → loader keeps text; profiler guesses `label`. Test in Task 3 and Task 4.
2. **Duplicate or empty column headers** (`amount, amount, ""`) → renamed `amount`, `amount_2`, `column_3` with a Change, no crash. Test in Task 3.
3. **"1,234" is ambiguous** (thousands vs decimal comma) → decided per column from the whole column, not per cell. Test in Task 2.
4. **Year-like numbers vs Excel day numbers** (`2026` must not become a date; `45781` must) → serials only in 20000–80000 and only in date-role columns. Test in Task 2.
5. **Settings file on next month's file with a renamed or missing column** → mismatch list, run continues with skipped choices reported, no exception. Test in Task 9.

---

## File Structure

```
engine/
  pyproject.toml                      package + deps + pytest config
  src/aa_engine/
    __init__.py                       public API re-exports
    types.py                          Change, Role, StageId, Choice, OptionGroup, RuleSpec, RowFilter, RunConfig
    errors.py                         LoadError (code + plain message)
    parsing.py                        numbers / dates / tokens parsing helpers
    load.py                           inspect_file, load_table, join_tables
    profile.py                        ColumnProfile, Profile, profile_table
    clean.py                          blank tokens, duplicates, fills, outliers, trim, spelling, empty columns
    rules.py                          evaluate_rule, apply_rules
    tidy.py                           types, dates, time zones, names, exclusions, calculated columns, personal data
    packs/__init__.py                 Pack model, load_pack, list_packs, detect_pack
    packs/{sales,marketing,churn,hr,finance,survey,ops}.yaml
    options.py                        build_options, default_config
    pipeline.py                       run_pipeline, stale_stages, save/load/check settings
  tests/
    fixtures/make_samples.py          deterministic messy sample files + MANIFEST of injected problems
    test_types.py  test_parsing.py  test_load.py  test_profile.py  test_clean.py
    test_rules.py  test_tidy.py  test_packs.py  test_options.py  test_pipeline.py  test_samples_e2e.py
```

---

### Task 1: Package skeleton and core types

**Files:**
- Create: `engine/pyproject.toml`, `engine/src/aa_engine/__init__.py`, `engine/src/aa_engine/types.py`, `engine/src/aa_engine/errors.py`, `engine/.gitignore`
- Test: `engine/tests/test_types.py`

**Interfaces:**
- Produces (types.py):
  - `StageId = Literal["upload","columns","goal","clean","rules","shape"]`
  - `Role = Literal["label","date","number","measure","category","text","personal","sensitive","ignore"]`
  - `ChangeKind = Literal["fix","flag","drop","keep","find"]`
  - `class Change(BaseModel): stage: StageId; kind: ChangeKind; text: str; rows_removed: int = 0; column: str | None = None`
  - `class Choice(BaseModel): value: str; label: str; help: str = ""; recommended: bool = False; disabled_reason: str | None = None`
  - `class OptionGroup(BaseModel): key: str; stage: StageId; label: str; detail: str | None = None; multi: bool = False; expert: bool = False; needs_analysis: str | None = None; choices: list[Choice]`
  - `class RuleSpec(BaseModel): key: str; label: str; column: str; op: Literal["gt","ge","lt","le","between","not_blank","not_future","after_column"]; value: float | None = None; value2: float | None = None; other_column: str | None = None; action: Literal["mark","remove","blank","ignore"] = "mark"`
  - `class RowFilter(BaseModel): key: str; label: str; column: str; op: Literal["eq","in","startswith","contains"]; value: str | list[str]`
  - `class RunConfig(BaseModel): version: int = 1; pack: str; sheet: str | None = None; header_row: int | None = None; roles: dict[str, Role] = {}; choices: dict[str, str | list[str]] = {}; rules: list[RuleSpec] = []; exclude: list[RowFilter] = []; spelling: dict[str, dict[str, str]] = {}; calculated: list[dict] = []`
  - `def recommended_value(group: OptionGroup) -> str | list[str]` (list of recommended values for multi; first recommended, else first enabled choice)
- Produces (errors.py): `class LoadError(Exception)` with attributes `code: Literal["too_large","unsupported_type","password_protected","corrupt","empty","no_rows"]` and `message: str` (plain English, includes what to do).

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd engine && python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]" && .venv/Scripts/python -m pytest tests/test_types.py -v`
Expected: FAIL (module `aa_engine` has no `types`).

- [ ] **Step 3: Write `pyproject.toml` (package `aa_engine` under `src/`, deps from Tech Stack, `[project.optional-dependencies] dev = ["pytest"]`, `[tool.pytest.ini_options] testpaths = ["tests"]`), `.gitignore` (`.venv/`, `tests/fixtures/out/`, `__pycache__/`), then `types.py` and `errors.py` with the interfaces above.**

- [ ] **Step 4: Run to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_types.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add engine/pyproject.toml engine/.gitignore engine/src engine/tests/test_types.py
git commit -m "Add engine package skeleton and core types"
```

---

### Task 2: Parsing helpers (numbers, dates, blank tokens)

**Files:**
- Create: `engine/src/aa_engine/parsing.py`
- Test: `engine/tests/test_parsing.py`

**Interfaces:**
- Produces:
  - `def detect_decimal_comma(values: pd.Series) -> bool` — True only if the column has values like `1.234,56` / `12,5` and none like `1,234.56`; Indian grouping `1,25,000` counts as thousands separators.
  - `def parse_number(text: str, decimal_comma: bool = False) -> float | None` — amount extraction via `price_parser.Price.fromstring(text, decimal_separator="," if decimal_comma else ".")`; our own code only adds the sign (`(1,200)` and `-1,200` → `-1200.0`, which price-parser drops); returns None if not a number.
  - `def parse_number_series(values: pd.Series, decimal_comma: bool | None = None) -> tuple[pd.Series, int]` — float series and count of non-blank cells that failed; `None` means detect.
  - `def parse_date_series(values: pd.Series, dayfirst: bool = True, allow_excel_serial: bool = True) -> tuple[pd.Series, int]` — datetime64 series and failure count. Accepts ISO (`2026-05-04`, with time, with `Z`), `dd/mm/yyyy`, `dd-mm-yyyy`, `4 May 2026`, and Excel serials (integers 20000–80000, base 1899-12-30) when allowed.
  - `def count_date_styles(values: pd.Series) -> int` — number of distinct textual date patterns (ISO / slash / dash / long-month / excel-serial).
  - `def is_blank_like(text: str, tokens: set[str]) -> bool` — case-insensitive, trimmed match; empty string always blank.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("text,expected", [
    ("₹1,25,000", 125000.0), ("(1,200)", -1200.0), ("-1,200", -1200.0), ("12%", 12.0),
    ("₹499/mo", 499.0), ("₹12,50,000 p.a.", 1250000.0), ("1,234.56", 1234.56), ("abc", None), ("", None)])
def test_parse_number(text, expected):
    assert parse_number(text) == expected

def test_decimal_comma_detected_per_column():
    assert detect_decimal_comma(pd.Series(["1.234,56", "12,5", "3,75"])) is True
    assert detect_decimal_comma(pd.Series(["1,234", "1,25,000", "980"])) is False   # Review Focus 3

def test_parse_number_series_counts_failures():
    s, bad = parse_number_series(pd.Series(["1,000", "x", "", "2,500"]))
    assert list(s.iloc[[0, 3]]) == [1000.0, 2500.0] and bad == 1   # empty is not a failure

def test_dates_mixed_styles_dayfirst_and_serials():
    s, bad = parse_date_series(pd.Series(["04/05/2026", "2026-05-04", "45781", "4 May 2026"]), dayfirst=True)
    assert bad == 0 and all(d == pd.Timestamp("2026-05-04") for d in s)

def test_monthfirst_reading():
    s, _ = parse_date_series(pd.Series(["04/05/2026"]), dayfirst=False)
    assert s.iloc[0] == pd.Timestamp("2026-04-05")

def test_year_numbers_are_not_excel_serials():   # Review Focus 4
    s, bad = parse_date_series(pd.Series(["2026", "1999"]))
    assert s.isna().all() and bad == 2

def test_count_date_styles():
    assert count_date_styles(pd.Series(["04/05/2026", "2026-05-04", "45781", "2026-05-05"])) == 3

def test_blank_like():
    assert is_blank_like(" n/a ", {"na", "n/a", "null"}) and is_blank_like("", set()) and not is_blank_like("0", {"na"})
```

- [ ] **Step 2: Run to verify they fail** — `.venv/Scripts/python -m pytest tests/test_parsing.py -v` → FAIL (import error).

- [ ] **Step 3: Implement the five functions in `parsing.py`.** Use regex for number cleanup; for dates try explicit `pd.to_datetime(..., format=...)` per detected style rather than free inference, so results are deterministic.

- [ ] **Step 4: Run to verify they pass** — same command → all pass.

- [ ] **Step 5: Commit** — `git add engine/src/aa_engine/parsing.py engine/tests/test_parsing.py && git commit -m "Add number, date and blank-token parsing"`

---

### Task 3: Sample-file generator and loader (inspect, load, join)

**Files:**
- Create: `engine/tests/fixtures/make_samples.py`, `engine/src/aa_engine/load.py`
- Test: `engine/tests/test_load.py`

**Interfaces:**
- Consumes: `LoadError`, `Change` (Task 1); `count_date_styles` (Task 2).
- Produces (fixtures): `def make_samples(out_dir: Path, seed: int = 7) -> dict[str, Path]` writing one small file per pack (`sales.xlsx`, `marketing.csv`, `churn.xlsx`, `hr.xlsx`, `finance.xlsx`, `survey.csv`, `ops.csv`, 150–400 rows each) plus `locked.xlsx` (password `test`), `empty_rows.csv` (header only), `no_date.csv`; and `MANIFEST: dict[str, dict[str, int]]` with the exact injected counts per pack, at least: `rows` (data rows), `exact_dups`, `junk_rows`, `title_rows`, `blank_tokens` (per token), `excel_serials`, `numbers_as_text`, `outliers`, `spelling_variants`, `pii_columns`, plus pack-specific keys (`double_fired` marketing, `blank_cancel` churn, `monthly_salaries` hr, `dup_invoices` + `dash_cells` finance, `speeders` + `repeat_emails` survey, `repeat_ticket_rows` + `open_tickets` ops). The issues mirror `docs/use-case-option-matrix.md` §3.
- Produces (load.py):
  - `@dataclass class FileInfo: path: Path; kind: Literal["csv","xlsx","xls"]; sheets: list[str]; sheet: str | None; encoding: str | None; delimiter: str | None; header_row: int; title_rows: int; junk_rows: list[int]; junk_reason: str | None`
  - `MAX_BYTES = 100 * 1024 * 1024`
  - `def inspect_file(path: Path, sheet: str | None = None) -> FileInfo` — raises `LoadError` for too_large / unsupported_type / password_protected (via msoffcrypto) / corrupt / empty / no_rows. Header row = first row whose non-empty cells are mostly non-numeric short strings and that is followed by data; rows before it are title rows. Junk rows = fully empty rows and rows whose first non-empty cell matches `total|grand total|subtotal|sub-total|notes?:|data as of` (case-insensitive).
  - `def load_table(path: Path, sheet: str | None = None, header_row: int | None = None, drop_junk: bool = True) -> tuple[pd.DataFrame, list[Change]]` — all cells as text (`dtype=str, keep_default_na=False`; Excel values converted with `str()`, formulas read as values, Excel dates written as ISO text), headers stripped; duplicate headers → `name`, `name_2`; empty headers → `column_<n>`; one `Change` per fix (stage `"upload"`).
  - `def join_tables(left: pd.DataFrame, right: pd.DataFrame, on: list[str], how: Literal["left","inner"] = "left") -> tuple[pd.DataFrame, list[Change], dict]` — keys compared after trim and leading-zero-safe text normalisation; returns stats `{"match_rate": float, "unmatched": int, "rows_multiplied": int}`; a Change with kind `"flag"` when `rows_multiplied > 0` ("Some keys appear more than once in the second file, so N rows were repeated").

- [ ] **Step 1: Write the failing tests**

```python
@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    return make_samples(tmp_path_factory.mktemp("s"))

def test_sales_title_and_junk_rows_detected(samples):
    info = inspect_file(samples["sales"])
    assert info.title_rows == MANIFEST["sales"]["title_rows"] and len(info.junk_rows) == MANIFEST["sales"]["junk_rows"]
    df, changes = load_table(samples["sales"])
    assert len(df) == MANIFEST["sales"]["rows"] and any(c.kind == "drop" for c in changes)

def test_text_is_kept_raw(samples):   # Review Focus 1
    df, _ = load_table(samples["sales"])
    assert df["pin_code"].str.startswith("0").any() and (df == "NA").any().any()   # NA not converted

def test_duplicate_and_empty_headers_renamed(tmp_path):   # Review Focus 2
    p = tmp_path / "h.csv"; p.write_text("amount,amount,\n1,2,3\n", encoding="utf-8")
    df, changes = load_table(p)
    assert list(df.columns) == ["amount", "amount_2", "column_3"] and len(changes) == 2

@pytest.mark.parametrize("name,code", [("locked", "password_protected"), ("empty_rows", "no_rows")])
def test_problem_files_raise_plain_errors(samples, name, code):
    with pytest.raises(LoadError) as e:
        inspect_file(samples[name])
    assert e.value.code == code and len(e.value.message) > 20

def test_too_large_refused(tmp_path, monkeypatch):
    p = tmp_path / "big.csv"; p.write_text("a\n1\n")
    monkeypatch.setattr("aa_engine.load.MAX_BYTES", 3)
    with pytest.raises(LoadError) as e:
        inspect_file(p)
    assert e.value.code == "too_large" and "100 MB" in e.value.message

def test_semicolon_csv_and_latin1(tmp_path):
    p = tmp_path / "s.csv"; p.write_bytes("name;city\nJosé;Pune\n".encode("latin-1"))
    df, _ = load_table(p)
    assert df.loc[0, "name"] == "José" and inspect_file(p).delimiter == ";"

def test_join_reports_match_rate_and_multiplication():
    left = pd.DataFrame({"cid": ["001", "002", "003"]}); right = pd.DataFrame({"cid": ["001", "001", "002"], "x": ["a", "b", "c"]})
    out, changes, stats = join_tables(left, right, on=["cid"])
    assert stats == {"match_rate": pytest.approx(2/3), "unmatched": 1, "rows_multiplied": 1} and len(out) == 4
    assert any(c.kind == "flag" for c in changes)
```

- [ ] **Step 2: Run to verify they fail** — `.venv/Scripts/python -m pytest tests/test_load.py -v` → FAIL.

- [ ] **Step 3: Implement `make_samples` (seeded `random.Random(seed)`, small realistic rows, inject exactly the MANIFEST counts; the Excel password file via `msoffcrypto` encryption of a normal workbook) and the four `load.py` items.** Encoding via `charset_normalizer.from_path`; delimiter via `clevercsv.Sniffer().sniff()` over the first 64 KB; Excel password detection via `msoffcrypto.OfficeFile(f).is_encrypted()`.

- [ ] **Step 4: Run to verify they pass** — same command → all pass.

- [ ] **Step 5: Commit** — `git add engine/tests/fixtures/make_samples.py engine/src/aa_engine/load.py engine/tests/test_load.py && git commit -m "Add sample generator and file loader"`

---

### Task 4: Profiler

**Files:**
- Create: `engine/src/aa_engine/profile.py`
- Test: `engine/tests/test_profile.py`

**Interfaces:**
- Consumes: `load_table`, `make_samples`, `MANIFEST` (Task 3); parsing helpers (Task 2); `Role` (Task 1).
- Produces:
  - `@dataclass class ColumnProfile: name: str; role_guess: Role; blank_pct: float; blank_like: dict[str, int]; n_unique: int; examples: list[str]; date_styles: int; excel_serials: int; numbers_as_text: int; outliers: int`
  - `@dataclass class Profile: n_rows: int; n_cols: int; columns: dict[str, ColumnProfile]; exact_duplicates: int; personal: list[str]; sensitive: list[str]`
  - `BLANK_LIKE_TOKENS = ["na", "n/a", "null", "none", "-", "?", "(not set)", "prefer not to say", "999", "0"]`
  - `def profile_table(df: pd.DataFrame) -> Profile`
- Role rules (in this order): personal if values match email / Indian phone (`[6-9]\d{9}` after stripping `+91`, spaces) / PAN (`[A-Z]{5}\d{4}[A-Z]`) in ≥ 60% of non-blank cells, or header contains `email|phone|mobile|pan|aadhaar|name`(whole word); sensitive if header matches `gender|sex|religion|caste|marital|date_of_birth|dob|age_band|disability`; label if unique ratio ≥ 0.9, or header ends `_id|id|_no|number|code`, or values have leading zeros; date if ≥ 80% parse as dates; number if ≥ 80% parse as numbers; text if median length > 40; else category. `measure` is never guessed (it comes from the goal); `examples` = first 3 distinct non-blank values; `outliers` = count outside 1.5×IQR for number columns.

- [ ] **Step 1: Write the failing tests**

```python
def test_sales_profile_matches_manifest(samples):
    df, _ = load_table(samples["sales"]); p = profile_table(df); m = MANIFEST["sales"]
    assert p.exact_duplicates == m["exact_dups"]
    assert p.columns["order_date"].role_guess == "date" and p.columns["order_date"].excel_serials == m["excel_serials"]
    assert p.columns["order_value"].numbers_as_text == m["numbers_as_text"]
    assert set(p.personal) == {"customer_email", "customer_phone"}
    assert p.columns["pin_code"].role_guess == "label"   # Review Focus 1
    assert p.columns["city"].blank_like.get("na", 0) == m["blank_tokens"]["na"]

def test_hr_sensitive_columns(samples):
    df, _ = load_table(samples["hr"]); p = profile_table(df)
    assert set(p.sensitive) == {"gender", "date_of_birth"}

def test_profile_never_guesses_measure(samples):
    df, _ = load_table(samples["finance"]); p = profile_table(df)
    assert all(c.role_guess != "measure" for c in p.columns.values())
```

- [ ] **Step 2: Run to verify they fail** — `.venv/Scripts/python -m pytest tests/test_profile.py -v` → FAIL.
- [ ] **Step 3: Implement `profile_table` with the role rules above.**
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `git commit -m "Add data profiler with role guessing"` (add both files).

---

### Task 5: Cleaning stage

**Files:**
- Create: `engine/src/aa_engine/clean.py`
- Test: `engine/tests/test_clean.py`

**Interfaces:**
- Consumes: `Change` (Task 1), `is_blank_like`, `parse_number_series` (Task 2).
- Produces (every function returns `(pd.DataFrame, list[Change])`, stage `"clean"`, never mutates its input):
  - `apply_blank_tokens(df, tokens: list[str], columns: list[str] | None = None)` — matching cells become `""`; one Change per token with its count ("Treated 302 cells written "NA" as blank").
  - `remove_duplicates(df, mode: Literal["exact","key","keep"], key: list[str] | None = None, keep: Literal["first","last"] = "first")` — `rows_removed` set.
  - `fill_numbers(df, column, method: Literal["median","mean","similar","drop","keep","zero","review","lookup"], group_by: str | None = None, mark: bool = True, lookup: tuple[str, dict[str, float]] | None = None)` — `similar` = `KNNImputer(n_neighbors=5)` over the other number columns; `review` leaves blanks, adds `_review` = True on those rows (kind `"flag"`); `lookup` = (key column, mapping) e.g. plan → price; `mark` adds `{column}_was_blank`.
  - `fill_categories(df, column, method: Literal["frequent","unknown","drop"], unknown_label: str = "Unknown")`
  - `fill_dates(df, column, method: Literal["leave","ffill","drop"] = "leave")` — spec default "leave blank"; `ffill` only after sorting is the caller's job, so it fills in current row order.
  - `drop_mostly_empty(df, threshold: float = 0.6, keep: list[str] = [])` — keep list wins.
  - `handle_outliers(df, column, action: Literal["flag","cap","drop"], k: float = 1.5, group_by: str | None = None)` — flag adds `{column}_unusual`.
  - `trim_text(df)` — strips and collapses inner double spaces; counts cells changed.
  - `@dataclass class SpellingGroup: canonical: str; variants: list[str]; cells: int`
  - `suggest_spelling_groups(values: pd.Series, threshold: int = 85) -> list[SpellingGroup]` — groups by case/space/punctuation-insensitive key first, then `rapidfuzz.fuzz.ratio ≥ threshold`; canonical = most frequent variant; deterministic order (by cells desc, then canonical).
  - `apply_spelling(df, column, mapping: dict[str, str])` — only user-confirmed mappings (from `RunConfig.spelling`).
- Number columns are parsed with `parse_number_series` inside fill/outlier functions; text columns stay text.

- [ ] **Step 1: Write the failing tests**

```python
def test_blank_tokens_counted_per_token():
    df = pd.DataFrame({"city": ["NA", "Pune", "n/a", "-"]})
    out, ch = apply_blank_tokens(df, ["na", "n/a", "-"])
    assert list(out["city"]) == ["", "Pune", "", ""] and sorted(c.text for c in ch)[0].startswith("Treated")

def test_duplicates_by_key_keep_last():
    df = pd.DataFrame({"t": ["T1", "T1", "T2"], "status": ["Open", "Closed", "Open"]})
    out, ch = remove_duplicates(df, "key", key=["t"], keep="last")
    assert list(out["status"]) == ["Closed", "Open"] and ch[0].rows_removed == 1

def test_fill_numbers_median_marks_filled():
    df = pd.DataFrame({"age": ["30", "", "40", "50"]})
    out, _ = fill_numbers(df, "age", "median")
    assert out.loc[1, "age"] == 40 and out["age_was_blank"].tolist() == [False, True, False, False]

def test_fill_numbers_review_never_invents_money():
    df = pd.DataFrame({"amount": ["100", "", "300"]})
    out, ch = fill_numbers(df, "amount", "review")
    assert out.loc[1, "amount"] == "" and bool(out.loc[1, "_review"]) and ch[0].kind == "flag"

def test_fill_numbers_lookup_from_plan_price():
    df = pd.DataFrame({"plan": ["Basic", "Premium"], "fee": ["", "999"]})
    out, _ = fill_numbers(df, "fee", "lookup", lookup=("plan", {"Basic": 199.0}))
    assert out.loc[0, "fee"] == 199.0

def test_outliers_flag_keeps_values():
    df = pd.DataFrame({"v": [str(x) for x in [10, 11, 12, 13, 500]]})
    out, _ = handle_outliers(df, "v", "flag")
    assert out["v_unusual"].tolist() == [False] * 4 + [True] and len(out) == 5

def test_mostly_empty_respects_keep():
    df = pd.DataFrame({"po": ["", "", "x"], "a": ["1", "2", "3"]})
    assert "po" in drop_mostly_empty(df, 0.6, keep=["po"])[0].columns and "po" not in drop_mostly_empty(df, 0.6)[0].columns

def test_spelling_groups_deterministic():
    s = pd.Series(["Mumbai", "mumbai", "Mumbai ", "Mumbai", "Pune"])
    g = suggest_spelling_groups(s)
    assert g[0].canonical == "Mumbai" and set(g[0].variants) == {"mumbai", "Mumbai "} and g[0].cells == 4

def test_fill_dates_leave_is_default_and_logged():
    df = pd.DataFrame({"d": ["2026-05-01", ""]})
    out, ch = fill_dates(df, "d")
    assert out.loc[1, "d"] == "" and ch[0].kind == "keep"

def test_inputs_not_mutated():
    df = pd.DataFrame({"city": [" Pune "]}); trim_text(df)
    assert df.loc[0, "city"] == " Pune "
```

- [ ] **Step 2: Run to verify they fail** — `.venv/Scripts/python -m pytest tests/test_clean.py -v` → FAIL.
- [ ] **Step 3: Implement the functions in `clean.py`.**
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `git commit -m "Add cleaning stage functions"`.

---

### Task 6: Business checks (rules)

**Files:**
- Create: `engine/src/aa_engine/rules.py`
- Test: `engine/tests/test_rules.py`

**Interfaces:**
- Consumes: `RuleSpec`, `Change` (Task 1); `parse_number_series`, `parse_date_series` (Task 2).
- Produces:
  - `def evaluate_rule(df: pd.DataFrame, rule: RuleSpec, today: date) -> pd.Series` — boolean, True = row breaks the rule; blank cells never break a rule except `not_blank`; `not_future` compares to `today`; `after_column` = value must be on/after `other_column`.
  - `def apply_rules(df: pd.DataFrame, rules: list[RuleSpec], today: date) -> tuple[pd.DataFrame, list[Change]]` — `mark` adds `_breaks_<key>`; `remove` drops rows (`rows_removed`); `blank` sets the cell to `""`; `ignore` adds a `keep` Change with the count. Every rule produces exactly one Change, even with 0 breaks ("0 rows break …").

- [ ] **Step 1: Write the failing tests**

```python
TODAY = date(2026, 10, 20)

def test_gt_rule_marks_and_counts():
    df = pd.DataFrame({"v": ["10", "0", "-5", ""]})
    out, ch = apply_rules(df, [RuleSpec(key="r1", label="Value above 0", column="v", op="gt", value=0)], TODAY)
    assert out["_breaks_r1"].tolist() == [False, True, True, False] and "2 rows" in ch[0].text

def test_after_column_and_remove():
    df = pd.DataFrame({"o": ["2026-05-04", "2026-05-04"], "d": ["2026-05-06", "2026-05-01"]})
    out, ch = apply_rules(df, [RuleSpec(key="r2", label="Delivery after order", column="d", op="after_column", other_column="o", action="remove")], TODAY)
    assert len(out) == 1 and ch[0].rows_removed == 1

def test_not_future_uses_given_today():
    df = pd.DataFrame({"d": ["2026-10-21", "2026-10-20"]})
    assert evaluate_rule(df, RuleSpec(key="r", label="x", column="d", op="not_future"), TODAY).tolist() == [True, False]

def test_rule_with_zero_breaks_still_logged():
    out, ch = apply_rules(pd.DataFrame({"v": ["5"]}), [RuleSpec(key="r", label="x", column="v", op="gt", value=0)], TODAY)
    assert len(ch) == 1 and ch[0].text.startswith("0 rows")
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `evaluate_rule` and `apply_rules` using pandera checks** (`pandera.Check.greater_than / greater_than_or_equal_to / less_than / less_than_or_equal_to / in_range`, and `pandera.Check(lambda s: ...)` element-wise for `not_blank`, `not_future`, `after_column`), evaluated on the series to get a pass/fail mask; our code maps failures to the boolean "breaks" series and Changes.
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `git commit -m "Add business checks"`.

---

### Task 7: Tidy stage (types, dates, names, exclusions, calculated columns, personal data)

**Files:**
- Create: `engine/src/aa_engine/tidy.py`
- Test: `engine/tests/test_tidy.py`

**Interfaces:**
- Consumes: `Change`, `RowFilter`, `Role` (Task 1); parsing helpers (Task 2).
- Produces (all return `(pd.DataFrame, list[Change])`, stage `"shape"` except `mask_personal` which is `"columns"`):
  - `apply_types(df, roles: dict[str, Role], dayfirst: bool = True)` — number/measure → float via `parse_number_series`; date → datetime via `parse_date_series`; label/category/text/personal/sensitive stay text; ignore → column dropped. One Change per converted column with failure count when > 0 ("12 values in amount could not be read as numbers and were left blank").
  - `convert_timezone(df, columns: list[str], from_tz: str, to_tz: str)` — e.g. `"UTC"` → `"Asia/Kolkata"`, result naive in target zone.
  - `simple_names(df) -> tuple[pd.DataFrame, list[Change], dict[str, str]]` — uses `janitor.clean_names(strip_underscores=True)` (pyjanitor); our code only de-duplicates collisions with `_2`, `_3`; returns old→new mapping.
  - `exclude_rows(df, filters: list[RowFilter])` — one `drop` Change per filter with `rows_removed`.
  - `add_calculated(df, name: str, left: str, op: Literal["add","sub","mul","div","days_between"], right: str)` — division by zero → blank, counted in the Change text.
  - `mask_personal(df, columns: list[str], mode: Literal["mask","remove","keep"])` — mask keeps a stable token: email `r****@gmail.com` (first char + domain), phone last 2 digits `98xxxxxx21` style, other text → first char + `****`; equal inputs give equal masks so counting people still works.
  - `format_dates_for_export(df, style: Literal["iso","dmy","mdy","long"]) -> pd.DataFrame` — copies date columns to text in the chosen style (used by exports later; no Change).

- [ ] **Step 1: Write the failing tests**

```python
def test_apply_types_converts_and_reports_failures():
    df = pd.DataFrame({"amt": ["₹1,250", "oops"], "d": ["04/05/2026", "45781"], "id": ["007", "008"]})
    out, ch = apply_types(df, {"amt": "number", "d": "date", "id": "label"})
    assert out.loc[0, "amt"] == 1250.0 and out["d"].tolist() == [pd.Timestamp("2026-05-04")] * 2
    assert out.loc[0, "id"] == "007" and any("could not be read" in c.text for c in ch)

def test_utc_to_ist_moves_the_day():
    df = pd.DataFrame({"t": pd.to_datetime(["2026-10-14T18:45:00"])})
    out, _ = convert_timezone(df, ["t"], "UTC", "Asia/Kolkata")
    assert out.loc[0, "t"] == pd.Timestamp("2026-10-15 00:15:00")

def test_simple_names_handles_collisions():
    out, _, mapping = simple_names(pd.DataFrame(columns=["Order Value", "order-value", "Q1: How likely?"]))
    assert list(out.columns) == ["order_value", "order_value_2", "q1_how_likely"]

def test_exclude_rows_startswith():
    df = pd.DataFrame({"cid": ["TEST1", "C2", "TEST3"]})
    out, ch = exclude_rows(df, [RowFilter(key="test", label="Test orders", column="cid", op="startswith", value="TEST")])
    assert list(out["cid"]) == ["C2"] and ch[0].rows_removed == 2

def test_divide_by_zero_blank():
    df = pd.DataFrame({"v": [10.0, 5.0], "q": [2.0, 0.0]})
    out, ch = add_calculated(df, "unit", "v", "div", "q")
    assert out.loc[0, "unit"] == 5.0 and pd.isna(out.loc[1, "unit"]) and "1" in ch[0].text

def test_mask_is_stable_for_counting():
    df = pd.DataFrame({"email": ["riya.k@gmail.com", "riya.k@gmail.com", "amit@yahoo.in"]})
    out, _ = mask_personal(df, ["email"], "mask")
    assert out.loc[0, "email"] == out.loc[1, "email"] and out.loc[0, "email"].startswith("r****@gmail.com#")
    assert out["email"].nunique() == 2
```

Masks end with `#` + the first 4 hex chars of `sha256(original value)`, so two different people with the same first letter and domain still get different masks.

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement the functions in `tidy.py`.**
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `git commit -m "Add tidy stage functions"`.

---

### Task 8: Use-case packs and the options builder

**Files:**
- Create: `engine/src/aa_engine/packs/__init__.py`, `engine/src/aa_engine/packs/{sales,marketing,churn,hr,finance,survey,ops}.yaml`, `engine/src/aa_engine/options.py`
- Test: `engine/tests/test_packs.py`, `engine/tests/test_options.py`

**Interfaces:**
- Consumes: `Profile` (Task 4); `OptionGroup`, `Choice`, `RuleSpec`, `RowFilter`, `RunConfig`, `recommended_value` (Task 1).
- Produces (packs):
  - `class Pack(BaseModel): id: str; name: str; short: str; detect_columns: list[str]` (regex on column names) `; blank_tokens: dict[str, bool]` (token → recommended) `; zero_is_blank: bool = False; duplicate_key: list[str] | None = None` (regex per key part) `; duplicate_default: Literal["exact","key"] = "exact"; keep_default: Literal["first","last"] = "first"; blank_means_active: dict[str, str] = {}` (column regex → meaning, e.g. `exit_date: "Still employed"`) `; never_fill: list[str] = []; keep_mostly_empty: list[str] = []; fill_lookup: dict[str, str] = {}` (column regex → key column) `; exclude_suggestions: list[RowFilter] = []; rule_suggestions: list[RuleSpec] = []; dash_means_zero: bool = False; timezone_from: str | None = None`
  - `def list_packs() -> list[Pack]`, `def load_pack(pack_id: str) -> Pack`
  - `def detect_pack(profile: Profile) -> tuple[str, float]` — share of each pack's `detect_columns` patterns found; best ≥ 0.5 wins, else `("generic", score)`; ties broken by pack order above.
  - Pack YAML values come from `docs/use-case-option-matrix.md` §3 (e.g. survey: `blank_tokens {"n/a": true, "prefer not to say": false, "0": false}`, `duplicate_key ["email"]`, `duplicate_default key`, `keep_default last`, `never_fill ["^q\\d"]`; finance: `dash_means_zero true`, `duplicate_key ["vendor","invoice_no","amount"]`, `never_fill ["amount"]`, `keep_mostly_empty ["po_number"]`; ops: `zero_is_blank true` for `csat`, `blank_means_active {"resolved_at": "Still open"}`, `duplicate_key ["ticket_id"]`, `keep_default last`; churn: `blank_means_active {"cancel_date": "Still subscribed"}`, `fill_lookup {"monthly_fee": "plan"}`; hr: `blank_means_active {"exit_date": "Still employed"}`, `never_fill ["rating"]`; marketing: `blank_tokens {"(not set)": true, "(direct)": false}`, `duplicate_key ["user_id","event_name"]`, `timezone_from "UTC"`).
- Produces (options.py):
  - `def build_options(profile: Profile, pack: Pack) -> list[OptionGroup]` — only groups whose trigger exists in the data, stages `upload|columns|clean|rules|shape`, with keys exactly as the prototype uses: `header, junk, pii, sensitive, fy, numfmt, blanks, dup, dupKeep, num:<col>, numGroup, mark, cat:<col>, spell:<col>, empty, out:<col>, outHow, trim, blankmeans:<col>, dashzero, dateRead, numtext, names, tz, exclude, calc, rule:<key>`. Number/category/outlier groups are per affected column (`num:age`). For `never_fill` columns the `num:` choices are only `review` (recommended), `keep`, `drop`. Choice values: `blankmeans:<col>` → `active` (recommended) / `missing`; `dashzero` → `zero` / `blank`; `dup` → `exact` / `key` / `keep`; `blanks` values are the lowercase tokens themselves (`empty`, `na`, `n/a`, `-`, `0`, …).
  - `def default_config(profile: Profile, pack: Pack) -> RunConfig` — every group at `recommended_value`, roles from `profile`, rules and exclusions from pack suggestions whose columns exist.

- [ ] **Step 1: Write the failing tests**

```python
def test_each_sample_detects_its_pack(samples):
    for pid in ["sales", "marketing", "churn", "hr", "finance", "survey", "ops"]:
        df, _ = load_table(samples[pid])
        assert detect_pack(profile_table(df))[0] == pid

def test_unknown_data_is_generic():
    assert detect_pack(profile_table(pd.DataFrame({"x": ["1"], "y": ["a"]})))[0] == "generic"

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
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Write the 7 YAML packs, `packs/__init__.py` (YAML loaded with `yaml.safe_load` via `importlib.resources`), and `options.py`.** Labels and help text copy the prototype's wording (`prototype/ui-prototype.html`, `buildOptions` and each pack's `extra`).
- [ ] **Step 4: Run to verify they pass.**
- [ ] **Step 5: Commit** — `git commit -m "Add use-case packs and options builder"`.

---

### Task 9: Pipeline, settings file and stale stages

**Files:**
- Create: `engine/src/aa_engine/pipeline.py`; Modify: `engine/src/aa_engine/__init__.py` (re-export public API)
- Test: `engine/tests/test_pipeline.py`, `engine/tests/test_samples_e2e.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `STAGE_ORDER: list[StageId] = ["upload", "columns", "clean", "rules", "shape"]`
  - `@dataclass class RunResult: df: pd.DataFrame; changes: dict[StageId, list[Change]]; rows_in: int; rows_out: int; skipped: list[str]` where `rows_in − rows_out == sum(c.rows_removed)` always.
  - `def run_pipeline(files: list[Path], config: RunConfig, today: date) -> RunResult` — order: load (+ join on `config.choices["join"]` when 2 files) → columns (roles, `mask_personal`) → clean (blank tokens, blank-means-active columns become a `{col}_status` text like "Still employed" and are never filled, duplicates, fills, spelling, empty columns, outliers, trim) → rules → shape (types, time zone, exclusions, calculated columns, simple names last). Choices that refer to a column not in the data are skipped and listed in `skipped` ("Skipped 'Blank numbers' for age: column not found").
  - `def stale_stages(old: RunConfig, new: RunConfig, groups: list[OptionGroup]) -> set[StageId]` — the first stage whose choices differ, plus every later stage in `STAGE_ORDER`. Each choice key maps to its stage via the `OptionGroup.stage` of the same key; role changes count as `"columns"`, rule/exclude/spelling changes as their own stage.
  - `def save_settings(config: RunConfig, path: Path) -> None` / `def load_settings(path: Path) -> RunConfig` (JSON, `version` checked; unknown version → `ValueError` with plain message).
  - `@dataclass class Mismatch: kind: Literal["missing","new","type_changed"]; column: str; detail: str`
  - `def check_settings(config: RunConfig, profile: Profile) -> list[Mismatch]`

- [ ] **Step 1: Write the failing tests**

```python
TODAY = date(2026, 10, 20)

def test_pipeline_is_deterministic(samples):
    cfg = default_config(profile_table(load_table(samples["sales"])[0]), load_pack("sales"))
    a = run_pipeline([samples["sales"]], cfg, TODAY); b = run_pipeline([samples["sales"]], cfg, TODAY)
    pd.testing.assert_frame_equal(a.df, b.df)
    assert a.changes == b.changes

def test_row_accounting_adds_up(samples):
    cfg = default_config(profile_table(load_table(samples["survey"])[0]), load_pack("survey"))
    r = run_pipeline([samples["survey"]], cfg, TODAY)
    assert r.rows_in - r.rows_out == sum(c.rows_removed for cs in r.changes.values() for c in cs)

def test_settings_round_trip(tmp_path, samples):
    cfg = default_config(profile_table(load_table(samples["ops"])[0]), load_pack("ops"))
    save_settings(cfg, tmp_path / "s.json")
    assert load_settings(tmp_path / "s.json") == cfg

def test_settings_on_changed_file_reports_mismatch_and_still_runs(tmp_path, samples):   # Review Focus 5
    df, _ = load_table(samples["sales"]); cfg = default_config(profile_table(df), load_pack("sales"))
    changed = df.rename(columns={"age": "customer_age"}).drop(columns=["city"])
    p = tmp_path / "next_month.csv"; changed.to_csv(p, index=False)
    mism = check_settings(cfg, profile_table(load_table(p)[0]))
    assert {(m.kind, m.column) for m in mism} >= {("missing", "age"), ("missing", "city"), ("new", "customer_age")}
    r = run_pipeline([p], cfg, TODAY)
    assert any("age" in s for s in r.skipped)

def test_stale_stages(samples):
    prof = profile_table(load_table(samples["sales"])[0]); pack = load_pack("sales"); groups = build_options(prof, pack)
    old = default_config(prof, pack); new = old.model_copy(deep=True); new.choices["trim"] = "leave"
    assert stale_stages(old, new, groups) == {"clean", "rules", "shape"}
```

`test_samples_e2e.py` (one parametrised test over all 7 packs): with `default_config`, `run_pipeline` succeeds; every MANIFEST problem is resolved (no exact duplicates left; no blank-like tokens left in recommended-token columns; date columns are datetime; `rows_in − rows_out` equals the MANIFEST-derived expectation for that pack: junk + exact dups (or key dups for key packs) + recommended exclusions + rules with `remove`); `never_fill` columns contain no newly invented values.

- [ ] **Step 2: Run to verify they fail** — `.venv/Scripts/python -m pytest tests/test_pipeline.py tests/test_samples_e2e.py -v` → FAIL.
- [ ] **Step 3: Implement `pipeline.py` and re-export the public API in `__init__.py`** (`inspect_file, load_table, join_tables, profile_table, detect_pack, load_pack, list_packs, build_options, default_config, run_pipeline, stale_stages, save_settings, load_settings, check_settings, LoadError, RunConfig, Change`).
- [ ] **Step 4: Run the whole suite** — `.venv/Scripts/python -m pytest -v` → all pass.
- [ ] **Step 5: Commit** — `git commit -m "Add pipeline, settings file and stale-stage tracking"`.

---

### Task 10: Documentation of the engine step

**Files:**
- Create: `engine/README.md`, `docs/discussions/<date>_engine-foundation-built.md`; Modify: `README.md` (status), `docs/decisions.md`

- [ ] **Step 1:** `engine/README.md`: install (`python -m venv .venv`, `pip install -e ".[dev]"`), run tests, a 10-line usage example (`inspect_file` → `profile_table` → `detect_pack` → `default_config` → `run_pipeline` → print changes).
- [ ] **Step 2:** Discussion file with beginner explanation + technical explanation (per CLAUDE.md), and one line in `docs/decisions.md`; README status "Engine foundation built".
- [ ] **Step 3: Verify** — follow the README example in a fresh shell; it prints a change log for the sales sample.
- [ ] **Step 4: Commit** — `git commit -m "Document engine foundation"`.
