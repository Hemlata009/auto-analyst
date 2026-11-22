# Auto Analyst: Design Document

Date: 2026-11-23
Status: Complete draft, awaiting user approval (all open questions answered 2026-11-23)
Working name: Auto Analyst (folder `auto-analyst`)

## 1. Intent and why

A web app that does the full job of a data analyst on an uploaded file:
raw messy file in → cleaned data, analysis, causes, recommendations and a
dashboard of key insights out.

Why: every analysis follows the same chain of steps, but the *rules* differ
per use-case (what a duplicate means, how to fill blanks, date format, which
analyses matter). Existing tools either run a fixed pipeline or are a free-form
AI chat. Nothing found (see `docs/discussions/2026-11-23_idea-research-and-design.md`)
covers the whole chain **and** lets the user set the rules at every step.

It is a **real product**, for **anyone**: students, working professionals,
analysts and non-technical people.

## 2. Goals

1. Accept CSV and Excel files and run the full chain end-to-end.
2. Every step has a list of choices, and **every choice has a sensible default**,
   so a non-technical user can click "Next" all the way through.
3. The user can set choices **up front** or **between steps** (review after each step).
4. Every choice has a one-sentence plain-English explanation.
5. Every step reports what it changed ("filled 42 blank ages, removed 7 copies").
6. The user states their goal either **in a sentence** (AI turns it into settings,
   user confirms) **or** by picking from lists. Lists always work, even without AI.
7. Output: an **on-screen dashboard** with key insights, plus **downloads**:
   cleaned data (CSV/Excel), a PDF report, slides (PPTX), a "what was done" log,
   and the settings file (so the same run can be repeated).

## 3. Non-goals (version 1)

- User accounts, saved projects, rerunning on next month's file from the UI (later).
- Data sources other than CSV/XLSX/XLS (databases, Google Sheets, APIs: later).
- Training and serving predictive models for the user to use (forecasting, scoring apps).
- Real-time collaboration and sharing links.
- The simpler Streamlit UI ("Option A"): later, on top of the same engine.

## 4. Anti-goals (failure even if it "works")

- **Silent changes:** any change to the data that is not shown in the change log.
- **Overclaiming:** presenting root-cause results as proven causes. RCA output is
  worded as "likely drivers", with the evidence shown.
- **AI touching data:** the AI only proposes settings and writes summary text.
  It never edits data or computes numbers.
- **Jargon walls:** a non-technical user facing options they cannot understand
  with no default and no explanation.
- **Non-reproducible results:** the same file + same settings must give the same output.

## 5. Constraints

- Inputs: `.csv`, `.xlsx`, `.xls`. Auto-detect encoding, delimiter and header row.
  Multi-sheet Excel: user picks a sheet (default: first non-empty sheet).
- File size limit v1: **100 MB / about 1 million rows** *(my call, adjustable)*.
- Privacy *(my call)*: the AI gets only column names, types, summary stats and
  up to 5 sample values per column. It never gets the full data. The AI step can
  be turned off.
- Uploaded files and results are deleted automatically after **24 hours** *(my call)*,
  since there are no accounts in v1.

## 6. Approaches considered

| Option | What | Trade-off |
|---|---|---|
| A | One-piece Python app (Streamlit) | Fastest to build; plainer UI, weak for many users and complex step-by-step screens |
| **B (chosen)** | React/Next.js frontend + Python FastAPI backend + standalone Python analysis engine | Real-product feel, scales, engine reusable; more work up front |
| C | Everything in the browser (DuckDB-WASM / Pyodide) | Private, no server cost; big files and heavy analysis struggle |

**User's decision:** B first, **engine built first**, then screens. Add A later as
a second, lighter UI on the same engine. C was dropped because heavy analysis and
large files matter more than full privacy.

## 7. Architecture (decided: Option B)

1. **Engine** (`engine/`): a pure Python package, no web code.
   - One module per stage. Each stage has an **options schema** (Pydantic) with
     defaults and help text, a `run(data, options) -> (data, report)` function,
     and an audit log entry.
   - Whole run is described by one **run config** (JSON/YAML) = all stage options.
     Same config + same file → same result.
   - Libraries: pandas (or Polars) + DuckDB, scikit-learn imputers, Feature-engine,
     SciPy/statsmodels, SHAP, Plotly (chart specs).
