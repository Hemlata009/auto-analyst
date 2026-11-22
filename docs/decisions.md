# Decisions log

| Date | Decision | Discussion |
|---|---|---|
| 2026-11-23 | Build an end-to-end "robot analyst" app; full chain + user-set rules is the gap vs existing tools | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | Audience: anyone, including non-technical users | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | Every step has choices, every choice has a default | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | Inputs v1: CSV and Excel only | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | It is a real product | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | Goal step: typed sentence (AI) + lists fallback | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | Output: on-screen dashboard + downloads; accounts later | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | Build approach B (Next.js + FastAPI + Python engine), engine first; add Streamlit UI later | [idea & research](discussions/2026-11-23_idea-research-and-design.md) |
| 2026-11-23 | Build a throwaway clickable UI prototype before approving the design | [ui prototype](discussions/2026-11-23_ui-prototype.md) |
| 2026-11-23 | Add 31 analyst requirements + edge-case list to scope; prototype v2 | [senior analyst review](discussions/2026-11-23_senior-analyst-review.md) |
| 2026-11-23 | AI access: user's own API key + MCP server + no-AI mode; app owner pays nothing | [claude access](discussions/2026-11-23_claude-access-and-settings-reuse.md) |
| 2026-11-23 | Settings file re-upload with mismatch check is in v1 | [claude access](discussions/2026-11-23_claude-access-and-settings-reuse.md) |
| 2026-11-23 | Root-cause analysis handles totals and rates (mix vs real change) | [claude access](discussions/2026-11-23_claude-access-and-settings-reuse.md) |
| 2026-11-23 | Prototype v2 tested (62/62 checks); 7 problems + 20 gaps listed; v1 scope pending | [prototype test](discussions/2026-11-23_prototype-test-and-comparison.md) |
| 2026-11-23 | Partial period: analyse up to the last date; compare same days of previous period by default | [prototype test](discussions/2026-11-23_prototype-test-and-comparison.md) |
| 2026-11-23 | All 12 must-have analysis guards are in v1 | [prototype test](discussions/2026-11-23_prototype-test-and-comparison.md) |
| 2026-11-23 | Options are per use case and per analysis; ask only when data can't tell, businesses differ, and results change a lot | [use-case testing](discussions/2026-11-23_use-case-testing.md) |
| 2026-11-23 | 7 use-case packs + problem files in v1 scope; prototype v3 | [use-case testing](discussions/2026-11-23_use-case-testing.md) |
| 2026-11-23 | Design approved after prototype v3 review (re-test: 292/292 pass); next: implementation plan | [use-case testing](discussions/2026-11-23_use-case-testing.md) |
| 2026-11-23 | Build split into 6 plans; Plan 1 = engine foundation (10 tasks, test-first) | [build plan](discussions/2026-11-23_build-plan-engine.md) |
| 2026-11-23 | Plan 1 paused: InsightFlow already has a built engine for the same idea; user to decide merge/reuse/separate | [insightflow overlap](discussions/2026-11-23_insightflow-overlap.md) |
| 2026-11-23 | Keep Auto Analyst separate from InsightFlow; build our own engine (Plan 1 resumes) | [insightflow overlap](discussions/2026-11-23_insightflow-overlap.md) |
| 2026-11-23 | Library-first: use existing libraries (clevercsv, price-parser, pyjanitor, pandera, …); own code only for gaps | [libraries](discussions/2026-11-23_use-existing-libraries.md) |
| 2026-11-23 | Engine foundation (Plan 1, 10 tasks) built and reviewed; next: whole-branch review, then Plan 2 (analysis engine) | [engine built](discussions/2026-11-23_engine-foundation-built.md) |
| 2026-11-23 | Engine final review fixes: spelling merges confirmed/saved only; money/ratings/answers never guessed everywhere; resource limits to Plan 4 | [engine final review](discussions/2026-11-23_engine-final-review.md) |
| 2026-11-23 | Project on GitHub (private), automatic tests on every push; engine marked working via CI badge | [github publish](discussions/2026-11-23_github-publish.md) |
