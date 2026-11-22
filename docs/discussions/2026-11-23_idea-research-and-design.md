# 2026-11-23: Idea, research of existing tools, and first design choices

## Question asked

"I want an app where you upload any data file and it does every analyst step from
scratch: data cleaning, data wrangling, EDA, feature engineering, imputation, RCA,
prescriptive and descriptive analysis, funnel analysis, and finally a dashboard with
key insights. At the start or between steps the user can set requirements from a
list of options: which imputation, which features, what duplicates mean, how to
handle missing values, which date-time format. Does something like this already exist?"

## Research findings (what exists)

| Step | Free building blocks | Products |
|---|---|---|
| Cleaning / imputation | DataRefine, datarefi, AutoDQ, Preprocessing App, OpenRefine | Tableau Prep, Alteryx, PyCharm Data Wrangler |
| Auto EDA report | ydata-profiling, Sweetviz, D-Tale, AutoEDA | — |
| Upload → clean → EDA → model prep | MLWiz, DataWiz, Streamline Analyst, PyCaret | KNIME, Orange |
| AI chat analyst | awesome-llm-apps data agent, Insight, LUMIN, DataMind, PandasAI | Julius AI, ChatGPT data analysis |
| Auto dashboard | RATH | Power BI, Tableau |
| User-configurable step pipeline | DataAssist (research paper only) | — |
| RCA, prescriptive, funnel (general) | nothing general-purpose found | Mixpanel / Amplitude (funnels only) |

**Conclusion:** parts exist; the full chain, with the user setting rules at every step,
does not. That gap is the product.

## Decisions taken in this discussion

1. **Audience:** anyone: students, working professionals, analysts, non-technical people.
2. **Choices:** every step has choices; every choice has a default so beginners can just click Next.
3. **Inputs:** CSV and Excel only for now; more sources later.
4. **Type:** a real product, not a learning project.
5. **Goal step:** both. The user types the goal in a sentence (AI turns it into settings,
   user confirms) **and** lists are always available as a fallback.
6. **Output:** on-screen dashboard **plus** downloads (cleaned data, PDF, slides, change log).
   Accounts / saved projects later.
7. **Build approach:** Option B (separate screens + Python engine), engine first.
   Later add Option A (simple Streamlit screens) on the same engine.

## Options considered for the build approach

- **A:** one-piece Python app (Streamlit). Quick, but plainer and weaker for many users.
- **B (chosen):** browser screens (Next.js) + Python engine/API (FastAPI). Real product, more work.
- **C:** everything in the browser. Private, but big files and heavy analysis struggle.

## Beginner explanation

1. The app is a "robot analyst": you give it a file, it cleans it, studies it,
   finds likely causes, suggests actions, and shows a final report screen.
2. At every step it has ready-made answers, so you can just press Next.
3. If you know what you want, you can change any answer from a simple list.
4. Like a washing machine: a standard cycle for most people, with dials for temperature
   and spin if you want them.
5. We build the "engine" (the part that does the work) first, then the screens,
   like testing a car engine on a stand before putting it in the car.

## Technical explanation

- Config-driven pipeline: each stage has a Pydantic options schema with defaults and help text,
  a `run(df, options) -> (df, report)` function and an audit log entry.
- A single run config (JSON/YAML) holds every option, so runs are reproducible.
- LLM is used only for intent → config mapping and insight text; numbers and data changes are deterministic.
- Stack: Python engine (pandas/Polars, DuckDB, scikit-learn, Feature-engine, SHAP),
  FastAPI backend with background jobs, Next.js frontend, exports via WeasyPrint / python-pptx.

## Next steps

1. Builder review of the design document, then user approval.
2. Write the implementation plan (engine first).
3. Start building the engine: load → profile → cleaning → wrangling.

Design document: `docs/superpowers/specs/2026-11-23-auto-analyst-design.md`
