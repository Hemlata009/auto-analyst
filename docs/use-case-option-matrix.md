# Use-case option matrix (product analyst review)

Date: 2026-11-23
Method: for each use case, take a realistic messy file, ask the questions a real team asks, run each kind of
analysis on it, and write down every place where **the right answer depends on the user's business**. Those
places become choices. Everything else is automated with a default and only shown in Expert mode.
Prototype v3 implements every pack below (`prototype/ui-prototype.html`, "Try a sample").

## 1. When do we ask the user? (option design rules)

Ask (show a choice in Simple mode) only when **all three** are true:
1. **The data cannot tell us.** Example: does a blank `exit_date` mean "still employed" or "missing"?
2. **Businesses really differ.** Example: who counts as a churned customer.
3. **The answer changes the result a lot.** Example: last-click vs first-click credit changes the "best channel".

Otherwise: use the default, log it, and show it only in Expert mode.

Always:
- Pre-pick the recommended choice, with a one-line reason in plain words.
- Show the effect ("removes 774 rows", "changes churn from 3.9% to 3.1%").
- If a choice is impossible for this data, show it greyed out with the reason and what would unlock it.

## 2. Choices every use case gets (universal)

| Step | Choice | Default | Ask in Simple mode? |
|---|---|---|---|
| Upload | Sheet, header row, junk rows (titles, totals) | Auto-detect | Only if found |
| Columns | What each column is | App's guess | Always (review table) |
| Columns | Personal details (name, email, phone, PAN) | Hide | Only if found |
| Columns | Sensitive columns (gender, age, religion, caste) | Fairness checks only | Only if found |
| Columns | Financial year start, number style (lakh/crore) | April, lakh/crore | Yes |
| Clean | What counts as blank (NA, -, 0, 999, "(not set)") | Depends on pack | Only values found |
| Clean | What counts as a copy | Depends on pack | Yes |
| Clean | Blank numbers / categories | Depends on column meaning | Only if found |
| Clean | Spelling variants | Merge, with confirmation | Only if found |
| Clean | Unusual values | Mark, don't change | Only if found |
| Checks | Business rules | Suggested per pack | Yes |
| Tidy | Date reading (day/month first), date style, time zone | Day first, YYYY-MM-DD, as file | Only if ambiguous |
| Tidy | Rows to leave out (tests, staff, spam) | Per pack | Yes |
| Analyse | Which analyses | Per pack | Yes |
| Analyse | Incomplete latest period | Same days of previous period | Only if latest period is incomplete |
| Analyse | Smallest group to trust | 30 (10 people for HR, for privacy) | Expert |

## 3. Choices specific to each use case

### Sales / orders (`orders_jan_may_2026.xlsx`)
| Where | Choice | Default | Why it needs asking |
|---|---|---|---|
| Goal | What counts as revenue | Net of discounts, before returns | Finance and sales teams define it differently |
| Goal | GST | Exclude | Changes totals by 18% |
| Goal | Monthly target | None (type or upload) | Needed for actual vs target |
| Analyse | Funnel steps from order status | Placed → Paid → Shipped → Delivered | Status names differ per company |
| Analyse | How to measure | Total | Total vs average vs rate changes the root-cause method |

### Marketing funnel / web events (`web_events_oct_2026.csv`)
| Where | Choice | Default | Why |
|---|---|---|---|
| Clean | Blank-looking values | "(not set)" is blank; "(direct)" is **not** blank | "(direct)" is a real channel |
| Clean | Copies | Same user + event within 2 seconds (double-fired tracking) | Exact-row copies miss these |
| Clean | Bot-like traffic | Remove | Bots inflate visits and kill conversion |
| Tidy | Time zone | Convert UTC → IST | Day boundaries shift otherwise |
| Tidy | What is one visit | 30 minutes idle starts a new visit | Tools differ |
| Tidy | Leave out | Own team's visits, test campaigns | |
| Funnel | Steps, time window, count people/visits/events, strict order | 5 steps, 7 days, people, in order | Each changes conversion a lot |
| Attribution | Last / first / shared credit | Last click | Changes the "best channel" |
| Compare | Which groups; how sure | Page A vs B; 95% | A/B testing |
| Cohort | Group by signup week/month; "coming back" = visit or purchase | Week; any visit | |

