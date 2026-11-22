# 2026-11-23: Build plan, part 1 (engine foundation)

## What happened
- Prototype v3 re-tested before moving on: 292/292 checks pass. User said "move ahead" → design approved.
- The build is split into 6 plans: 1 Engine foundation · 2 Analysis engine · 3 Exports · 4 Backend API · 5 Frontend · 6 Claude access (API key + MCP).
- Plan 1 written: `docs/superpowers/plans/2026-11-23-engine-foundation.md` (10 tasks).

## Beginner explanation
1. We build the "engine" first: the part that reads your file, cleans it and keeps a record of every change.
2. The plan is a checklist of 10 small jobs. Each job starts with a test (a small automatic check) and ends with a saved step.
3. Like building a machine part by part and testing each part on a bench before fitting it in.

## Technical explanation
- Python package `aa_engine`; stages are pure functions `(df, options) -> (df, changes)`; `RunConfig` is the settings file.
- Packs are YAML data; `build_options` turns profile + pack into the same option keys the prototype uses.
- Test-first; a seeded sample generator with a manifest of injected problems drives end-to-end tests for all 7 packs.

## Next step
User reviews the plan and picks how to build: subagent-driven or native.
