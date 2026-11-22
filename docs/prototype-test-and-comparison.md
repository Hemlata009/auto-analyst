# Prototype v2: test results, analyst gaps, and comparison with other tools

Date: 2026-11-23
Test script: `prototype/tests/test_prototype.py` (Playwright, Chromium, desktop 1280px + phone 390px)

## 1. Click-through test results

- 62 checks pass, 0 fail, 0 console errors, no sideways scrolling on any screen (desktop and phone).
- Checked: second file + join, change log updates, changed-count badges, undo (choices and custom rules),
  Simple/Expert sync, column roles, template example questions, before/after rows, date format preview,
  analysis options reaching the dashboard, region filter, hide finding, what-if maths (+₹3.0L at 93%), Q&A, downloads.

## 2. Problems the test exposed (prototype behaviour that the real app must get right)

| # | What happens | Why it matters | Fix in real app |
|---|---|---|---|
| P1 | Choosing "Remove 774 rows" still shows "12,145 rows after cleaning" and the same KPIs | Choices look like they change nothing | Every number recomputed from the run; show "your choices changed revenue by X" |
| P2 | Changing `age` to "Category" still says "filled blank ages with the middle value" | Later steps ignore earlier changes | Steps depend on each other: an upstream change marks later steps "needs re-run" |
| P3 | Picking the "People / HR" template on sales data changes only example questions | Wrong template goes unnoticed | Warn: "This file doesn't look like HR data"; template drives goal and defaults |
| P4 | Region filter changes KPIs and charts, but findings and the causes chart stay all-regions | Mixed scope confuses readers | Filter applies to everything, or each panel says its scope clearly |
| P5 | Channel filter does nothing | Dead control | All filters work the same way |
| P6 | "Removed" tags render as tall blocks in the long change log; the log has 35+ lines | Hard to read | Group the log by step, collapsible, tags fixed width |
| P7 | "Before you share this" says 18–19 May may be missing data, but offers no action | User can't act on the warning | Button: "Recompute without these days" |

## 3. Requirements still missing (senior analyst view)

### Must have for v1
1. **Incomplete last period**: detect a partial last month (e.g. data ends 20 May) and compare like-for-like.
2. **Is the change real or normal noise?** Compare the drop with normal month-to-month swings before calling it a finding.
3. **Fair comparisons**: per-day figures (31 vs 30 days), same weekdays, holidays/festivals (Diwali) note.
4. **Metric definitions shown on every number**: hover/click a KPI to see its formula and filters.
5. **Drill-through**: click any number or bar to see the rows behind it ("every number shows where it came from").
6. **Targets / budget**: upload or type targets and see actual vs target.
7. **Number display**: lakh/crore vs million, currency, decimals.
8. **Sensitive columns** (gender, religion, caste, age in HR data): warn before using them to explain outcomes.
9. **Many-segment guard**: when scanning many groups, some will look unusual by chance; adjust and say so.
10. **AI text checked against numbers**: every number in AI-written text must match a computed value.
11. **Problem-file demo states**: corrupt file, no date column, no number column, everything blank.
12. **Sample datasets and a guided first run** for people who have no file yet.

### Should have (v1.1)
13. **Forecast**: simple next-month forecast with a range.
14. **Customer groups**: RFM-style segments (best, at-risk, lost).
15. **Text columns**: themes and sentiment in survey comments or reviews.
16. **Maps** for state/city data.
17. **Pivot / free exploration**: drag columns to slice the data yourself.
18. **Edit the dashboard**: change chart type, add or remove charts, reorder.
19. **Compare runs**: this month's run against last month's.

### Later
20. Share link, comments, scheduled refresh, accounts, database connectors, Hindi and other languages.

## 4. Comparison with existing tools

Legend: ✓ yes · ~ partly / needs manual work · ✗ no · ? not confirmed.
Based on public descriptions and reviews, not hands-on testing of each tool.

