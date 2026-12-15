# Macro dashboard: rates, curve, inflation, and what they mean for a sector

Load `finance-market-data` first (citation rules, stale and conflict flags, pre-export check). This skill needs fin.py 1.5.2 or newer (`python3 $FIN --version`; if older, tell the user and follow the version-check steps before relying on the fields below). If a field named here is missing, fin.py is older than 1.5.2 or the result is stale: rerun with `--no-cache`. Macro data is context, not a forecast. Give every series its own as-of date; keep fact, inference and opinion apart.

## Pull
```bash
FIN=/home/box/finance-tools/fin.py
python3 $FIN macro --preset us       # DGS3MO, DGS2, DGS10, DGS30, T10Y2Y, CPIAUCSL, FEDFUNDS, UNRATE (FRED) + 10y-2y slope
python3 $FIN macro --preset ca       # policy rate, 2y/5y/10y GoC yields, CPI (Bank of Canada Valet) + slope
python3 $FIN macro --preset curve    # US Treasury curve: 3m, 2y, 10y, 30y, 10y-2y
python3 $FIN macro --series DFII10,T10YIE,BAMLH0A0HYM2,CPILFESL,PCEPI,DEXCAUS,DCOILWTICO,MORTGAGE30US
```
No keys needed. Each series returns `source` (`fred` or `bank_of_canada`), `date`, `value`, `value_kind` (`level` or `index`), `changes` (1m, 3m, 12m) and, for CPI, core CPI (`CPILFESL`), PCE (`PCEPI`) and the Bank of Canada CPI (`V41690973`), `yoy_pct`. A blocked or unknown series is skipped with a note: report the gap, never fill it. Ids that worked in testing: `DFII10` (10-year real yield), `T10YIE` (10-year breakeven), `BAMLH0A0HYM2` (high-yield spread), `DEXCAUS` (CAD per USD; `FXUSDCAD` is mapped to it with a note), `DCOILWTICO` (WTI), `MORTGAGE30US`. Confirm any other FRED id returns data before promising it.

## Read the numbers correctly
- **Units.** For `value_kind: level` series (yields, rates, spreads, oil, FX) `changes` are plain differences: yields in percentage points (0.25 = 25 bps); oil and FX in their own units, so compute the percent yourself. For `index` series, `value` is the index level, **not inflation**: quote `yoy_pct` for year-over-year inflation, and `changes.1m` is the monthly percent change. Headline CPI, core CPI and PCE are different measures; name which one you quote.
- **Dates and release lags.** Treasury and GoC yields are daily with about a one-day lag; `T10Y2Y` can be dated a day after the yield series. `FEDFUNDS` is the monthly average effective rate, dated the first of the month, not the target range. CPI, PCE and unemployment are monthly and typically 2 to 8 weeks old at release (PCE lags CPI), so the latest print dated the first of last month is not an error. The Bank of Canada policy rate moves only at decisions. Quote each series with its own date; flag a daily series older than one trading day and a monthly series older than about 8 weeks.
- **Slope.** `yield_curve_slope` = 10-year minus 2-year, from the presets only (null for custom series). Compute 10-year minus 3-month yourself from `curve` when relevant. Say inverted (below 0), flat or steep and how the 3- and 12-month changes moved. Inversion has historically preceded recessions with long, variable lags: a pattern, not a rule.
- **Real vs nominal.** A rising nominal yield with falling breakeven is a rising real yield (`DFII10` shows it directly); that matters for long-duration equities.
- **Cross-border.** US and Canadian yields differ in currency and cycle. Say what a spread means (policy divergence, CAD pressure) before using one.

## Tie it to a sector call
Write each link as a hypothesis with direction, mechanism and what would falsify it, then test it on the sector's own filings (rate-sensitivity disclosures, margins, funding costs).
| Sector | Input | Mechanism to test |
|---|---|---|
| Banks | Curve slope, policy rate, credit spreads | NIM, deposit costs, credit losses; steeper helps NIM, a slowdown hurts credit |
| REITs, utilities | 10-year and real yield | Discount rate, refinancing cost (see **credit-stress-test**) |
| Homebuilders | Mortgage rate, 10-year | Affordability, orders |
| Long-duration growth | Real yield | Valuation duration |
| Consumer | CPI, unemployment | Real income, trade-down |
| Insurers | Yield level, spreads | Reinvestment yield |
| Energy, materials | Oil, USD, CAD | Prices and costs in local currency |
Relationships shift with the regime: say which regime you assume and why, give the counter-argument, and name one data point that contradicts your read.

## Output
A dashboard table (series, latest value, date, 1m/3m/12m or `yoy_pct`, source with `source_url` and retrieval time in the user's zone), a three-line read (policy stance, curve, inflation trend), the sector table, what would change the view, and the **bear case** against your read (macro calls are noisy and lagged). Save a file and report the path. Run the pre-export check before any chart, PDF or image. Draft for professional review, not investment advice.
