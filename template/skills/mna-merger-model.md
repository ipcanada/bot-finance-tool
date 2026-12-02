# Merger model (accretion / dilution)

Load `finance-market-data` and `valuation-models` (Excel conventions, recalc). Output is an Excel
workbook + a one-page merger-consequences summary. Check in with the user after inputs, after S&U, and
after the pro forma EPS before building sensitivities.

## 1. Gather inputs (write them to an Inputs tab, blue, each with a source comment)

**Acquirer and target** (public: pull; private: ask the user):
| Input | fin.py | Tie-out |
|---|---|---|
| Share price, market cap | `quote SYM --compare` | as-of timestamp |
| Diluted shares | `profile SYM` (sharesOutstanding) | 10-Q cover page / `facts --concept WeightedAverageNumberOfDilutedSharesOutstanding`; add options/RSUs/converts (treasury method) |
| LTM & NTM EPS (GAAP and adjusted), net income | `financials --period quarterly`, `estimates` | 10-Q/10-K |
| Cash, debt | `financials --statement balance` | latest balance sheet in the filing |
| Pre-tax cost of debt, tax rate | interest expense / avg debt; effective/marginal tax from 10-K tax note | |
| EBITDA (for implied multiples) | `financials` | |

**Deal terms** (from the user, an announced 8-K/S-4/DEFM14A via `search`, or stated assumptions):
offer price or premium; % cash / % stock; new debt and rate; cash used from balance sheet; refinanced target
debt; run-rate cost and revenue synergies and phase-in (Year 1 often 25-50%); integration costs; transaction
and financing fees; close date; intangible allocation and amortization life.
For announced deals, pull the merger agreement exhibit (Ex-2.1) and the 8-K Item 1.01 text and cite them.

## 2. Purchase price analysis
| Item | Value |
|---|---|
| Offer price per share | |
| Premium to current / 30-day VWAP / 52-wk high (`prices`) | |
| Equity value (offer × target diluted shares) | |
| + Net debt assumed (+ minorities, prefs) | |
| Enterprise value | |
| Implied EV/EBITDA (LTM, NTM), implied P/E | |

Compare implied multiples to trading comps and precedents (`valuation-models`, `search` for precedent 8-Ks).

## 3. Sources & uses (must balance; one item is the plug)
| Sources | $ | Uses | $ |
|---|---|---|---|
| New debt | | Equity purchase price | |
| Cash on hand | | Refinance target debt | |
| New acquirer shares issued | | Transaction fees | |
| | | Financing fees | |
| **Total** | | **Total** | |

New shares issued = stock consideration / acquirer share price; exchange ratio = offer price × %stock / acquirer price.

## 4. Purchase price allocation
Equity purchase price − target book equity − write-ups (identified intangibles, PP&E) + deferred tax liability
on write-ups = goodwill. Intangible amortization (after tax) hits GAAP EPS; goodwill is not amortized
(impairment-tested). Show adjusted (cash) EPS excluding deal amortization as well.

## 5. Pro forma EPS, Years 1-3
| | Standalone | Pro forma | Accretion/(dilution) |
|---|---|---|---|
| Acquirer net income | | | |
| + Target net income | | | |
| + Synergies × (1 − t), phased | | | |
| − Integration costs × (1 − t) (show with and without) | | | |
| − Foregone interest on cash × (1 − t) | | | |
| − New debt interest × (1 − t) | | | |
| − New intangible amortization × (1 − t) | | | |
| + Interest saved on refinanced target debt × (1 − t) | | | |
| = Pro forma net income | | | |
| Pro forma diluted shares (acquirer + new issued) | | | |
| **Pro forma EPS** (GAAP and adjusted) | | | |
| **Accretion / (dilution) %** | | | |

Use the acquirer's marginal tax rate on all adjustments. Align fiscal years (calendarize if they differ).

## 6. Sensitivities (odd-sized grids, base case in the centre, every cell a formula)
- Year-1 accretion vs synergies (e.g. 0 / 25 / 50 / 75 / 100% of run-rate) × offer premium (5 steps around base).
- Accretion vs consideration mix (100% cash, 75/25, 50/50, 25/75, 100% stock) × Year 1/2/3.
- Optional: vs interest rate on new debt; vs acquirer share price.

## 7. Breakeven synergies
Pre-tax synergies needed for Year-1 EPS-neutral = (standalone EPS × pro forma shares − pro forma NI ex-synergies) / (1 − t).
Compare to announced/assumed synergies and to the target's cost base (synergies >10-15% of target opex need a story).

## 8. Output
Workbook tabs: Inputs · Purchase price · S&U · PPA · Pro forma IS · Accretion/dilution · Sensitivities ·
Breakeven · Checks (S&U balance, share count ties, centre cell = base). Run `recalc.py` to zero errors.
One-page summary: deal terms, implied multiples, S&U, accretion/dilution Y1-3 (GAAP and adjusted),
breakeven synergies, pro forma leverage (debt/EBITDA) and ownership split, key risks and what would
change the answer.

## Notes
- Stock deals: P/E arbitrage drives the answer (acquirer P/E > target P/E paid → accretive before synergies); say so.
- Accretion is not value creation: compare price paid vs DCF value of target + PV of synergies − costs.
- Show pro forma leverage and rating risk for debt-funded deals.
- Draft for professional review; not a fairness opinion or investment advice.

---
Adapted from the `merger-model` skill (investment-banking plugin) in Anthropic's financial-services
repository (https://github.com/anthropics/financial-services), licensed under the Apache License 2.0
(http://www.apache.org/licenses/LICENSE-2.0). Changes: data steps mapped to fin.py and SEC EDGAR, PPA,
refinancing and breakeven formula detail and check-ins added, condensed.
