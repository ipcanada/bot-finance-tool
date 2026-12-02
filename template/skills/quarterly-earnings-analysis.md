# Quarterly earnings analysis: preview, review, model update

Three modes. Pick from the request, or ask. Load `finance-market-data` first.

| Mode | When | Deliverable |
|---|---|---|
| A. Preview | before the print | 1-page preview |
| B. Results review | 0-72h after the print, or any 10-Q/10-K read | earnings update note (3-8 pages, 1-3 tables) |
| C. Model update | after B, or on guidance/macro change | estimate-change table + updated model/PT |

## Step 0 (always): confirm you have the LATEST quarter
Training data is stale. Write down today's date, then:
```bash
python3 $FIN earnings SYM --kind all           # last reported date + next date
python3 $FIN filings SYM --forms 10-Q,10-K,8-K --limit 8     # 40-F,6-K for foreign filers
```
The latest results must be within ~3 months of today; the 8-K (Item 2.02) press release date must match
the earnings date. If not, you have the wrong quarter: look again. Note fiscal vs calendar quarter labels.

## A. Earnings preview
1. Context: quarter, date and timing (pre-market/after close), prior-quarter guidance and commentary
   (prior 8-K Ex-99.1 and transcript if a key is available: `transcripts SYM --quarter YYYYQn`).
2. Consensus table: `fin.py estimates SYM` (revenue, EPS, # analysts, revision trend, 7/30/90-day EPS trend).
   Cross-check EPS consensus with Alpha Vantage if keyed. Always state source and date.
3. What to watch, ranked: revenue and EPS vs consensus, margins, FCF, guidance vs consensus, plus
   sector KPIs (SaaS: ARR, NRR, RPO; retail: comps, traffic, ticket; industrials: backlog, book-to-bill,
   price vs volume; banks: NIM, PCLs, CET1, loan/deposit growth, fee income; healthcare: volumes, pipeline).
4. Bull / base / bear table: revenue, EPS, key driver, what management would have to say, likely stock reaction.
   Calibrate with history: `earnings --kind surprises` and `prices` around past report dates (historic move size).
5. Catalyst checklist: the 3-5 items that will decide the reaction.
Output: one page with header (company, quarter, date), consensus table, ranked watch list, scenario table, catalysts.

## B. Results review (earnings update)
1. **Collect primary materials**: 8-K Ex-99.1 press release (`filings SYM --accession A --document <ex99 file>`),
   the 10-Q/10-K (`--grep` for "segment", "guidance|outlook", "non-GAAP", "risk factors", "subsequent event"),
   transcript if available, prior quarter's guidance.
2. **Reported vs estimates** (use the filing for actuals; `facts` gives as-filed XBRL with accession numbers):
   ```
                 Reported   Consensus (src, date)   Beat/(Miss)   Prior guide
   Revenue
   Gross margin                                      (bps)
   Op. income / EBITDA
   EPS (GAAP)
   EPS (adjusted)
   KPI 1..3
   ```
   Lead with the verdict: BEAT / INLINE / MISS, quantified ("revenue beat by $120M, 3%").
3. **Explain every material variance**: driver, one-time vs sustainable, company-specific vs industry.
4. Segment / geography / product mix; margin bridge (price, mix, cost, leverage); cash flow, capex, buybacks, share count.
5. **Guidance**: new vs prior vs consensus; raised/maintained/lowered/introduced; management's track
   record (sandbagger or over-promiser?); the assumptions behind it. No guidance → say so.
6. **Call themes**: tone, what analysts pushed on, surprises. Quote sparingly, with speaker and date.
7. **Thesis impact**: what changed in the investment case, and is this signal or noise?
8. **Filing review / red flags** (the "quarterly report audit" pass; flag, don't conclude):
   - Non-GAAP adjustments growing faster than GAAP earnings; new adjustment categories; recurring "one-time" items
   - Receivables (DSO) or inventory (DIO) rising faster than revenue; deferred revenue falling while revenue rises
   - Operating cash flow persistently below net income (accrual ratio); capitalized costs rising
   - Changes in revenue recognition, segment definitions, fiscal calendar, or reserves/estimates releases
   - Restatements, auditor change, late filing (NT 10-Q), material weakness (Item 4 / 9A), going-concern language
   - Related-party transactions, covenant headroom, off-balance-sheet commitments, subsequent events
   - Share count creep from stock comp; buybacks funded with debt
   Cite the page/section or XBRL accession for each flag.
9. **Headline** with a view: "Co Q3 FY26: Services beat, hardware miss; guide cut 2%, lowering estimates".

Report structure: summary box (verdict, reported vs est table, 3 takeaways) → results detail → KPIs &
guidance → thesis impact → red flags → estimates & valuation → sources (hyperlinked press release,
10-Q/10-K on EDGAR, transcript, consensus source with date).

## C. Model / estimate update
1. Trigger: earnings, guidance change, macro (rates, FX, commodities), event (M&A, restructuring).
2. Plug actuals: line item | prior estimate | actual | delta | note. Reconcile to reported figures first.
3. Revise forward estimates: old vs new for current FY and next FY (revenue, EBITDA, EPS) and the
   assumption changed for each (growth, margin, share count, tax rate) with the reason.
4. Valuation impact: DCF value, P/E (NTM EPS × target multiple), EV/EBITDA → price target prior vs updated
   (build per `valuation-models`). Estimates moving >5% usually move the target.
5. Compare revised estimates with consensus; state whether this is thesis-changing.
Output: estimate-change summary + updated workbook if the user supplied one (never overwrite their file:
save a new version).

## Rules
- Distinguish GAAP vs adjusted EPS every time; state currency and fiscal period.
- Quantify everything; no "strong quarter" without numbers.
- Every table and chart has a source line with document, date and link.
- Drafts for professional review; not investment advice. Never state a rating as a recommendation to trade.

---
Adapted from the `earnings-analysis` (including its workflow, report-structure and best-practices
references), `earnings-preview` and `model-update` skills and the `earnings-reviewer` agent in Anthropic's
financial-services repository (https://github.com/anthropics/financial-services), licensed under the
Apache License 2.0 (http://www.apache.org/licenses/LICENSE-2.0). Changes: merged into three modes, data
calls replaced with fin.py (Yahoo, Alpha Vantage, Finnhub, SEC EDGAR), page-count/DOCX formatting rules
condensed, filing red-flag checklist added.
