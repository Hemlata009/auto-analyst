# 2026-11-23: Use existing libraries instead of building from scratch

## Question / instruction
"If any requirement can be handled by a GitHub repo, tool or library, use it instead of making everything from scratch."

## What was checked (Python 3.14, scratch venv)
| Need | Library | Result | Our own code left |
|---|---|---|---|
| Delimiter detection | clevercsv | detects `;` correctly | none |
| Currency/number text | price-parser | `₹1,25,000`→125000, `₹12,50,000 p.a.`→1250000, `12,5`→12.5 | sign for `(1,200)` / `-1,200`; per-column decimal decision |
| Column name cleanup | pyjanitor `clean_names` | works | de-duplicate collisions (`order_value_2`) |
| Business checks | pandera | installs | map failures to change log |
| Indian holidays | holidays | 18 holidays in 2026 | (Plan 2) |
Already library-based: pandas, openpyxl/xlrd, msoffcrypto-tool, charset-normalizer, scikit-learn (KNN), rapidfuzz, pydantic.

Kept as our own code (no light library fits): header/junk-row detection, column role guessing (ydata-profiling too heavy for 6 GB RAM; used later for EDA), personal-data regex (Presidio needs large language models).

Planned for later plans: ydata-profiling (EDA), statsmodels/scipy (fair tests), SHAP + scikit-learn trees (drivers), statsforecast (forecasts), holidays, plotly, WeasyPrint/python-pptx/openpyxl (exports), FastAPI + RQ, anthropic SDK, official MCP Python SDK.

## Beginner explanation
Instead of making every tool ourselves, we use well-tested tools other people already made, like buying standard screws
instead of making them. We only write small "adapters" where the ready-made tool doesn't quite fit (for example, one
tool forgets the minus sign in "(1,200)", so we add that).

## Technical explanation
Plan amended (commit on branch engine-foundation); each task adds its own dependencies; custom code only for the gap,
documented in a comment.

## Next steps
Continue the engine build with the amended plan.