2. **Backend** (`backend/`): FastAPI. Upload, start/continue run, get stage report,
   change options and re-run from a stage, get dashboard, download exports.
   Long stages run as background jobs with progress updates.
3. **Frontend** (`frontend/`): Next.js. Upload → goal → step-by-step stepper with an
   options panel per step → dashboard → downloads. Two modes:
   - **Quick mode:** run everything with defaults, go straight to the dashboard.
   - **Guided mode:** pause after each step to review and change choices.
4. **AI layer** (Claude, using the user's own API key or the user's own Claude via MCP, see 8.2): turns the goal sentence
   into a run config (validated against the dataset's columns before it is shown),
   and writes plain-English insight text from computed results.
5. **Exports:** cleaned CSV/XLSX, PDF report (WeasyPrint), PPTX (python-pptx),
   change log, run config.

## 8. Pipeline stages, choices and defaults

Each stage: choices (default in **bold**). Every stage writes to the change log.

0. **Load:** encoding (**auto**), delimiter (**auto**), header row (**auto**),
   sheet (**first non-empty**).
1. **Profile** (no changes, just facts): column types, % missing, duplicates count,
   outliers count, unique counts, likely ID / date / category / number columns.
2. **Goal:** sentence → AI-proposed settings → user confirms; or lists: target
   column, question type (**describe** / why did it change / funnel / compare groups).
   If no goal is given: **describe** only.
3. **Cleaning**
   - Duplicates: what counts as a copy (**exact same row** / same values in chosen
     columns); keep (**first** / last / none); action (**remove** / flag only).
   - Missing values, per column, with overall defaults:
     numbers (**median** / mean / mode / constant / KNN / iterative / drop rows),
     categories (**most frequent** / "Unknown" / drop rows),
     dates (**leave blank** / forward fill / drop rows);
     drop a column if missing above (**60%**).
   - Outliers: detection (**IQR** / z-score / none); action (**flag only** / cap / remove).
   - Text: trim spaces (**on**), consistent case (**off**), merge near-duplicate
     category spellings (**suggest, user confirms**).
   - Type fixes: numbers stored as text, currency/percent symbols (**auto-fix**).
4. **Wrangling**
   - Date-time: parsing (**auto-detect**, with day-first/month-first choice when
     ambiguous; default from the data, else **day-first**), output format
     (**YYYY-MM-DD** / DD-MM-YYYY / MM/DD/YYYY / custom), time zone (**none**).
   - Rename columns (**clean names**: lowercase, underscores), split/merge columns,
     standardise units/categories (user-defined mappings).
5. **EDA:** summary stats, distributions, correlations, breakdowns by key category
   and over time. Choices: which columns (**all usable**), chart count (**top 12**).
6. **Feature engineering and selection**
   - Engineering: date parts (**on** for date columns), ratios/differences
     (**off**, user picks pairs), binning (**off**), encoding (**auto by type**),
     scaling (**off**).
   - Selection: (**auto**: drop constant, near-duplicate and ID-like columns, rank the
     rest by relevance to the target) / user picks manually.
7. **Descriptive analysis:** KPIs, trends over time, top/bottom segments.
8. **Root-cause analysis (RCA)** (needs a target metric): change between two periods
   or groups split by segment contribution, plus driver ranking (tree model + SHAP).
   Periods (**latest vs previous period**). Worded as likely drivers.
9. **Funnel analysis** (needs stage data): either stage columns (one per step) or
   event log (user + event + time). The user maps columns; the app suggests a mapping.
   If the data has no stage structure: **skipped, with a one-line reason**.
10. **Prescriptive analysis:** rule-based recommendations from RCA/funnel/descriptive
    findings ("biggest drop is at step X for segment Y → focus there"), phrased in
    plain English by AI (or templates if AI is off). Each recommendation links to
    its evidence.
11. **Dashboard and insights:** KPI tiles, key charts, 3–7 key insights in plain
    English, change-log summary, downloads.

## 8.1 Added after the senior analyst review (2026-11-23)

Full list, reasons and the edge-case test list: `docs/requirements-review.md`. Prototype v2 shows all of these.

**New steps** (order is now): Upload files → Use case → Check columns → Your goal → Clean → Business checks →
Tidy & format → Explore → Prepare columns → Analyse → (Running) → Dashboard.

1. **Upload:** several files + join (match rate, keep all / only matched); title rows, total rows, empty rows,
   Excel formulas and Excel day numbers handled; problems listed before any change.
2. **Use case:** templates (Sales, Marketing funnel, Customers leaving, HR, Finance, Survey, Operations) set
   defaults and example questions. **Simple / Expert** level: expert-only choices are hidden in Simple mode and
   use the recommended setting.
3. **Check columns:** user confirms each column's role (Label, Date, Number, Number to measure, Category,
   Personal, Ignore); financial year start (default April); week start; personal data (default hide, never sent to AI).
