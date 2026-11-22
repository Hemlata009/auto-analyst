# 2026-11-23: Testing prototype v2 and comparing with other tools

## Question asked
"Test the prototype, find gaps as a senior analyst, list them, and compare with other existing tools/apps/GitHub repos."

## What was done
1. Automated click-through in a real browser (Playwright): 62 checks pass on desktop and phone, no errors.
2. Found 7 behaviour problems (P1–P7) and 20 missing requirements (12 must-have for v1).
3. Compared with 10 tools / repos. Full report: `docs/prototype-test-and-comparison.md`.

## Decision
Pending user review: which of the 12 "must have" items go into v1, and whether to update the prototype (v3).

## Beginner explanation
1. I used a robot to click every button in the prototype, on a big screen and a phone screen. Everything clicks.
2. But some numbers don't react to your choices yet, and changing an early step doesn't update later steps.
   The real app must fix both.
3. A careful analyst would also check things like "is the last month complete?" and "is this drop bigger than normal ups and downs?"
4. Compared with other tools, ours is the only one that guides beginners step by step with ready answers and a full record of
   changes; others are stronger at editable dashboards and forecasting.

## Technical explanation
- Test: `prototype/tests/test_prototype.py` (Chromium, 1280px and 390px), checks overflow, console errors and interaction outcomes.
- Key engine requirement from P1/P2: a dependency graph between stages with invalidation ("needs re-run") on upstream change.
- New analysis guards: partial-period detection, noise vs change test, multiple-comparison control, metric lineage / drill-through.

## Next steps
1. User picks which gaps go into v1.
2. Optionally update prototype to v3.
3. Approve design, write implementation plan.

## Follow-up decision (user)
- "If data is only up to 20 May, analyse till that date. Most of the time data is up to today/yesterday."
  → Default: month-to-date compared with the same days of the previous month (1–20 May vs 1–20 April).
- All 12 must-have items go into v1. Recorded in design doc section 8.6.
