# Company research: tear sheet or initiation

Two sizes. Ask which if unclear. Load `finance-market-data` first.

| Size | Deliverable | Typical effort |
|---|---|---|
| **Tear sheet** | 1-2 page profile for one audience | one sitting |
| **Initiation** | research doc + Excel model + valuation + charts + report, built as separate tasks | several sessions |

## Shared rules
- Every number comes from fin.py output or a filing and carries source + as-of date. Never fill a gap
  from memory: write "N/A" or "Not disclosed".
- **Write data to files as you pull it** (`./work/<TICKER>/profile.json`, `financials.csv`, `segments.csv`,
  `valuation.csv`, `peers.csv`, `calculations.csv`). Build the document from the files, not from memory of the chat.
- Pull **4 fiscal years** of financials to show 3 with YoY growth on all of them.
- Label fiscal year end, currency, GAAP/IFRS, LTM vs FY vs NTM. Show forward (NTM) multiples when available.
- Segment % of total uses consolidated revenue as denominator (segments can exceed total due to eliminations).
- Management names/bios: only from the latest proxy (DEF 14A), 10-K Item 10, 40-F, or `profile` officers,
  cited and dated. Otherwise omit.
- Private companies: skip price, beta, consensus, trading comps; say "Private company" in the header;
  use what the user supplies (CIM, financials) and label it.

## A. Tear sheet

1. **Inputs**: company/ticker; audience (ask if not given); user-specified comps; page length.

   | Audience | Emphasis |
   |---|---|
   | Equity research | thesis-oriented overview, segment performance, consensus and beat/miss history, NTM multiples vs peers, catalysts |
   | IB / M&A | strategic positioning, segment detail, M&A history and precedent deals, transaction multiples, ownership |
   | Corp dev | product/capability fit, customers and partners, integration considerations, strategic fit analysis |
   | Sales / BD | plain-language business description, strategic priorities, conversation starters |

2. **Data plan** (write each result to file immediately):
   - `profile SYM` and `quote SYM --compare` → header, overview, market cap/EV
   - `financials SYM --statement all --limit 4` → financial summary; tie revenue/net income/EPS to `facts`
   - segments: grep the latest 10-K/40-F (`filings SYM --accession A --grep "segment"`)
   - `estimates SYM`, `earnings SYM` → consensus and surprise history
   - `peers SYM` (pruned) + `quote`/`profile` for each → 3-5 peer multiples
   - M&A activity: `search '"<Company>" acquisition' --forms 8-K` and the 10-K business/acquisitions note
   - `news SYM --days 30` → recent developments (verify material items in filings)
3. **Calculate in one pass** → `calculations.csv` (metric, value, formula, components): margins, YoY growth,
   FCF conversion, capex %, net debt, net debt/EBITDA, segment mix. Validate: margins recompute from raw
   values; segments sum to total within rounding (else drop the total row); % columns sum to ~100%;
   EV / revenue ≈ the stated multiple. Inconsistent after recompute → show N/A.
4. **Write for the audience**: rewrite the business description (never paste the vendor summary);
   differentiate earnings highlights by audience; synthesis sections (strategic fit, integration
   considerations, conversation starters) must connect data to a conclusion. Flag pending divestitures in
   segment tables with go-forward revenue.
5. Footer on every page: "Data: SEC EDGAR, Yahoo Finance[, Alpha Vantage, Finnhub] | Analysis: AI-generated draft | <date>"
   and "For informational purposes only. Not investment advice."

## B. Initiation (one task at a time; never run end-to-end without check-ins)

| Task | Prerequisite | Output |
|---|---|---|
| 1. Company research | ticker | `<Co>_Research_<date>.md`: history, business model, products, management (from filings), industry & TAM (cited), 5-10 competitors, 8-12 risks in 4 categories (business, financial, regulatory, market) |
| 2. Financial model | latest 10-K/40-F (`filings`), 3-5 yrs history | `<Co>_Model_<date>.xlsx`: revenue build (segment and geography), IS, BS, CF historical + 5-yr projections, bull/base/bear, DCF inputs tab. Build per `valuation-models` |
| 3. Valuation | Task 2 model | DCF + trading comps (+ precedents if relevant), football field, price target with weighting and upside vs current price |
| 4. Charts | Tasks 2-3 | PNG charts (matplotlib): price history, revenue/margin trend, segment mix, valuation vs peers, DCF sensitivity |
| 5. Report | Tasks 1-4 | report: rating-style summary box (clearly labelled a draft view), thesis (3 pillars), business, industry, financials, valuation, risks, appendix, sources |

Before each task, verify its inputs exist and open them; if missing, stop and say what is needed.
After each task, deliver only that task's file and a short summary; wait for the user before the next.
Do not shorten required sections to save time, and do not invent data to fill them.

## Quality checklist
- [ ] Latest filing used (check filing list date vs today)
- [ ] Every table/chart has a source line; filings hyperlinked to EDGAR
- [ ] Arithmetic validated (calculations.csv) and identical values across all outputs
- [ ] Peers pruned with rationale; trailing and forward multiples shown
- [ ] Marked as a draft for review; not investment advice

---
Adapted from the `initiating-coverage` skill (equity-research plugin) and the S&P Global partner-built
`tear-sheet` skill (with its audience references) in Anthropic's financial-services repository
(https://github.com/anthropics/financial-services), licensed under the Apache License 2.0
(http://www.apache.org/licenses/LICENSE-2.0). Changes: combined into two sizes, S&P Capital IQ/Kensho MCP
queries replaced with fin.py and SEC EDGAR, DOCX styling code and page-count mandates removed, condensed.
