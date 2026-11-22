# Engine foundation built (Plan 1)

Date: 2026-11-23

## What was done
Plan 1 (10 tasks) is finished: the engine in `engine/` (package `aa_engine`). Each task was built, then
checked by an independent reviewer; fix rounds followed where the reviewer found real problems.

## Beginner explanation
1. We built the "kitchen" of the app: the part that takes a messy sheet and tidies it.
2. It opens the file, works out where the real table starts, and skips title lines.
3. It looks at each heading and guesses what kind of information sits under it (dates, money, names).
4. It fixes small mess: blanks written as "n/a", lines that appear twice, spelling slips.
5. It hides private details like emails, but keeps the same person with the same code.
6. It writes down every change in plain words, so nothing happens in secret.
7. Every step was built, then checked by a second pair of eyes. The checks found real slips, for example:
   - A shop called "Total Wine" was thrown away as if it were a "Total" line.
   - A code like "u1" was treated as an amount.
   - A heading called "amount_paid" was mistaken for a code number.
   - Entries that could not be understood were not mentioned.
   - Private details were hidden before the staff-email lines were left out.
   - Survey answers were being filled in with the most common answer.
   All were fixed.
8. Rule from you: use ready-made tools first, write our own only where nothing fits.

## Options considered
- Write everything ourselves: slower, more bugs. Rejected.
- Library-first (decided earlier): clevercsv, price-parser, pyjanitor, pandera, scikit-learn, rapidfuzz,
  msoffcrypto, charset-normalizer used; own code only for gaps.

## Decision
Engine foundation accepted as built; library-first kept. Reason: every task passed an independent review
after fixes, and the full suite is green.

## Next steps
1. Final review of the whole branch.
2. Plan 2: the analysis engine.

## Technical explanation
- Package `aa_engine`: `inspect_file` / `load_table` / `join_tables`, `profile_table`, `detect_pack` /
  `load_pack` / `list_packs` (7 packs + generic), `build_options` / `default_config`, `run_pipeline(files,
  config, today)` returning `RunResult(df, changes, rows_in, rows_out, skipped)`, and settings files
  (`save_settings`, `load_settings`, `check_settings`, `stale_stages`).
- Every step emits typed `Change` records (stage, kind, text, rows_removed, column) as the audit log.
- Review fixes: totals-row detection now matches whole-row patterns rather than any cell containing "Total";
  ID-like codes stay text; role guess for money-like names beats the ID suffix; unparseable values are
  reported; PII masking runs after row exclusion; survey imputation no longer uses the mode.
- Tests run with `-W error`; see engine/README.md for the commands.
