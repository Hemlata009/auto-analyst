# Auto Analyst: progress so far

Last updated: 2026-11-23

## Done
1. **Idea and research.** Checked existing tools (Power BI, Tableau, Julius AI, Dataiku, OpenRefine, PandasAI, ...).
   Gap found: nothing does the full analyst job with the user choosing the rules at every step.
2. **Requirements agreed.** For anyone (incl. non-technical), CSV/Excel first, a real product, every choice has a default,
   AI via the user's own Claude (API key or MCP), downloads + dashboard, settings reusable next month.
3. **Clickable prototype (v1 → v3).** 11 steps, 7 use cases (sales, marketing, customers leaving, HR, finance, survey,
   operations) + problem files; tested with 292 automatic browser checks.
4. **Analyst reviews.** 31 extra requirements, 35 tricky cases, 12 must-haves (month-to-date, see-the-rows, sensitive
   columns, ...), and the use-case option matrix.
5. **Design approved** and split into 6 build plans.
6. **Plan 1 built: the engine foundation.** Reads files safely, works out what each column is, cleans by the user's
   choices, runs business checks, tidies, 7 use-case packs, keeps a full "what was done" list, same result every time,
   reusable settings. Uses existing libraries wherever they fit. Every job checked by a separate reviewer; a final review
   caught and fixed serious issues. 217 tests pass.
7. **On GitHub** (private): github.com/Hemlata009/auto-analyst, tests run automatically on every upload (green).

## Not yet built
| Plan | What |
|---|---|
| 2 | Analysis engine: explore, causes (incl. mix vs real change), drop-off, cohorts, SLA, forecasts, what-if, guards, month-to-date |
| 3 | Downloads: PDF report, slides, Excel, notebook |
| 4 | Server, background jobs, big-file safety limits |
| 5 | Screens (from the prototype) |
| 6 | Claude connection: your own API key + MCP server |

## Known follow-ups
- Plan 2 first fix: headings like "day_rate" or "candidate_score" can be taken for dates.
- Plan 4: big-file memory limits.