### Customers leaving / subscriptions (`subscriptions_2026.xlsx`)
| Where | Choice | Default | Why |
|---|---|---|---|
| Clean | Blank cancel_date means | Still subscribed | The single most important choice |
| Clean | Copies | Exact rows only (returning customers have 2 rows on purpose) | |
| Clean | Blank fee | Look up from plan price | Better than middle value |
| Goal | Who counts as "left" | Cancelled | Could be inactivity or failed payment |
| Analyse | Churn rate formula | Left ÷ customers at start of month | Industry differs |
| Analyse | Leave out very new customers | Joined < 30 days ago | Too new to judge |
| Tidy | Leave out free trials, staff accounts | Yes | Trials never "leave" |
| Cohort | Group by join month / plan; "staying" = subscribed / revenue kept | Join month; subscribed | |
| Segments | Basis, number of groups | Activity + tenure + fee; auto (4) | |

### People / HR (`employees_2026.xlsx`)
| Where | Choice | Default | Why |
|---|---|---|---|
| Columns | Sensitive columns | Fairness checks only | Legal and ethical risk |
| Clean | Blank exit_date means | Still employed | |
| Clean | Salary mixed monthly/yearly | Convert monthly × 12 | Common export issue |
| Clean | Ratings on two scales | Convert to 1–5 | |
| Clean | Blank rating | Keep blank (new joiners not rated yet) | Filling would invent ratings |
| Clean | "Prefer not to say" | Its own group, not blank | It is an answer |
| Goal | Who counts as leaving | Resigned (voluntary) | Layoffs distort attrition |
| Analyse | Attrition formula | Leavers (12 months) ÷ average headcount | Standard HR formula |
| Analyse | Tenure bands | <1, 1–3, 3–5, 5+ years | |
| Analyse | Pay gap method | Same grade and department | The raw gap misleads |
| Analyse | Hide small groups | < 10 people | Privacy |
| Analyse | Period | Rolling 12 months | |

### Finance / expenses vs budget (`expenses_fy26.xlsx`)
| Where | Choice | Default | Why |
|---|---|---|---|
| Upload | Use the Budget sheet as target | Yes | |
| Clean | "-" means | Zero (accounting convention) | Not a blank |
| Clean | Copies | Same vendor + invoice no. + amount | Finds duplicate invoices |
| Clean | Blank amounts | Leave out and mark for review | **Never invent money** |
| Clean | Mostly empty PO column | Keep (needed for audit) | Overrides the 60% rule |
| Tidy | Credits sign, currency conversion rate, GST | Keep sign; monthly average rate; exclude GST | |
| Tidy | Leave out | Inter-company transfers | |
| Analyse | When a line is a problem | Off budget by > 5% **and** > ₹1L | Avoids noise |
| Analyse | Over budget is bad/good | Automatic by account type | Costs vs income |
| Analyse | Period | Year to date | |
| Analyse | Forecast method | Trend of last 6 months | |

### Survey / feedback (`csat_survey_q3.csv`)
| Where | Choice | Default | Why |
|---|---|---|---|
| Clean | Blank-looking values | "N/A" is blank; "Prefer not to say" is an answer; 0 on a 0–10 scale is a real score | |
| Clean | Copies | Same email, keep the latest | People resubmit |
| Tidy | Leave out | Too fast (< 60 s), same answer everywhere, staff emails | Low-quality answers |
| Tidy | Agree/disagree → numbers; reverse-worded questions; pick-many answers | 1–5; flip; split | |
| Analyse | NPS method | Standard (9–10 vs 0–6) | |
| Analyse | Agree questions summary | % who agree (top 2) | |
| Analyse | Weighting | None | Option when some cities over-answer |
| Analyse | Comments | Themes + feeling; send to AI with contact details removed | Privacy |

### Operations / support tickets (`support_tickets_oct.csv`)
| Where | Choice | Default | Why |
|---|---|---|---|
| Clean | csat 0 means | Not rated (blank), in this system | Context-specific |
| Clean | Copies | Same ticket_id, keep latest status | Exports contain updates |
| Clean | Blank resolved_at | Still open | |
| Tidy | Count time in | Business hours (Mon–Sat 9–6), skip holidays | Changes SLA a lot |
| Tidy | Leave out | Spam/test, merged tickets | |
| Analyse | SLA targets | P1 4h, P2 24h, P3 72h (editable) | |
| Analyse | Summarise time as | Median + slowest 10% | **Averages hide long waits** |
| Analyse | Reopened tickets | Count as not solved first time | |
| Analyse | Forecast | Next 2 weeks, daily | Staffing |

### Problem files
| File | What the app says | What still works |
|---|---|---|
| Password-protected Excel | How to remove the password, then upload again | Nothing until fixed |
| No date column | Trends, month-to-date and forecasts not possible | Describe, compare groups, 80/20 |
| Headers but no rows | "This file has no data rows" | Nothing |

## 4. Which analysis fits which use case