| Capability | **Auto Analyst (plan)** | Julius AI / ChatGPT data analysis | Power BI / Tableau | Dataiku / Alteryx | OpenRefine | ydata-profiling / Sweetviz | PandasAI | MS Data Formulator | RATH | Streamline Analyst / MLWiz | ThoughtSpot |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Upload CSV/Excel, no code | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ (Python) | ✗ (Python) | ✓ | ✓ | ✓ | ~ |
| Guided steps with defaults for beginners | ✓ | ✗ (chat) | ✗ | ~ | ✗ | ✗ | ✗ | ✗ | ~ | ~ | ✗ |
| User sets cleaning rules (blanks, copies, dates) | ✓ | ~ (by asking) | ~ (Power Query) | ✓ | ✓ | ✗ (report only) | ~ | ✗ | ~ | ~ | ✗ |
| Business rule checks | ✓ | ✗ | ~ | ✓ | ~ | ~ (warnings) | ✗ | ✗ | ✗ | ✗ | ✗ |
| Change log of every data change | ✓ | ~ (code shown) | ~ (applied steps) | ✓ | ✓ | ✗ | ~ | ✗ | ✗ | ✗ | ✗ |
| Reusable settings on next file | ✓ | ✗ | ✓ | ✓ | ✓ (JSON) | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ |
| Root-cause / drivers | ✓ (incl. mix vs rate) | ~ (by asking) | ✓ (Key Influencers, Explain Data) | ~ | ✗ | ✗ | ~ | ✗ | ~ | ✗ | ✓ (SpotIQ) |
| Funnel / cohort | ✓ | ~ | ~ | ~ | ✗ | ✗ | ~ | ✗ | ✗ | ✗ | ~ |
| What-if | ✓ | ~ | ✓ | ~ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ? |
| Forecast | ✗ (v1.1) | ✓ | ✓ | ✓ | ✗ | ✗ | ~ | ✗ | ✗ | ✓ (ML models) | ✓ |
| Confidence + "before you share" warnings | ✓ | ✗ | ✗ | ✗ | ✗ | ~ | ✗ | ✗ | ✗ | ✗ | ✗ |
| Dashboard | ✓ (fixed) | ~ | ✓ (fully editable) | ✓ | ✗ | report | ✗ | charts | ✓ | ~ | ✓ |
| Plain-English insights | ✓ | ✓ | ~ (Copilot) | ~ | ✗ | ✗ | ✓ | ~ | ~ | ~ | ✓ |
| Bring your own Claude (key / MCP) | ✓ | ✗ | ✗ | ~ (LLM connections) | ✗ | ✗ | ✓ (any LLM key) | ✓ (any LLM key) | ✗ | ✓ (OpenAI key) | ✗ |
| Export notebook / code | ✓ | ✓ | ✗ | ✓ | ✓ (JSON ops) | ✓ | ✓ | ✓ | ✗ | ~ | ✗ |
| Open source / free | ? (decide) | ✗ ($35–45/mo) | ✗ / ~ (Desktop free) | ✗ | ✓ | ✓ | ✓ (MIT) | ✓ | ✓ | ✓ | ✗ |

### Where we lead
- The only option that combines **guided steps with defaults**, **user-set rules at every step**, a **full change log**,
  **business checks**, **confidence and warnings**, and **mix-vs-rate root cause**, all in one flow.
- **Bring your own Claude** via API key or MCP: no AI bill for the app owner.

### Where others lead (and our answer)
- **Power BI / Tableau**: editable dashboards, pivots, sharing, huge data → gaps 17, 18, 20.
- **Julius / ChatGPT**: free-form questions on anything → our Q&A box plus guided flow; keep Q&A strong.
- **Dataiku / Alteryx**: big-team workflows, connectors, scheduling → later.
- **ThoughtSpot / Akkio / Streamline**: forecasting and ML → gap 13 (v1.1).
- **Open-source tools**: free and inspectable → decide our licence (open core?).

## 5. Sources
- [Towards AI: open-source AI tools for data analysis](https://pub.towardsai.net/5-open-source-ai-tools-for-data-analysis-and-report-generation-b760cc2224ba)
- [PandasAI overview](https://devtoollab.com/ai-tools/pandas-ai), [Data Formulator overview](https://www.stork.ai/en/data-formulator)
- [Powerdrill: best AI data analytics tools 2026](https://powerdrill.ai/blog/best-ai-data-analytics-tools) (vendor-written)
- [BlazeSQL: Julius AI alternatives](https://www.blazesql.com/blog/julius-ai-alternatives)
- [Rework: best AI tools for data analysis 2026](https://resources.rework.com/ja/tools/ai-tools/best-ai-tools-for-data-analysis-2026)
- [ThoughtSpot: augmented analytics tools](https://www.thoughtspot.com/data-trends/analytics/augmented-analytics-tools)
- [Holistics: AI BI tools](https://www.holistics.io/bi-tools/ai-analytics/)
- Earlier sources in `docs/requirements-review.md`. Table cells marked ~ or ? should be confirmed before any public comparison.