4. **Goal:** metric definition (total / average / count / rate), time period incl. financial year.
5. **Clean:** user decides what counts as blank (NA, -, 999, 0); fill by group; mark filled values; merge
   spelling variants; outlier strictness incl. within category; before/after sample rows.
6. **Business checks:** suggested rules with counts and actions, plus user-made rules.
7. **Tidy:** Excel day numbers, Indian number grouping, negatives in brackets, time zone, rows to leave out,
   calculated columns.
8. **Explore:** data quality score before/after; "Top 10 + Other" for many categories.
9. **Analyse:** unusual days, cohorts (do customers come back), 80/20, what-if, minimum group size, period
   choices, and a "not possible with this data" list with what would unlock it.
10. **Running:** progress and cancel.
11. **Dashboard:** filters, confidence + "how we know" on every finding, hide findings, what-if slider,
    "Before you share this" warnings, ask a follow-up question, data quality KPI, extra downloads
    (data quality report, Python notebook).
12. **Everywhere:** Undo, Save progress (resume link, 24 hours), reset a step to recommended.

## 8.2 How users connect their own Claude (decided 2026-11-23)

The app never pays for AI. Each user brings their own Claude and is billed by Anthropic directly.

1. **Their own API key (in the web app).** The user pastes an Anthropic API key in Settings. The backend calls the
   Claude Messages API with that key, so usage is billed to the user's own Anthropic Console account.
   - Key kept only for the session (encrypted in memory, deleted with the run after 24 hours); never logged,
     never shown again; "Test key" button; "Remove key" button.
   - Model default `claude-opus-5-5`; user can pick a cheaper model in Settings (their bill, their choice).
   - Only summaries (column names, types, stats, up to 5 sample values) are sent; personal-data columns never.
2. **MCP server (for Claude Code CLI, Claude Desktop, claude.ai custom connectors).** The engine is also published
   as an MCP server. The user's own Claude does the talking and calls our tools; billing goes through the user's
   own Claude plan or API account.
   - Local mode: `pip install` + `claude mcp add`; runs on the user's computer over stdio, so files never leave it.
   - Remote mode: hosted MCP endpoint (Streamable HTTP) for claude.ai / Desktop connectors.
   - Tools (draft): `load_files`, `profile_data`, `get_options`, `set_options`, `run_step`, `get_step_report`,
     `run_analysis`, `build_dashboard`, `export`, `apply_settings_file`.
   - Tool results return summaries and change logs, not full data.
3. **No Claude at all.** Lists mode works fully; insight text uses templates.

