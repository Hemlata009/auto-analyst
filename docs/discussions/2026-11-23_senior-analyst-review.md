# 2026-11-23: Senior analyst review and prototype v2

## Question asked
"Check as a senior business/data/product analyst whether any requirement is missing from the prototype, then add it.
Make a robust product covering all edge cases. Look at the tools available first."

## What was done
1. Benchmarked tools: Power BI, Tableau, Julius AI, Dataiku/Trifacta, OpenRefine, Great Expectations,
   ydata-profiling, Mixpanel/Amplitude, Alteryx, Excel Analyze Data.
2. Found 31 missing requirements and an edge-case list of 35 cases: `docs/requirements-review.md`.
3. Rebuilt the prototype (v2), same link: https://claude.ai/artifact/TVKm6UuB28FveH9yUD78EZ
4. Added section 11 to the design doc.

## Decision
All 31 requirements go into the product scope (shown in prototype v2). Accounts, other data sources and
the Streamlit UI stay "later".

## Beginner explanation
1. A good analyst doesn't just clean and chart. They also check what each column really means, check business
   rules ("an order can't be worth less than zero"), say how sure they are, and warn about what could be wrong.
2. The new version adds those habits as steps and buttons, so the app works like a careful senior analyst.
3. Beginners see a short list of choices (Simple). Experts can open every fine-tuning choice (Expert).

## Technical explanation
- New stages: use-case preset, column-role confirmation (semantic typing), rule validation (expectations),
  run/progress stage. Option groups gain `expert` and conditional `when` flags.
- Analysis adds anomaly detection, cohort retention, Pareto, what-if (simple counterfactual), minimum
  support threshold, confidence labels, and feasibility checks ("not possible because").
- Cross-cutting: undo stack, save/resume token, per-step reset, data-quality score.

## Next steps
1. User reviews prototype v2.
2. Answer the 3 pending questions (rate metrics, who pays for AI, settings re-upload in v1).
3. Approve the design, then write the implementation plan (engine first).
