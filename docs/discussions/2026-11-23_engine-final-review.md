# 2026-11-23: Engine foundation - final review and fixes

## What happened
After all 10 jobs were built and checked one by one, a final check of the whole engine found problems that only
show up when everything runs together on the practice files. One fix round corrected them; a last check confirmed
every fix (217 automatic checks pass).

## Decisions
- Spelling merges are only suggested, saved in your settings, and applied only after you have seen them. Look-alike
  words that mean different things (Satisfied / Unsatisfied, Active / Inactive, Store 12 / Store 13) are never merged.
- A column counts as dates only if its heading or other entries look like dates (salaries like 45,000 stay amounts).
- Money, ratings, survey answers and comments are never guessed, in every use case.
- Order of cleaning: blank words, extra spaces, leave-out rows, spellings, copies, fills; hiding personal details last.
- Big-file safety limits move to Plan 4 (server).

## Beginner explanation
1. Each part of the engine was checked on its own and looked fine.
2. When all parts ran together on the practice files, a few serious mistakes appeared, for example "Satisfied" answers
   being turned into "Unsatisfied" because the two words look alike.
3. These were all fixed in one go, and a final careful check confirmed the fixes.
4. A few small things are noted for later, such as a heading like "day_rate" being taken for a date; you can correct
   that yourself on the "Check columns" step until it is fixed.

## Technical explanation
- Final review (Opus) on 6a9d928..fe91e74: 2 Critical (C1 fuzzy spelling merges w/o confirmation; C2 Excel-serial role
  guessing on 5-digit money), 11 Important, promoted minors D1-D7. Fix wave 9b3d700..97ce4ec (14 commits), scoped
  re-review: all addressed, ready to merge. Suite 149 → 217 tests under -W error.
- Key changes: negation/digit guards + stored `RunConfig.spelling`; `allow_excel_serial=False` for role guessing with
  header/mixed-style requirement; `_defaults.yaml` money/comment never-fill patterns for all packs; stage reorder;
  header/sheet re-detection on reuse; offset-preserving dates; csv.reader with newline=""; marker-safe simple names +
  `RunResult.renamed`; 10-hex mask tags; per-column blank-token scoping; `new_personal` mismatch; RuleSpec validation.
- Parked: wide date-header regex (Plan 2), NaN join keys when called directly (Plan 2), sheet scanning cost and
  resource limits I11 (Plan 4).

## Next steps
Choose how to bring the engine branch into the main project, then Plan 2 (analysis engine).
