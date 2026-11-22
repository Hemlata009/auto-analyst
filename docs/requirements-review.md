# Requirements review: senior analyst gap check

Date: 2026-11-23
Reviewed: prototype v1 (`prototype/ui-prototype.html`) against what a senior business / data / product
analyst does in real projects, and against what leading tools offer.

## Tools benchmarked (what each does best)

| Tool | Best idea we should learn from |
|---|---|
| Power BI (Key Influencers, Decomposition Tree) | Ranking what drives a number; drilling a total down level by level |
| Tableau (Explain Data) | Click a surprising point and get "why is this different" |
| Julius AI / ChatGPT data analysis | Ask follow-up questions in plain words |
| Dataiku / Trifacta (Prepare recipes) | Suggested cleaning actions per column; fuzzy grouping of spellings; saved "recipes" reused on new files |
| OpenRefine | Clustering "Mumbai / mumbai / Bombay" into one value |
| Great Expectations | Business rules ("value must be > 0") checked and reported |
| ydata-profiling | Automatic warnings: constant columns, high blanks, skew, duplicates |
| Mixpanel / Amplitude | Funnels, cohorts (do people come back), retention |
| Alteryx | Joining several files; repeatable workflows |
| Excel "Analyze Data" | Zero-effort first insights for non-technical users |

## Gaps found in prototype v1, now added in prototype v2

### A. Getting data in
1. **More than one file + joining** (orders + customers on `customer_id`), with match rate and unmatched rows.
2. **Messy file layout**: title rows above the header, "Grand Total" rows at the bottom, empty rows/columns,
   merged cells, Excel formulas (use their values), several sheets.
3. **Disguised blanks**: "NA", "N/A", "null", "-", "?", 999, 0. The user decides what counts as blank.
4. **Number formats**: currency symbols, thousands separators, Indian lakh grouping (1,25,000), decimal comma
   (1.234,56), negatives in brackets (1,200), percentages.
5. **Privacy**: detect personal data (email, phone, PAN/Aadhaar-like) and mask / remove / keep.

### B. Understanding the data
6. **Check columns step**: the user confirms each column's role (label/ID, date, number to measure, category,
   ignore). Wrong roles = wrong analysis, so this must be visible and editable.
7. **Use-case templates** (Sales, Marketing funnel, Customer churn, HR, Finance, Survey, Operations):
   sets good defaults and suggests questions for non-technical users.
8. **Business calendar**: financial year start (April in India), week start day, time zone.
9. **Simple / Expert mode**: beginners see few choices; experts get fine-tuning (fill by group, outlier
   strictness, minimum group size).

### C. Cleaning and rules
10. **Spelling variants** merged with user confirmation.
11. **Fill by group** (middle age per region) and a column marking which values were filled.
12. **Business checks (rules)**: value > 0, delivery after order, age in a sensible range, no future dates,
    plus "add your own check". Each shows how many rows break it and what to do.
13. **Before / after preview** of sample rows for every cleaning step.
14. **Leave out rows**: test orders, cancelled orders, date range.
15. **Calculated columns** (unit_price = order_value ÷ quantity).

### D. Analysis
16. **Metric definitions**: total, average, count, or a rate (paid ÷ placed). A wrong definition is the most
    common analyst mistake.
17. **Unusual days** (anomalies in a time series), e.g. days with zero orders (often missing data).
18. **Do customers come back** (cohorts / retention).
19. **The few that matter most** (80/20, Pareto).
20. **What-if**: "if payment success went back to 93%, revenue would rise by about ₹3.0L".
21. **Small-group guard**: groups with too few rows are not used for conclusions.
22. **Confidence on every finding** (high / medium / low) and "how we know".

### E. Results
23. **Dashboard filters** (region) so one dashboard answers many questions.
24. **"Before you share this"** warnings: things that could make a finding wrong.
25. **Hide / keep findings** before exporting.
26. **Ask a follow-up question** about the results.
27. **Data quality score** before and after cleaning.
28. **Extra downloads**: Python notebook of every step (for students and analysts), data quality report.