Not used: logging in with a Claude Pro/Max subscription inside our own web app. That is not a supported
path for third-party apps as far as we know (to be re-checked against Anthropic's terms before launch).
Users with a subscription use the MCP route instead.

## 8.3 Settings file re-upload (decided 2026-11-23)

In v1 the user can upload a saved settings file together with a new data file. The app checks columns,
shows a mismatch list (missing, renamed, new columns, changed types) and lets the user map or skip each one
before running.

## 8.4 Root-cause analysis handles totals AND rates (decided 2026-11-23)

- Totals and counts: segment contribution split (parts add up to the whole change).
- Rates and averages (paid %, conversion %, average order): mix-versus-rate split. Total change = mix effect
  (group shares changed) + rate effect (each group's own rate changed). Dashboard labels "mix change" vs "real change".
- The goal step has a "How to measure it" field: total / average / count / rate.

## 8.5 Builder's calls (settled during review; user can override)

1. **Question type picks the stages.** "Just describe" skips causes, drop-off and advice. "Compare two groups" is its
   own module (significance test + effect size, explained in plain words). Feature selection runs only when there is a target.
2. **Reproducibility.** Same file + same settings → same numbers. AI-written text and user confirmations (e.g. spelling
   merges) are saved in the run record and the settings file, so a rerun shows the same words and asks nothing again.
3. **"Cleaned data" download** = output after cleaning + tidy steps, with extra columns for marked rows (copies, unusual
   values, broken checks, filled values). The heavily converted modelling copy (encoded/scaled) is a separate optional download.
   Feature engineering works on that modelling copy, never on the main dataset.
4. **Scale v1.** About 20 users at the same time; background job queue (RQ + Redis); heavy methods (similar-rows filling,
   SHAP) use a sample on very large files and say so.
5. **Unusual / anomaly findings** are never silently "fixed"; they appear as findings and "Before you share this" warnings.

## 8.6 v1 analysis guards and trust features (decided 2026-11-23)

All 12 "must have" items from `docs/prototype-test-and-comparison.md` are in v1:

1. **Incomplete last period (user rule).** The app finds the last date in the data (usually today or yesterday).
   If the latest month is not complete, it analyses **up to that date** and compares like for like:
   - default: **same days of the previous month** (1–20 May vs 1–20 April);
   - choices: same days last year (only if the data has it), full previous month scaled per day, or full months only
     (leave out the current month).
   - Labels always say "month to date (1–20 May)". Same rule for weeks, quarters and financial years.
2. Change vs normal noise: a change is called a finding only if it is bigger than normal ups and downs.
3. Fair comparisons: per-day figures, same weekdays, festival/holiday notes (Indian calendar default).
4. Metric definition shown on every number.
5. Drill-through from any number or bar to the rows behind it.
6. Targets / budget: typed or uploaded, actual vs target.
7. Number display: lakh/crore (default for INR) or million; currency; decimals.
8. Sensitive-column warning (gender, religion, caste, age, etc.) before using them to explain outcomes.
9. Many-groups guard (false-discovery control) when scanning segments.
10. AI text checked: every number in AI-written text must match a computed value, else the sentence is dropped.
11. Clear messages for problem files (corrupt, empty, no date column, no number column).
12. Sample datasets and a guided first run.

Also from the test (P1–P7): every number recomputed from the run; a stage dependency graph marks later steps
"needs re-run" when an earlier step changes; filters apply to every panel; grouped collapsible change log;
every warning has an action button.

## 8.7 Use-case packs (decided 2026-11-23)

The engine ships with 7 use-case packs (Sales, Marketing funnel, Customers leaving, HR, Finance, Survey, Operations).
A pack sets: detection hints, meaning of blank-like values, duplicate keys, extra cleaning and tidy choices, metric
definitions on the goal step, which analyses are possible (with reasons when not), analysis-specific choices, and the
dashboard layout. Full matrix and rules: `docs/use-case-option-matrix.md`. Unknown data falls back to universal choices only.

## 9. Left to the builder

- Exact chart library (Plotly vs ECharts), styling, component library.
- Job queue choice (FastAPI background tasks vs Celery/RQ) and file storage.
- Hosting/deployment (decided later, before launch).
- Exact numeric thresholds beyond the defaults stated above.
- Test datasets (should include messy real-world CSV/Excel samples).

## 10. Build order

1. Engine: load → profile → cleaning → wrangling, with options, audit log and tests.
2. Engine: EDA → features → descriptive → RCA → funnel → prescriptive → dashboard data.
3. Exports.
4. Backend API.
5. Frontend (quick mode, then guided mode).
6. AI goal step and insight text.
7. Later: Streamlit UI (Option A), accounts, more data sources.
