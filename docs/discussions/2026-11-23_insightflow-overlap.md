# 2026-11-23: Check-in with the InsightFlow session (overlap found)

## What happened
User asked me to contact the other Claude session on this machine once. It works on **InsightFlow**
(`C:\Users\lenovo\OneDrive - PDPM IIITDM Jabalpur\Desktop\InsightFlow`). Verified read-only: real repo, 131 commits,
modules ingestion / profiling / cleaning / validation / audit / analytics, 57 test files.

## Findings
- Same core idea: upload → clean with user choices + defaults → trusted insights (incl. mix-vs-rate).
- InsightFlow: sales only (more domains later), Phase 1 (ingest→audit) and Phase 2 (exact KPIs, explanations, EDA,
  targets vs actual, holidays, volume/price/discount split, customer/product views, pivot, 7-sheet Excel) **done**,
  ~739 tests, tested on a real Kaggle file. Now designing a per-file choices screen (same as our choices).
- Auto Analyst: 7 packs, AI via user's Claude, dashboard, prototype v3; engine not built yet.
- No folder conflict. InsightFlow uses port 8000; PC has ~6 GB RAM (don't run both apps / tests at once).
- Their lessons: keep the core free of domain names (test enforces), money as exact scaled integers,
  never change raw files and trace every change to the original row, set bad rows aside instead of dropping,
  trust note on every number, freeze outputs as baseline tests per phase, one heavy job at a time.
- They asked for our `use-case-option-matrix.md`; path shared (read-only).

## Decision needed (user)
Merge, reuse, or keep separate. Plan 1 is paused until decided.

## Beginner explanation
Another helper on your computer is already building a very similar app, for sales files, and has finished the
"engine" part we were about to build. Building it twice wastes time, so you need to choose how the two fit together.

## Technical explanation
Plan 1 (aa_engine: load, profile, clean, rules, tidy, packs, pipeline) overlaps InsightFlow Phase 1 almost fully.
InsightFlow's layered YAML rule books (default → domain → dataset) map naturally onto our packs.

## Decision (user)
"Go with our plan... leave InsightFlow." → Projects stay separate. Auto Analyst builds its own engine per Plan 1.
No further coordination with the InsightFlow session. Practical note kept: avoid port 8000 and don't run heavy
jobs while InsightFlow's app is running (PC has ~6 GB RAM).
