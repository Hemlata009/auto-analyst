# 2026-11-23: Clickable UI prototype

## Question asked
"First make an artifact for this UI so I can check the prototype, then we discuss whether we are going in the correct direction."

## Also pending from the design review (not yet answered by the user)
1. Why-did-it-change analysis: totals only, or totals + rates/averages? (recommended: both)
2. Who pays for AI: app owner with daily free limit / users bring own key / both? (recommended: owner now, both later)
3. Settings file: re-upload next month in v1? (recommended: yes)

## What was built
- Throwaway clickable prototype: `prototype/ui-prototype.html`
- Live link: https://claude.ai/artifact/TVKm6UuB28FveH9yUD78EZ (private)
- Uses one made-up example file (orders_jan_may_2026.xlsx). No real data processing.

## Screens
1. Upload: file facts (rows, copies, blanks, odd values) + column table + sheet / header choices.
2. Your goal: typed question -> "Did you mean this?" card -> lists fallback -> Quick or Step-by-step mode.
3. Clean, 4. Tidy & format, 5. Explore, 6. Prepare columns, 7. Analyse: each with choices (recommended pre-picked),
   a one-line explanation, and a live "What this step changed" list.
8. Dashboard: key numbers, revenue chart, key findings (causes marked "likely"), suggestions with evidence,
   downloads, full change log.

## Beginner explanation
1. It is a clickable sketch, like a cardboard model of a machine: buttons work, but nothing real is computed.
2. Every step shows ready-picked answers; changing one updates the "what changed" list at once.
3. The left list shows all steps; an orange number shows how many answers you changed.

## Technical explanation
- Single HTML file, vanilla JS, data-driven: `OPTIONS` defines each stage's option groups (choices, default, help, log line).
- Change log and "changed from recommended" counters are derived from selection state, mirroring the planned
  engine design (options schema + audit log).
- Charts are inline SVG with one scale per chart; theme tokens for light/dark.

## Next steps
1. User reviews the prototype and says what is right / wrong / missing.
2. Answer the 3 pending design questions.
3. Update the design doc, get approval, then write the implementation plan.