✓ recommended · ○ available · ✗ not possible with this data (reason shown in app)

| Analysis | Sales | Marketing | Leaving | HR | Finance | Survey | Ops |
|---|---|---|---|---|---|---|---|
| What happened | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Why it happened | ✓ | ✓ | ✓ | ✓ | ○ | ✓ | ✓ |
| Where people drop off (funnel) | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ |
| Which channel gets credit | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ |
| Do they come back / stay (cohort) | ○ | ○ | ✓ | ✓ | ✗ | ✗ | ✗ |
| Groups of similar customers | ○ | ○ | ✓ | ✗ | ✗ | ○ | ✗ |
| Actual vs target / budget | ○ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| What happens next (forecast) | ○ | ○ | ○ | ○ | ✓ | ✗ | ○ |
| The few that matter most | ○ | ○ | ○ | ○ | ✓ | ○ | ○ |
| Unusual days / spikes | ✓ | ✓ | ○ | ○ | ✓ | ○ | ✓ |
| Compare two groups (fair test) | ○ | ○ | ○ | ✓ (fair pay) | ○ | ✓ | ○ |
| What people wrote (comments) | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ○ |
| Time and service targets (SLA) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ |
| What-if | ✓ | ✓ | ✓ | ✓ | ○ | ○ | ✓ |
| What to do next | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

## 5. Lessons (what changed in the product because of this exercise)

1. **Blank does not always mean missing.** Exit date, cancel date and resolved date blanks mean "still active". Each pack
   asks what a blank means for its key date column.
2. **The same value means different things in different packs.** "-" is zero in accounts. 0 is a real score in a survey
   but "not rated" in a ticket system. "(direct)" is a channel, not a blank.
3. **What counts as a copy is business-specific.** Exact row (sales), same user + event within 2 s (web), same vendor +
   invoice + amount (finance), same email keep latest (survey), same ticket keep latest status (ops).
4. **Some defaults must refuse to guess.** Never fill money, ratings or answers with an "average".
5. **Metric definitions are the most important choices.** Revenue, churn, attrition, NPS, SLA and conversion each need
   a definition choice before analysis.
6. **Time rules differ.** Business hours (ops), financial year (finance), rolling 12 months (HR), month-to-date with
   same-days comparison (sales, marketing, ops), time zone conversion (web).
7. **Averages mislead for waiting times.** Ops defaults to median + slowest 10%.
8. **Analysis options appear only when that analysis is picked** (funnel window, attribution model, cohort basis, SLA targets).
9. **Every use case needs "Leave out these rows"** with different suggestions (tests, staff, trials, spam, inter-company).
10. **Privacy rules differ.** HR hides groups < 10 people; surveys strip contact details before AI reads comments.

## 6. What testing every pack in the browser taught us (prototype v3)

Automated walk-through of all 7 packs + 3 problem files, desktop and phone: 292 checks pass, 0 errors.

Choices shown per step (Simple / Expert), as measured:

| Pack | Clean | Tidy | Analyse | Analyses possible / not possible | Rows after cleaning (defaults) |
|---|---|---|---|---|---|
| Sales | 8 / 12 | 6 | 4 / 6 | 12 / 3 | 12,153 of 12,483 |
| Marketing | 6 / 7 | 5 | 6 / 9 | 12 / 3 | ~3.6 lakh of 4.1 lakh events |
| Leaving | 9 / 12 | 6 | 7 / 9 | 10 / 5 | 17,068 of 18,421 |
| HR | 11 / 14 | 6 | 6 / 7 | 9 / 6 | 2,148 of 2,354 |
| Finance | 9 / 12 | 9 | 4 / 7 | 9 / 6 | 9,728 of 9,877 |
| Survey | 6 / 7 | 7 | 6 / 8 | 9 / 6 | 5,527 of 6,210 |
| Operations | 9 / 12 | 7 | 5 / 7 | 10 / 5 | 25,048 of 26,400 |

Lessons added by the test:
11. **Unfinished months must not be drawn as a drop.** Charts of totals/counts project the current month from the days so far
    (dashed line, "projected"); rates are compared on the same days.
12. **Every headline count must follow the cleaning choices.** The survey and ops prototypes showed fixed counts that did not
    match the cleaned rows; fixed by computing them from the run.
13. **The main metric definition belongs on the goal step** for every pack (added for marketing, survey, operations).
14. **HR and Finance have the most choices** (11 cleaning choices in HR, 9 tidy choices in Finance). They need the clearest
    defaults and the Expert/Simple split most.
15. **CSV files skip the upload choices** (no sheets or title rows), so those packs start with fewer questions.
