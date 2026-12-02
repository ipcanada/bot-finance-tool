# Valuation models (DCF, comps, LBO) as .xlsx files

Load `finance-market-data` for inputs and citations. Models are delivered as files built with Python
`openpyxl` (installed), recalculated with headless LibreOffice. If the user is working in a live Excel
session with a connector, follow the same rules there.

## Tools in this skill
```bash
python3 /home/box/finance-tools/xlsx/recalc.py model.xlsx 60    # recalculates via LibreOffice, scans for #REF!/#DIV/0!/... ; must return "success"
# in build scripts: sys.path.insert(0, "/home/box/finance-tools/xlsx"); from xlsx_style import inp, calc, link, output, section, header_row, box
```
Write models to `./out/<Company>_<Model>_<YYYY-MM-DD>.xlsx` and return the path. One model per file;
never overwrite a user's workbook (save a new version).

## Non-negotiable conventions
- **Formulas over hardcodes.** Every projection, margin, discount factor, PV, total and sensitivity cell is
  a live formula string (`ws["D20"] = "=D19*(1+$B$8)"`). Only raw historicals, assumption drivers and current
  market data are typed numbers. If you computed it in Python, it is wrong.
- **Font colours**: blue = hard-coded input, black = formula, green = link to another sheet, purple = link on
  the same sheet. **Fills**: dark blue `#1F4E79` section headers (white bold), light blue `#D9E1F2` column
  headers, grey `#F2F2F2` inputs, medium blue `#BDD7EE` key outputs. Nothing else unless the user's template says so.
- **Every blue input gets a cell comment as it is written**: `Source: <system/document>, <date>, <reference>, <URL>`
  (e.g. `Source: Form 10-K FY2025 filed 2025-10-31, accn 0000320193-25-000079, p.28`). No "TODO: source".
- **Plan the layout first**: fix every section's row positions, write labels and headers, then formulas.
- **Checks tab**: balance sheet balances, cash flow ties to cash, S&U balance, centre cells equal base case. TRUE/FALSE.
- Formats: `0.0%`, `0.0"x"`, `$#,##0` (units in headers, e.g. "Revenue ($mm)"), per-share `$#,##0.00`,
  negatives in parentheses, years as text.
- **Sensitivity tables**: odd dimensions (5×5 or 7×7); axes symmetric around the base case; centre cell equals
  the model's output and is highlighted; every cell a full formula (no Excel DATA TABLE, no linear approximation);
  values must differ and move in the expected direction.
- **Check in with the user section by section** (inputs → projections → FCF/debt → WACC/returns → bridge → sensitivities).
  An error found after the sensitivities exist means rebuilding everything downstream.
- Run `recalc.py` until `"status": "success"` with zero errors before delivery.

## DCF
1. **Inputs** (`fin.py quote`, `profile`, `financials --limit 5`, tie to `facts`/10-K): price, diluted shares,
   debt, cash, minorities, 3-5 years history, consensus (`estimates`) as a reference point.
2. **Historical analysis**: growth, gross/EBIT margin, D&A, capex, NWC as % of revenue, tax rate.
3. **Projections** (5 yrs standard; 7-10 high growth; 3 mature): revenue drivers; opex as % of **revenue**
   (not gross profit); Bear/Base/Bull blocks laid out horizontally with a scenario selector
   `=IF($B$6=1,bear,IF($B$6=2,base,bull))`.
4. **Unlevered FCF** = EBIT × (1 − t) + D&A − capex − ΔNWC.
5. **WACC** (own tab): cost of equity = risk-free (current 10-yr government yield, cited and dated; use GoC 10-yr
   for CAD names) + beta (`profile` beta, note source) × ERP (5.0-6.0%, state choice); after-tax cost of debt from
   interest expense/avg debt or bond yields; **market-value** weights. Typical: large stable 7-9%, growth 9-12%, high risk 12-15%.
6. **Discounting**: mid-year convention (periods 0.5, 1.5, ...).
7. **Terminal value**: perpetuity growth (preferred; g < WACC; 2.0-3.0% typical, never above long-run nominal GDP)
   and exit multiple cross-check (from comps). TV should be ~50-70% of EV; >75% means the answer is the terminal assumption.
8. **Bridge**: EV − net debt − minorities − prefs (+ non-operating assets) = equity value ÷ **diluted** shares =
   implied price vs current price → upside/downside.
9. **Sensitivities** at the bottom of the DCF sheet: WACC × terminal g; revenue growth × EBIT margin; beta × risk-free.
Common errors: book-value weights, terminal g ≥ WACC, wrong TV discount period, tax inconsistency across years,
margin expansion with no operational reason, forgetting the net-cash case (net debt negative adds to value).

## Trading comps
- Answer the question first: undervalued? (EV/Rev, EV/EBITDA, P/E) · most efficient? (margins, FCF) ·
  fastest growing? · best cash generator? Pick ~5 operating + ~5 valuation columns; more than 15 is noise.
- Industry-specific: SaaS (growth, gross margin, Rule of 40, EV/Rev); industrials (EBITDA margin, capex/rev,
  EV/EBITDA); banks/financials (P/E, P/B, ROE, efficiency ratio; no EBITDA); retail (comps, gross margin, inventory turns).
- Multiples reference the operating block cells (never re-enter the same raw number). Same period in numerator
  and denominator. Statistics: max, 75th, **median**, 25th, min.
- Sanity: gross > EBITDA > net margin; EV/EBITDA usually 8-25x; flag >10% source disagreement; revenue
  multiples for negative-EBITDA names. When in doubt, exclude the company.
- Notes block: data sources with dates, definitions (EV, LTM), exclusions and why.

## LBO
- Ask whether the user has a template; if so, use its structure exactly. Otherwise standard tabs:
  Assumptions · S&U · Operating model · Debt schedule · Returns · Sensitivities · Checks.
- S&U balances with sponsor equity as the plug. Entry EV = entry multiple × LTM EBITDA (cite).
- Debt schedule: tranches with priority; interest on **beginning** balance (avoids circularity); mandatory
  amortization then cash sweep in priority order; `MAX(0, …)` so balances never go negative.
- Returns: exit EV = exit multiple × exit-year EBITDA − net debt = exit equity; IRR on correctly signed cash flows
  (investment negative), MOIC = proceeds / investment.
- Sensitivities: IRR and MOIC vs entry × exit multiple, and vs leverage × EBITDA growth; centre = base.
- Verify: S&U and balance sheet balance; roll-forwards tie (beginning = prior ending); no negative balances; IRR within
  a plausible range (typical sponsor target 20-25%).

## Auditing an existing model
Open with openpyxl (formulas) and with `data_only=True` (values); list hardcodes inside calc ranges, cross-sheet
links, inconsistent formulas across a row, error cells (`recalc.py`), balance checks, and circular references.
Report findings by severity with cell addresses; do not "fix" the user's file without being asked.

---
Adapted from the `dcf-model`, `comps-analysis`, `lbo-model` and `xlsx-author` skills (financial-analysis
plugin) in Anthropic's financial-services repository (https://github.com/anthropics/financial-services),
licensed under the Apache License 2.0 (http://www.apache.org/licenses/LICENSE-2.0). Changes: merged and
condensed, CapIQ/FactSet/Daloopa sources replaced with fin.py and SEC EDGAR, Office JS specifics removed,
new `recalc.py` (the upstream skills reference one that is not in the repo) and `xlsx_style.py` helpers added.
