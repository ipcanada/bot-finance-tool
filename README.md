# bot-finance-tool

Data tools for a Grok Bot finance research analyst template. `fin.py` is a market-data CLI that prints JSON from SEC EDGAR, Yahoo Finance, Google Finance, Alpha Vantage, Finnhub, SEDAR+ (Canadian issuers that do not file with the SEC), FRED, and the Bank of Canada Valet API. `xlsx/` holds small helpers for spreadsheet models.

## Install

```bash
git clone https://github.com/ipcanada/bot-finance-tool /home/box/finance-tools
cd /home/box/finance-tools
pip install --user yfinance requests
# optional, only for charts: pip install --user matplotlib
export SEC_USER_AGENT="Jane Analyst jane@example.com"   # SEC requires a name and contact email
# optional free-tier keys:
# export ALPHAVANTAGE_API_KEY=...
# export FINNHUB_API_KEY=...
python3 fin.py doctor
python3 fin.py --version
```

SEDAR+ uses the same `requests` install. Do not add a headless browser for it. On 2026-11-26 the public site answered both `requests` and stock headless Chrome with a Radware block page that loads hCaptcha. This tool stops there and does not try to solve or bypass the check.

## Disclaimer

Output is not investment advice. The data sources are unofficial interfaces or free tiers. Quotes, filing extracts, and estimates can be delayed, incomplete, rate-limited, or wrong. Check primary documents before you rely on a figure.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

---

# fin.py — market-data CLI for finance research

One Python file, JSON out, no paid data. Built for an agent that does sector research,
quarterly-report analysis and M&A work.

## Sources (and only these)

| Source | Key | What it is good for | Limits |
|---|---|---|---|
| Yahoo Finance (`yfinance`) | none | quotes, profile, statements, earnings dates/surprises, consensus, news, price history, US + TSX | unofficial API; can break or throttle; data normalized |
| Google Finance (public quote page) | none | second-opinion quote + key stats (mkt cap, P/E, EPS, div) | no official API; HTML scrape; delayed; layout changes break it; quote only |
| Alpha Vantage | `ALPHAVANTAGE_API_KEY` | statements, EPS history, estimates, news sentiment, **earnings-call transcripts** | free tier 25 req/day; TSX via `.TRT` suffix (auto-mapped) |
| Finnhub | `FINNHUB_API_KEY` | peers, company news, EPS surprises, as-reported financials, recommendation trends | free tier 60/min, US-centric; transcripts, estimates, candles are premium |
| SEC EDGAR | none (set `SEC_USER_AGENT="Name email"`) | filing lists, filing/exhibit text, as-filed XBRL facts, full-text search | US registrants + foreign filers (40-F/20-F/6-K); 10 req/s fair-access |
| SEDAR+ (public website) | none | recent filings for a Canadian issuer that is not an SEC registrant: interim and annual financial statements, MD&A, annual information form, news releases, material change reports; one document download when you already have a `sedarplus.ca` URL | no public API; terms prohibit robots, scraping, automated search, and databases; one request per lookup, at least 5 seconds apart; a captcha or layout change fails the command. See below |
| FRED (public CSV) | none | US yields, policy rate, CPI, unemployment: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=SERIES` | no API key; a 403, 406, or block page stops that series |
| Bank of Canada Valet | none | policy rate, Government of Canada benchmark yields, CPI: `https://www.bankofcanada.ca/valet/` | no API key; a 403, 406, or block page stops that series |

Interlisted Canadian issuers (RY, TD, SHOP, BN, ...) still resolve from `RY.TO` to the US ticker on EDGAR, with a note to confirm the issuer. `filings` calls SEDAR+ only when that EDGAR lookup has no CIK: a `.TO` / `.V` / `.NE` / `.CN` ticker such as `CSU.TO` or `DOL.TO`, or a company name. A base ticker that belongs to a different SEC registrant (for example `NA.TO` matching Nano Labs, or `L.TO` matching Loews) stays on EDGAR with the confirmation note. Pass `--source sedarplus` to force the Canadian site.

## SEDAR+