### F. Working style
29. **Undo** any change; **save progress** and resume later (link valid 24 hours in v1, no accounts).
30. **Plain-language errors and "not possible because…"** messages with how to fix.
31. **Long jobs**: progress bar and cancel.

## Edge cases the product must handle (engine test list)

| Area | Edge case | Expected behaviour |
|---|---|---|
| File | Empty file / only headers | Stop with "This file has no data rows" |
| File | Password-protected or corrupt Excel | Plain error + "save it again without a password" |
| File | Very large file (> limit) | Refuse with the limit; suggest splitting or sampling |
| File | Unknown encoding (Latin-1, UTF-16) | Auto-detect; show a preview so the user can switch |
| File | Semicolon / tab delimiter | Auto-detect; user can change |
| File | Header not in row 1, title rows above | Detect; user can pick the header row |
| File | Duplicate column names | Rename to name_1, name_2 and tell the user |
| File | Totals / subtotal rows | Detect and offer to remove |
| Values | Mixed types in one column ("12", "twelve") | Count bad values; offer to blank them |
| Values | Decimal comma vs dot, lakh grouping | Detect per column; user can change |
| Values | Disguised blanks (NA, -, 999, 0) | User chooses what counts as blank |
| Values | All values blank / one value only | Flag as useless column; suggest removing |
| Values | IDs that look like numbers (pin codes, phone) | Keep as text; never add them up |
| Values | Leading zeros (00123) | Preserve as text |
| Dates | Mixed styles, ambiguous 04/05 | Detect; ask day-first vs month-first |
| Dates | Excel serial dates (45123) | Convert to dates |
| Dates | Future or impossible dates | Business check flags them |
| Dates | Time zones / daylight saving | User picks zone; default none |
| Dates | Gaps (missing days) | Shown as "unusual days", not silently filled |
| Duplicates | Exact vs by key vs near-duplicate | User defines; show counts for each |
| Blanks | > 60% blank column | Suggest removing |
| Blanks | Blank target column | Rows left out of that analysis, with a count |
| Outliers | Real big orders vs errors | Default "mark, don't change" |
| Categories | Spelling variants, case, spaces | Suggest merges; user confirms |
| Categories | Too many categories (1,000+ cities) | Group small ones as "Other" for charts |
| Analysis | Too few rows / small groups | Skip with "too few to trust" |
| Analysis | No date column | Trend / change / cohort analysis says "not possible" + why |
| Analysis | No stage data | Funnel says "not possible" + what data would enable it |
| Analysis | Rate metric changes due to mix | Mix-versus-rate split, not a plain sum split |
| Analysis | Strong correlation | Worded as "moves together", never "causes" |
| Analysis | Simpson's paradox (overall vs groups disagree) | Warn in "Before you share this" |
| Join | Low match rate / many-to-many keys | Show match rate; warn when rows multiply |
| Join | Key types differ ("00123" vs 123) | Normalise before matching; report |
| Privacy | Emails / phones / IDs present | Detect; default mask; never sent to AI |
| AI | AI unavailable or quota used | Lists mode keeps working; template text for insights |
| AI | AI suggests a column that does not exist | Rejected by schema check before showing |
| Settings reuse | New file missing a column | Show mismatch list; let user map or skip |

## Sources
- [Tellius: augmented analytics platforms 2026](https://www.tellius.com/resources/blog/best-augmented-analytics-platforms-in-2026-12-tools-compared-for-automated-insight-discovery-governance-and-analytical-depth)
- [Julius vs Power BI](https://www.thebricks.com/resources/julius-vs-power-bi), [Julius vs Tableau](https://www.thebricks.com/resources/julius-vs-tableau)
- [Dataiku Prepare recipe](https://knowledge.dataiku.com/9.0/courses/quick-start/business-analyst/prepare-data.html), [Dataiku fuzzy clustering](https://community.dataiku.com/discussion/9163/how-to-standardize-text-fields-using-fuzzy-values-clustering)
- [Data preparation software 2026](https://zipdo.co/best/data-preparation-software/)
- Feature knowledge of Power BI, Tableau, OpenRefine, Great Expectations, ydata-profiling, Mixpanel/Amplitude from their public docs (not re-fetched this session).
