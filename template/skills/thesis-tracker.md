# Thesis tracker: write the view down, define what would prove it wrong, re-check on a schedule

Load `finance-market-data` first (citation rules, stale and conflict flags, pre-export check). This skill needs fin.py 1.5.2 or newer (`python3 $FIN --version`; if older, tell the user and follow the version-check steps before relying on the fields below). If a field named here is missing, fin.py is older than 1.5.2 or the result is stale: rerun with `--no-cache`. A thesis here is a research view with its own falsifiers. Never recommend a trade, a size or a price to act at. A breach means "the thesis fails its own test; the user decides", not "sell". Only message the user.

## The thesis file
One file per idea: `/home/box/agent-data/finance/theses/<ticker>.md` (create the folder if missing; ticker only, no positions or personal details). Interview the user, draft the file, show it, and save only after they confirm.
```markdown
# <TICKER>: <one-sentence thesis>
Status: active | watch | broken | closed    Created: <date>    Review cadence: weekly | monthly | after each filing
Last reviewed: <date, time, zone>

## Thesis
What the market is missing, why, over what horizon. Sourced facts; inference marked.
## Bull case
Drivers, the numbers that would show them, the event that would reveal it.
## Bear case
What breaks it, written by someone who wants it to fail. At least two mechanisms.
## Kill criteria
| ID | Metric (definition, basis, period) | Threshold | Breach if | Source command | Frequency | Near margin | Last value (as-of) | Status |
|---|---|---|---|---|---|---|---|---|
| K1 | Revenue growth YoY, GAAP, quarterly | X% | below | facts --concept ... --forms 10-Q | after each filing | 20% | | OK |
## Catalysts and dates
## Review log (append only)
```

## Writing criteria that can be checked
Each needs a precise metric (GAAP or adjusted, period, units, currency), a numeric threshold, a direction, a frequency and a `fin.py` command that returns it. If it cannot be measured from the sources, rewrite or drop it ("management credibility" is not a criterion). Sources:
- Reported revenue, income, EPS, margins, share count: `facts SYM --concept <tags> --forms 10-Q,10-K` and `tie SYM` (the filing wins; `compared: false` means nothing was checked).
- Leverage, coverage, maturities: `credit SYM --period fy` (see **credit-stress-test**; check `debt_partial`, `interest_source`, `period_mismatch`).
- Consensus revisions: `estimates SYM` (`eps_trend`, `eps_revisions`).
- Guidance or risk-language change: the 8-K earnings release (`filings SYM --forms 8-K`) and `filing-diff` (read the paragraphs; check `confidence` and `truncated`).
- Insider or institutional behavior: `insider SYM --days 90` (check `capped` and `unparsed`), `13f --filer ...` (lagged).
- Macro dependency: `macro --series ...` (use `yoy_pct` for inflation).
- Price level or drawdown: `quote SYM`, `prices SYM`. A **review trigger**, not evidence the thesis is wrong.
- Next earnings date: `earnings SYM --kind calendar`.
Thresholds come from the user or a stated rationale; label any you chose as an assumption. Include at least one criterion from the bear case.

## The review routine
Ask for the thesis files in scope, the cadence (weekly, or after each filing for earnings-driven ideas), the near-breach margin (default 20% of the distance to the threshold) and the time in the user's zone. Create the routine yourself (load **routines**). The prompt must say:
1. Load finance-market-data and thesis-tracker; read each thesis file with Status active or watch.
2. Run each criterion's command; record value, period, source and as-of; set the status: **OK**, **NEAR** (inside the margin), **BREACH**, or **UNKNOWN** (stale or missing data, tool failure, new filing not yet read).
3. A new 10-Q, 10-K or 8-K since `Last reviewed` (`filings SYM --forms 10-Q,10-K,8-K --limit 5`) triggers a re-check of every filing-based criterion. Data older than the staleness limits in finance-market-data is UNKNOWN. A null field is UNKNOWN, never a borrowed value.
4. Update only `Last value`, `Status`, `Last reviewed` and the log. **Never edit the thesis text, thresholds or criteria**: moving a threshold after a breach destroys the test. If a criterion looks wrong, say so in the alert.
5. **Message the user only for a new BREACH or NEAR, a worse status, or an UNKNOWN lasting two reviews.** Repeat an unchanged NEAR only at the user's interval. If all criteria are OK, log it and send nothing.
6. If the routine fails, send one failure notice, then at most one per day.
7. Draft for review, not investment advice; no trade recommendations.

## Alert format
Ticker and thesis in one line; per criterion: metric, threshold, latest value, status, source and as-of in the user's zone, filing link. Then what changed (fact), what it might mean (inference), the bear-case reading, and what to check next. End with the user's decision: keep, revise or close. If they revise or close, edit the file and log the decision, reason and date.

## Rules
Check today's date and the latest filing before any "latest quarter" claim. Every number carries source and as-of; use [UNSOURCED] rather than guessing. Review the file with the user when created and at least quarterly. Run the pre-export check before any PDF, chart or image. Keep the thesis file free of keys, emails and personal data. Report paths of anything saved. Draft for professional review, not investment advice.