SEDAR+ (https://www.sedarplus.ca/) is the CSA's public filing site. It has no documented filing API. The Alberta Securities Commission terms (https://systems.securities-administrators.ca/terms-of-use/, updated 28 April 2023) say you may use limited unaltered extracts for research, and they prohibit:

- robots, spiders, or other automatic access, scraping, or copying
- automated searches and repeated requests that burden the site
- building a database, or a product that redistributes the filings

`fin.py` is a single-issuer lookup, not a crawler. Each `sedar` or fall-through `filings` call sends one GET, names itself (`fin.py/<version>` plus your `SEC_USER_AGENT` contact when that looks like an email), and waits at least 5 seconds after the previous SEDAR+ request in this cache directory. It does not impersonate a browser, solve a captcha, reuse a challenge cookie, or try alternate endpoints when the first response is a block page.

If the site returns HTTP 401/403/429/503, a Radware/`rdwr` block, or an hCaptcha / "verifying your browser" page, the command exits 2 with `attempts[].status` of `skipped` and a message that starts with `SEDAR+ blocked this request`. No issuer search is submitted in that case. If a 200 page is not a filing list this client knows how to read, the attempt is `empty` and the message says the layout changed. Treat either as a hard stop and use the site in a browser.

Document download is `fin.py sedar CSU.TO --document 'https://www.sedarplus.ca/...' --save filing.pdf`. The URL has to be on `sedarplus.ca`. The bytes are whatever the site returned. They are not an official certified copy. A block page is not saved.

`./selftest.sh` runs an offline check of that block detection, then live `sedar` calls for `CSU.TO` and `DOL.TO`. Those live calls print `SKIP` when the site is blocked, captcha-gated, or unreachable, so a WAF does not fail the smoke test.

## Install

```bash
pip install --user yfinance requests      # add --break-system-packages on Debian/Ubuntu if pip refuses
# optional, only for `chart income-sankey`:
# pip install --user matplotlib            # Pillow comes with it; SVG logos also need cairosvg
export SEC_USER_AGENT="Jane Analyst jane@example.com"   # SEC requires a real contact
export ALPHAVANTAGE_API_KEY=...   # optional, free at alphavantage.co/support/#api-key
export FINNHUB_API_KEY=...        # optional, free at finnhub.io/register
python3 fin.py doctor             # shows what is configured, including the SEDAR+ terms and interval
python3 fin.py --version
./selftest.sh                     # smoke test on AAPL and RY.TO, plus a SEDAR+ check that skips if the site blocks
```

## Commands

Tickers are Yahoo-style: `AAPL`, `BRK-B`, `RY.TO`, `SHOP.TO`, `XYZ.V`. EDGAR commands also accept a CIK.
`--source a,b` restricts/forces the source order on any multi-source command.

| Command | Fallback order | Example |
|---|---|---|
| `quote` | yahoo → google → finnhub → alphavantage | `fin.py quote RY.TO --compare` (cross-checks, flags >1% gaps) |
| `profile` | yahoo → finnhub → alphavantage | `fin.py profile AAPL` |
| `financials` | yahoo → alphavantage → finnhub (as-reported) | `fin.py financials AAPL --statement income --period quarterly --limit 8` |
| `facts` | sec_edgar (XBRL as filed, with accession numbers, filing link, and `by_period`) | `fin.py facts AAPL --concept RevenueFromContractWithCustomerExcludingAssessedTax,NetIncomeLoss --forms 10-Q` |
| `tie` | sec_edgar companyfacts, then Yahoo `financials` for the same period | `fin.py tie AAPL --period latest` |
| `insider` | sec_edgar Form 4 XML | `fin.py insider AAPL --days 90` |
| `13f` | sec_edgar 13F-HR for `--filer`, else Yahoo holders plus a CUSIP mention when one is known | `fin.py 13f --filer 0001067983 --quarters 2` |
| `macro` | FRED, or Bank of Canada Valet for `V` series and `--preset ca` | `fin.py macro --preset us` |
| `filing-diff` | sec_edgar HTML of two filings of the same form | `fin.py filing-diff AAPL --form 10-Q --section risk --vs yoy` |
| `credit` | sec_edgar XBRL | `fin.py credit AAPL --rate-shock 100` |
| `watchlist scan` | Yahoo prices and estimates, then EDGAR filings | `fin.py watchlist scan AAPL,MSFT --since 7d --move-pct 5` |
| `cache` | local files under `FIN_CACHE_DIR` (default `~/.cache/fin-py`) | `fin.py cache stats` |
| `earnings` | yahoo → finnhub → alphavantage | `fin.py earnings RY.TO --kind surprises` (`history`/`calendar`/`all`) |
| `estimates` | yahoo → alphavantage → finnhub | `fin.py estimates AAPL` (EPS/revenue consensus, revisions, price targets) |
| `peers` | finnhub → yahoo (industry constituents, needs pruning) | `fin.py peers AAPL --limit 15` |
| `holders` | yahoo → finnhub (premium) | `fin.py holders AAPL --limit 10` |
| `news` | yahoo → finnhub → alphavantage | `fin.py news AAPL --days 7` |
| `prices` | yahoo → alphavantage → finnhub | `fin.py prices RY.TO --period 5y --interval 1wk` |
| `filings` | sec_edgar, then sedarplus if there is no CIK | `fin.py filings AAPL --forms 10-K,10-Q,8-K --limit 10` |
| `filings` (TSX-only) | sedarplus after EDGAR misses | `fin.py filings CSU.TO --limit 10` or `fin.py filings "Constellation Software"` |
| `filings --accession` | sec_edgar | `fin.py filings AAPL --accession 0000320193-26-000020 --grep "total net sales"` / `--save q.txt` / `--document ex99-1.htm` |
| `sedar` | sedarplus | `fin.py sedar DOL.TO --forms "annual information form,MD&A" --limit 10` |
| `sedar --document` | sedarplus | `fin.py sedar DOL.TO --document 'https://www.sedarplus.ca/...' --save filing.pdf` |
| `search` | sec_edgar full-text | `fin.py search '"agreement and plan of merger"' --forms 8-K --start 2026-01-01` |
| `transcripts` | alphavantage → finnhub (premium). With no `--quarter`, the latest Yahoo earnings date that has a reported EPS, then the one before it if that transcript is empty | `fin.py transcripts AAPL` or `fin.py transcripts IBM --quarter 2024Q1 --grep guidance` |
| `constituents` | registry order: Wikipedia table, then fallback (Slickcharts, SPDR XLSX, iShares Canada CSV), then a user file | `fin.py constituents tsx60` |
| `earnings-calendar` | Finnhub calendar if `FINNHUB_API_KEY` is set, else Yahoo screener (US/CA), then per-ticker Yahoo dates for names the bulk pass missed | `fin.py earnings-calendar --index sp500 --from 2026-12-01 --to 2026-12-04` |
| `chart income-sankey` | a CSV/JSON spec, or `financials` when `--from` is set | `fin.py chart income-sankey --spec examples/spacex-q3-2026-income-sankey.json --out chart.png` |
| `doctor` | local, plus one FRED CSV request and one Bank of Canada request | key/UA status, cache directory, FRED and Bank of Canada reachability, charting |

Useful XBRL concepts: `Revenues`, `RevenueFromContractWithCustomerExcludingAssessedTax`,
`NetIncomeLoss`, `EarningsPerShareDiluted`, `OperatingIncomeLoss`, `CashAndCashEquivalentsAtCarryingValue`,
`LongTermDebt`, `WeightedAverageNumberOfDilutedSharesOutstanding`; IFRS filers (`ifrs-full`):
`Revenue`, `ProfitLoss`, `ProfitLossAttributableToOwnersOfParent`, `DilutedEarningsLossPerShare`.
Run `fin.py facts TICKER` with no `--concept` to list everything a company reports.

## Tie-out, filings, credit, macro, and the cache

`facts --concept` repeats a concept once per as-filed period. Each value includes `form`, `accn`, `filed`, `fy`, `fp`, and `filing_url`. `by_period` groups those rows by period end.

`tie AAPL --period FY2025` (or `latest`, or `Q3-2026`) reads revenue, net income, diluted EPS, and diluted shares from companyfacts and compares them with Yahoo for that period. `gap_pct` is the absolute difference divided by the filing value. `flag` is true when that gap is over 2%. The filing value wins.

`insider AAPL --days 90` parses Form 4 XML: insider name, role, date, transaction code, shares, price, value, holdings after, and a link. The summary separates open-market P and S dollars and counts from grants (A, G) and exercises (M, X).

`13f --filer 0001067983 --quarters 2` lists top positions from the latest 13F-HR information tables and the change versus the prior table. Values are whole dollars when the filing date is on or after 2023-01-03, and thousands of dollars before that. The filer name comes from the EDGAR submission. `13f AAPL` is Yahoo's top-holder list, not a 13F aggregation. A CUSIP search runs only when Yahoo already has a CUSIP. 13F-HR lags the quarter by up to 45 days and omits small and confidential positions.

`macro --preset us` returns DGS3MO, DGS2, DGS10, DGS30, T10Y2Y, CPIAUCSL, FEDFUNDS, and UNRATE, each with the latest value and 1-month, 3-month, and 12-month changes, plus the 10-year minus 2-year slope. CPI changes are year-over-year percent; yields are level changes. `--preset ca` uses Bank of Canada series V39079 (policy rate), BD.CDN.2YR.DQ.YLD, BD.CDN.5YR.DQ.YLD, BD.CDN.10YR.DQ.YLD (benchmark bonds), and V41690973 (CPI). `--preset curve` is the US Treasury curve. `--series DGS10,V39079` fetches a custom list.

`filing-diff AAPL --form 10-Q --vs yoy --section all` compares the latest filing with the same fiscal quarter a year earlier (`--vs prior` uses the immediately previous filing of that form). It looks for Item 1A, MD&A (Item 7 on a 10-K, Item 2 on a 10-Q), the accounting-policies note, and the segment note. Table-of-contents lines are skipped. Each section stops at the next item or note heading and carries `confidence`. `found` is false when the text looks like a different section. `--limit` (default 30) caps the paragraph lists; `truncated` is true when the counts are larger. Both accession links are included. A missing section is named in `notes` and the command continues.

`credit AAPL --period fy` returns one fiscal period (latest year, or `--period ttm` for four reported quarters). Total debt includes commercial paper and short-term borrowings. Lease liabilities are separate, and `total_debt_incl_leases` adds them. Cash includes current marketable securities; non-current securities are their own line. Each line has its period end. A concept that is missing for that period is null, and `period_mismatch` lists any line from a different end. `--rate-shock 100,200,300` reprices `--floating-share` of total debt, or the filing's variable-rate share when one is tagged, otherwise only principal due in the next twelve months. The note states which. A bank or insurer (SIC 6000-6799, or no EBIT concept) gets deposits, assets, equity, loans, net interest income, credit-loss provisions, and CET1 when tagged, including IFRS tags for 40-F filers, instead of industrial coverage. `net_leverage` is null when `debt_partial` is true.

`watchlist scan AAPL,MSFT --since 7d --move-pct 5` returns one row per ticker: the price move, new 8-K (with item numbers), 10-Q, 10-K, and 13D/13G filings under both the current `SCHEDULE 13D`/`SCHEDULE 13G` names and the older `SC 13D`/`SC 13G` names, a Form 4 count, consensus fields when Yahoo has them, `estimate_change` (current and next quarter, this year and next year, for EPS and revenue; baseline is the Yahoo 30/7/90-day trend when present, otherwise the previous scan, and the row says which), and the next earnings date. An unknown ticker is an error row. `--filings-cap` (default 60) flags the row when that many EDGAR filings were read. `flagged` lists tickers whose move is at least `--move-pct` or that have one of those filings. `--file tickers.txt` reads one symbol per line.

Responses are cached under `~/.cache/fin-py` (`FIN_CACHE_DIR` overrides it), keyed by command, arguments, and source, and they store `retrieved_at_utc`. Default lifetimes are 15 minutes for quotes and watchlist scans, 24 hours for financials, facts, tie, and credit, 1 hour for filings, insider, and filing-diff, and 6 hours for macro and 13F. `--no-cache` skips the cache. `--max-age SECONDS` overrides the lifetime. Every JSON object includes `cache` with `hit`, `as_of_utc`, and `age_seconds`. A quote older than one trading day also sets `stale` to true. `fin.py cache stats` and `fin.py cache clear` manage that store. `doctor` prints the cache directory and whether FRED and the Bank of Canada answered. The response cache is stored under the fin.py version, and a new version drops the previous version's cached responses on its first run. `insider --max-filings` raises the Form 4 parse cap. `credit --interest-expense` supplies a figure when the filing does not tag one. `watchlist scan --estimate-threshold` flags a consensus move against the previous dated snapshot. CPI, core CPI (`CPILFESL`), PCE, and the Bank of Canada CPI keep the index in `value` and put the percent change in `yoy_pct`. Each series names `source` as `fred` or `bank_of_canada`. `FXUSDCAD` is read as the FRED series `DEXCAUS`. Cache files are written with a temporary file and rename. `tie` sets `compared` to false and `flag` to null when Yahoo or EDGAR has no value. `insider` lists unparsed accessions, counts code F apart from open-market sales, and sets `rule_10b5_1` from `aff10b5One` or a footnote.

## Tests

Offline tests replay recorded JSON under `tests/fixtures/finnhub` and `tests/fixtures/alphavantage`. They do not use the network and do not contain API keys.

```bash
python3 -m unittest discover -s tests
```

`tests/record_fixtures.py` refreshes those files. It reads `FINNHUB_API_KEY` and `ALPHAVANTAGE_API_KEY` from the environment only, and strips the token parameter, the apikey parameter, and the X-Finnhub-Token header before writing.

Live vendor calls are skipped unless `FIN_LIVE_TESTS=1` and the same environment variables are set. Keys are redacted from `source_url` and from attempt messages. To run that job, add the two names as repository secrets in GitHub settings (Settings, Secrets and variables, Actions). This repo does not create those secrets. The live workflow is manual and does not run on pull requests from forks.

## Index constituents and the earnings calendar

`constituents` and `earnings-calendar` read an index registry. The default path is `/home/box/agent-data/finance/index-registry.json`. Override it with `--registry PATH` or `FIN_INDEX_REGISTRY`. That file stays out of this repo. `examples/index-registry.example.json` is a fixture: the seed list plus the SPDR and iShares Canada holdings URLs checked on 2026-11-28. Ids and short names both work (`sp-500` / `sp500`, `sp-tsx-60` / `tsx60`, `nasdaq-100`).

Source order for `constituents` is the registry `constituents_source`, then each `fallback_source` (one object or a list), then `--file` or `--source file:PATH`. Wikipedia tables are fetched as the article HTML (a descriptive User-Agent, at most one request a second). robots.txt allows those article pages; this client does not call the MediaWiki API. Slickcharts is the HTML table for the Nasdaq-100, Dow, and S&P 500. SPDR daily holdings workbooks (DIA, SPY, MDY) need `openpyxl`, imported only when that source runs. iShares Canada CSV holdings are XIU for the TSX 60 and XIC for the TSX Composite. A user file may be CSV, JSON, or one ticker per line.

Symbols are mapped to Yahoo tickers with the registry suffix (`.` in a class share becomes `-`, so `BBD.B` with `.TO` is `BBD-B.TO`, and `BRK.B` is `BRK-B`). A per-row suffix uses an exchange prefix or a Main listing value only when that venue maps to one Yahoo suffix. `Euronext` without a city, `KRX`, and a local code that contains a space stay in `unmapped`. Nothing is guessed. Results are cached under `FIN_CACHE_DIR/constituents` (default `~/.cache/fin-py/constituents`) for 30 days, 7 days for `nasdaq-100` and `stoxx-europe-600`. `--refresh` fetches again. `--source` and `--file` do not read or replace that default cache. `--top N` keeps the N largest weights, or asks Yahoo for market cap when the list has no weights.

`earnings-calendar --from YYYY-MM-DD --to YYYY-MM-DD` takes `--index`, or `--tickers` / `--symbols-file` instead of an index, or `--region us,ca` for the screener alone. The bulk pass calls Finnhub `calendar/earnings` when `FINNHUB_API_KEY` is set. Otherwise it pages the Yahoo earnings screener through `yfinance.Calendars` (yfinance 1.8 or newer): the public method for `us`, and `Calendars._get_data` with a region for `ca`. Yahoo's end bound is midnight at the start of `--to`, so the request runs through the next date and the rows are filtered back to the requested dates. Rows are intersected with the constituents. Names the bulk pass missed, and every mapped name on a non-US/CA index, get one `yfinance` earnings-date lookup (at most 4 workers, one retry if Yahoo throttles). The Nasdaq.com API is not called. JSON rows have `date`, `ticker`, `company`, `timing` (`BMO`, `AMC`, `intraday`, or `unknown`), `eps_estimate`, `source`, and `asof`. `counts` includes `found`, `no_date`, and `unmapped`. `--csv` and `--md` write the same rows beside the JSON. Yahoo dates are marked `projected`.

On HTTP 401, 403, 406, or 429, or on a captcha / browser-check page, that source stops. The attempt is `skipped` and the message starts with `blocked`. There is no second request, no alternate User-Agent, and no browser. Exit code is 2 when no source answered.

## Charts

`chart income-sankey` draws an income statement as a left-to-right flow: segments into revenue, revenue into gross profit and cost of revenue, gross profit into operating profit and operating expenses, operating expenses into R&D / SG&A / other, and operating profit plus other income and tax into net profit. It reads a spec file. It does not contain any company's figures.

```bash
pip install --user matplotlib          # optional; other fin.py commands do not need it
# SVG logos also need: pip install --user cairosvg
python3 fin.py chart income-sankey \
  --spec examples/spacex-q3-2026-income-sankey.json \
  --byline "Gordon Gekko" \
  --byline-icon /path/to/icon.png \
  --logo /path/to/logo.svg \
  --logo-width 320 \
  --revenue-color auto \
  --out chart.png \
  --svg chart.svg
```

The spec is JSON or CSV. JSON is the shape in `examples/spacex-q3-2026-income-sankey.json`: `segments`, `revenue`, `cost_of_revenue`, `gross_profit`, `operating_expenses.children`, `operating_profit`, `bridges` (other income, tax benefit or expense), `net_profit`, plus `title`, `byline`, `byline_color`, `footer`, `currency`, and `unit` (`millions` by default). Each line has `label`, `value`, optional `prior`, optional `yy` (omit to compute, `null` to hide), and optional `note`. Values are signed: positive profit and positive bridge amounts flow in; a negative operating profit or net profit is a loss. Expense lines (`cost_of_revenue`, operating expenses and their children) are positive magnitudes. CSV uses a `section` column (`segment`, `revenue`, `opex_child`, `bridge`, `footer`, …). The same SpaceX quarter is also in `examples/spacex-q3-2026-income-sankey.csv`.

Y/Y and margin annotations are computed from `value` and `prior` unless the spec sets them. A prior that is missing, zero, or negative does not produce a growth rate. Losses are drawn in red; the chart does not invent a ribbon through a negative remainder.

`--title`, `--byline`, `--byline-icon`, `--byline-color`, `--logo`, `--logo-width`, `--revenue-color`, `--footer` (repeatable), `--width`, `--height`, and `--dpi` override the spec. The logo keeps its aspect ratio and its own colors: the file is drawn as supplied, with no recoloring. Its right edge lines up with the right-most chart ink and it is centered on the title. The byline sits about 23px under the title. Pass your own icon and logo paths; this repo does not ship company marks. Open Sans is bundled under `fonts/` with its SIL Open Font License (`fonts/OFL.txt`). If those files are missing, the chart uses DejaVu Sans.

`--revenue-color auto` (the default when a logo is given) sets the revenue node, the segment node bars, the revenue label, the segment labels, and the segment-to-revenue ribbons. The ribbons use that color at 42% opacity so the hue reads on `#ECECEC`. A negative segment stays red. The detector's main color is the most common opaque pixel, ignoring transparency and pixels near the `#ECECEC` background. When that main color is near-black (OKLab L under 0.25 and chroma under 0.06), a chromatic accent is used instead if it covers at least 2% of the opaque ink and is clearly a different color. White or near-white ink (OKLab L at least 0.90 and chroma under 0.06), and any lighter-than-background color with contrast under 3:1, falls back to navy `#14213D`. A dark color under that contrast is nudged darker. A result within CIEDE2000 18 of the cost red `#D9534F` or the profit green `#2E9E5B` is shifted away, preferring a darker shade of the same hue. `--revenue-color '#112233'` or a spec `revenue_color` field uses that hex as-is. The JSON `revenue_color` object has `detected`, `final`, `source` (`logo`, `logo_accent`, `navy`, `shifted`, or `explicit`), `main`, and `accent`. The title and the footer are not recolored.

`--from AAPL --period quarterly` builds a draft spec from the `financials` command and renders it. `--spec-out draft.json` writes that spec. `--no-render` writes the spec and skips matplotlib. The draft is labeled as needing review. Its footer keeps the source name, the source URL, the retrieval time, and the note that aggregator statements are normalized and can differ from as-filed figures. Segment disclosure is not in those statements, so a draft has no segments until you add them.

If matplotlib is missing, the command still prints JSON and exits 2. The message tells you to `pip install matplotlib`. `fin.py doctor` reports matplotlib, Pillow, cairosvg, and the font under `charting`.

![SpaceX Q3 2026 income-statement Sankey, rendered from the example spec without a logo or byline icon](examples/spacex-q3-2026-income-sankey.png)

## Output contract

```json
{"command": "quote", "symbol": "AAPL", "ok": true, "source": "yahoo",
 "source_url": "https://finance.yahoo.com/quote/AAPL", "retrieved_at_utc": "2026-11-26T02:08:56+00:00",
 "data": {...}, "attempts": [{"source": "yahoo", "status": "ok"}], "notes": []}
```

- `attempts` lists every source tried with `ok | skipped | empty | error` and a message
  (e.g. `ALPHAVANTAGE_API_KEY not set`, `HTTP 403 ... not on this plan`).
- Exit 0 if a source answered, 2 if none did. Missing keys never crash the tool.
- API keys never appear in `source_url`.

## Transcripts

Only Alpha Vantage has free transcripts (`EARNINGS_CALL_TRANSCRIPT`, needs your key; the `demo`
key works only for IBM 2024Q1). Yahoo, Google and EDGAR have none; Finnhub's are premium.
`fin.py transcripts AAPL` with no `--quarter` reads Yahoo earnings dates, takes the most recent
past date that has a reported EPS, and labels that fiscal quarter (for example `2026Q1`). The label uses
Yahoo's `lastFiscalYearEnd` when the profile has it, otherwise a December year end. The resolved
quarter is written in `notes`. If that quarter comes back empty, the command tries the prior
reported earnings date once. An explicit `--quarter` is sent as given.
Fallback: the earnings press release / CFO commentary in the 8-K Exhibit 99.1 via `filings --document`.

## Tested 2026-11-25, SEDAR+ rechecked 2026-11-26

| Source | Result |
|---|---|
| Yahoo | all commands OK for AAPL and RY.TO |
| Google | quote OK for AAPL:NASDAQ, RY:TSE, SHOP:TSE, BRK.B:NYSE, BBD.B:TSE; rejects unknown tickers |
| EDGAR | filings list, 10-Q text + grep, 40-F/6-K for RY, XBRL facts (us-gaap and ifrs-full), full-text search OK |
| SEDAR+ | 2026-11-26, from this environment, no issuer search was submitted. `requests` saw two block shapes: HTTP 403 from server `rdwr`, and HTTP 200 from Apache titled "Radware Block Page" loading hCaptcha from `captcha.perfdrive.com`. Stock headless Chrome got the same block page. `fin.py sedar CSU.TO` (Constellation Software) and `fin.py sedar "Dollarama Inc."` both stopped there, exit 2. `filings CSU.TO` and `filings DOL.TO` skipped EDGAR (no CIK) and then hit the same block. `filings AAPL` and `filings RY.TO` stayed on EDGAR. A `--document` download was refused and nothing was written. No Playwright dependency. |
| Alpha Vantage | `demo` key: quote, overview, statements, earnings, estimates, daily prices, transcript (IBM) and news (AAPL) OK. Real key, TSX mapping and rate-limit handling untested |
| Finnhub | untested: no free demo key exists (`demo` returns 401, handled as skipped) |
