# 2026-11-23: Testing every use case and every kind of analysis (prototype v3)

## Question asked
"Test the prototype for every use case and each kind of analysis, experience which options to give the user,
find where options are needed, act like an experienced product analyst, and make the required changes."

## What was done
1. Defined 7 use-case packs with realistic messy sample files: Sales, Marketing funnel, Customers leaving, HR, Finance,
   Survey, Operations, plus 3 problem files (password-protected, no date column, no rows).
2. Ran every kind of analysis against each pack (15 kinds) and wrote down where the answer depends on the business.
   Result: `docs/use-case-option-matrix.md` (rules for when to ask, universal choices, per-pack choices,
   analysis × use-case table, 15 lessons).
3. Rebuilt the prototype as v3 (same link): each pack drives its own data, choices, possible/not-possible analyses,
   analysis-specific choices (appear only when that analysis is picked) and dashboard.
4. Also built from the earlier must-have list: sample files, problem-file messages, wrong-use-case warning,
   "how calculated · see rows" on every number, month-to-date comparisons, partial-month projection, sensitive-column
   handling, out-of-date warning after changing earlier steps, rows after cleaning that follow your choices,
   grouped change log, working actions on warnings.
5. Browser test (`prototype/tests/test_prototype.py`): 292 checks across 7 packs + problem files on desktop and phone, 0 failures.

## Decision
Options are given per use case and per analysis, following the 3-part rule: ask only when the data can't tell,
businesses differ, and the result changes a lot. Everything else is a logged default (Expert mode).

## Beginner explanation
1. I made seven different "practice files", like a shop's orders, a website's clicks, an HR list, a budget and a survey.
2. For each, I asked the questions a real team would ask and noted every spot where the app can't guess the right answer.
3. Those spots became choices; everything else is decided for you and written in the "what was done" list.
4. Example: in an HR file an empty "exit date" means "still working here", not "missing". The app now asks that.

## Technical explanation
- Pack = config object: columns + roles, detected issues, value tokens (blank-like values, duplicate keys), pack-specific
  option groups per stage, available/unavailable analyses with reasons, analysis-scoped options (`need`), dashboard spec.
- Universal option groups are generated from pack variables; pack groups are appended per stage.
- Stage dependency: any change marks later visited stages stale; dashboard shows "out of date" until re-run.
- Rows after cleaning computed from the change log (sum of removals).

## Next steps
1. User clicks through v3 (try each sample on the Upload page).
2. Approve the design, then write the implementation plan (engine first, built around these packs).
