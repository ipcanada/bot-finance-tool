# Changelog

## 1.5.3 — 2026-12-15

### Fixed

- `net_leverage` is null when `debt_partial` is true, with a note that the debt total is incomplete. A rate shock that would scale that total is not applied.
- Interest expense also tries `InterestExpenseNet`, `InterestAndDebtExpense`, IFRS `FinanceCosts`, and `InterestPaidNet` last, labelled cash interest. `interest_source` names the concept.
- Bank lines include IFRS tags for deposits (including demand and term customer balances), loans, net interest income, credit-loss provisions, and CET1. If the period of report has no companyfacts tags, the lines are the latest tagged period and the note says so. A missing tag is named in the note.
- Filing diffs split HTML block elements into paragraphs and keep headings separate from the following body text.
- `estimate_change` covers current and next quarter plus this year and next year for EPS and revenue. The baseline is the Yahoo 30-day trend when present, else 7-day, else 90-day, else the previous scan, and the row says which.
- Watchlist notes say 13D/13G and still match both `SCHEDULE 13D`/`13G` and the older `SC 13D`/`13G` names.

## 1.5.2 — 2026-12-15

### Fixed

- `insider` reads filing-level footnotes and remarks, so a Rule 10b5-1 plan mentioned there sets `rule_10b5_1`. `--max-filings` defaults to 25 and `capped` is true when the window is longer.
- `credit` no longer treats a current-debt fragment as total debt. It falls back to the carrying amount or the maturity ladder, and `debt_partial` is true when that total and the ladder differ by more than 10%. `--period ttm` builds four contiguous quarters from year-to-date figures (Q4 is the fiscal year minus the nine-month total) and returns null with a reason when four quarters cannot be built. A basis-spread tag is not a floating-rate share; `floating_share_source` is `not_tagged` unless `--floating-share` is set. Interest can come from `InterestPaidNet` as a labelled cash proxy, or from `--interest-expense`. `interest_source` names which. Bank deposits, assets, and equity use the latest filing's period of report.
- `filing-diff` matches note headings only as their own lines. Segment and policy cuts drop to low confidence when the keywords or the shape do not fit.
- `watchlist` stores the last eight dated consensus snapshots and reports `prior_asof`, `delta_pct`, and a flag at `--estimate-threshold` (default 3%). 13D/G flags use the form name EDGAR filed, including `SCHEDULE 13G/A`.
- The response cache is namespaced by `fin.py` version. The first run of a new version drops other versions' cached responses.

## 1.5.1 — 2026-12-14

### Fixed

- `watchlist scan` and `filings` filters match both legacy `SC 13D`/`SC 13G` names and the `SCHEDULE 13D`/`SCHEDULE 13G` names EDGAR has used since late 2024, including amendments.
- `credit` keeps every figure on one period (`--period fy` or `ttm`). A concept missing for that period is null, with a note, and `period_mismatch` lists any line that slipped. Total debt includes commercial paper and short-term borrowings. Leases are separate, with `total_debt_incl_leases`. Cash includes current marketable securities. `--rate-shock` accepts a comma list. `--floating-share` overrides the filing's variable-rate share, or the next-twelve-month maturities when none is tagged. Banks and insurers (SIC 6000-6799, or no EBIT concept) get a note plus deposits, assets, and equity instead of industrial coverage.
- `filing-diff` skips table-of-contents lines, bounds each section by the next item or note heading, and sets `found: false` with low confidence when the text looks like another section. Each section has `confidence`. `--limit` (default 30) caps the paragraph lists and sets `truncated` with the full counts.
- `13f` labels values as dollars for filings on or after 2023-01-03 and as thousands before that, and fills the filer name from the EDGAR submission. Issuer mode is labeled Yahoo top holders. The CUSIP search runs only when Yahoo has a CUSIP.
- `tie` sets `flag` to null and `compared` to false when either side is missing.
- `macro` reports `yoy_pct` for CPI, core CPI, PCE, and the Bank of Canada CPI, and names `source` on each series. `FXUSDCAD` is fetched as the FRED series `DEXCAUS`.
- `insider` lists every unparsed accession and why, so the count matches the window. Code F is tax withholding. `rule_10b5_1` comes from `aff10b5One` or a footnote. Form 4 XML is cached on disk.
- `watchlist` adds `estimate_change` (previous cached scan, or Yahoo revision fields), an `error` on an unknown ticker, and `--filings-cap` with a flag when the cap is hit.
- Response-cache writes use a temporary file and `os.replace`.
- Alpha Vantage and Finnhub keys are stripped from `source_url` and redacted in attempt messages.

## 1.5.0 — 2026-12-14

### Added

- `facts --concept` returns the as-filed series with form, accession, filed date, fiscal year and period, an EDGAR filing link, and a `by_period` grouping.
- `tie` compares EDGAR revenue, net income, diluted EPS, and diluted shares with Yahoo for `latest`, `FY2025`, or `Q3-2026`, and flags a gap over 2%. The filing value wins. Comparative columns repeated in a later filing are not used, and a quarterly total is the single quarter rather than the year-to-date figure.
- `transcripts` with no `--quarter` uses the latest Yahoo earnings date that has a reported EPS, notes that quarter, and tries the prior reported quarter once if the first transcript is empty.
- A response cache in `~/.cache/fin-py` (`FIN_CACHE_DIR`), with per-command lifetimes, `--no-cache`, `--max-age`, a `cache` object on every result, a stale quote note after one trading day, and `cache stats` / `cache clear`.
- `insider` parses Form 4 XML and summarizes open-market buys and sells apart from grants and exercises.
- `13f` shows a filer's top 13F-HR positions and quarter-over-quarter changes. An issuer ticker uses existing holder data, with an explicit note on the 45-day lag and coverage.
- `macro` reads FRED's public CSV and the Bank of Canada Valet API, including `us`, `ca`, and `curve` presets.
- `filing-diff` diffs Item 1A, MD&A, accounting policies, and the segment note between two comparable filings.
- `credit` builds leverage and coverage from XBRL, including the debt maturity schedule and an optional `--rate-shock`.
- `watchlist scan` reports the price move, new EDGAR filings, available estimate fields, and the next earnings date for each ticker.
- `doctor` reports the cache directory and whether FRED and the Bank of Canada answered.

## 1.4.2 — 2026-12-01

### Added

- Published bot template under `template/`, now at template version v2.1. It includes the share link, a required pre-export check before any PDF, chart, or image, and numeric template version comparison (`v2` < `v2.1` < `v3`).

## 1.4.1 — 2026-12-01

### Fixed

- Segment node bars use the resolved revenue color, the same color as the Net sales bar, whether that color comes from the logo, an accent, the navy fallback, or `--revenue-color`. A negative segment stays red. The old segment blue `#3B5B8C` is gone.

## 1.4.0 — 2026-11-28

### Fixed

- Segment-to-revenue ribbons use the resolved revenue color at alpha 0.42. They were still `#3B5B8C`, so the inflow stayed navy after the logo color was applied to the revenue node and labels. Segment node bars stay `#3B5B8C`.

### Added

- A near-black logo (OKLab L under 0.25 and chroma under 0.06) uses its accent when one exists: the most common chromatic color (chroma at least 0.06) that is at least 2% of the opaque ink and CIEDE2000 at least 12 from the main color. The JSON `revenue_color` object adds `main` and `accent`. Source is `logo_accent` when that accent is used unchanged. The white, contrast, and CIEDE2000 18 guards still run after the accent is chosen. An explicit `--revenue-color` hex still wins.

## 1.3.0 — 2026-11-28

### Added

- The revenue node and the revenue and segment labels follow the logo's main color. The logo file is drawn unchanged. With no logo, or when that color is white or near-white, the revenue color stays navy `#14213D`. A color within CIEDE2000 18 of the cost red `#D9534F` or the profit green `#2E9E5B` is shifted, darker and in the same hue family when that still clears both. A dark logo color with contrast under 3:1 on `#ECECEC` is nudged darker; near-black with enough contrast is kept. `--revenue-color HEX` or a `revenue_color` spec field overrides detection. `--revenue-color auto` is the default when a logo is given. The command JSON reports `revenue_color.detected` and `revenue_color.final`.

### Unchanged

Segment nodes stay `#3B5B8C`. The title stays navy. The footer stays gray. The byline keeps its own color.

## 1.2.0 — 2026-11-28

### Added

- `chart income-sankey`: draw an income-statement flow (segments, revenue, gross profit and cost of revenue, operating profit and operating expenses, the expense breakdown, other income and tax, net profit) from a CSV or JSON spec. PNG by default, SVG with `--svg`. Title, byline text, byline icon, logo (PNG or SVG), footer, output path, size, and dpi are flags. The SpaceX Q3 2026 spec is `examples/spacex-q3-2026-income-sankey.json` (and the same numbers as CSV). No company figures are hardcoded.
- `--from TICKER` builds a draft spec from `financials` (Yahoo, Alpha Vantage, or Finnhub). The file is marked draft. The footer keeps the source name, URL, and retrieval time, plus the usual note that aggregator statements are normalized. `--spec-out` writes the spec. `--no-render` skips the drawing step.
- matplotlib, Pillow, and cairosvg are optional. Other commands do not import them. If matplotlib is missing, the chart command exits 2 and the JSON says `pip install matplotlib`. SVG logos need cairosvg or a PNG. `doctor` reports all three under `charting`.
- Open Sans (regular, semibold, extra-bold) under `fonts/`, with `fonts/OFL.txt`. Charts fall back to DejaVu Sans when those files are absent.
- A loss or a credit is drawn in red and does not crash. Ribbon widths use absolute values.

### Limitation

The reference layout is tuned for a profitable statement whose lines tie. A loss still draws, but the ribbons no longer add up through a negative remainder. Draft specs from `financials` are not segment disclosures and are not a substitute for the filing. Logo and byline-icon files are passed in; this repo does not ship company marks.

## 1.1.0 — 2026-11-28

### Added

- `constituents`: resolve an index from the registry at `/home/box/agent-data/finance/index-registry.json` (`--registry` or `FIN_INDEX_REGISTRY`). Order is the Wikipedia table, then `fallback_source` (Slickcharts for the Nasdaq-100, Dow, and S&P 500; SPDR holdings XLSX for DIA, SPY, and MDY; iShares Canada CSV for XIU and XIC), then a user file. Yahoo tickers are mapped from the registry suffix. Class-share dots become hyphens. Rows with no single Yahoo suffix are listed under `unmapped` and are not guessed. Cache is `FIN_CACHE_DIR/constituents/<id>.json` (30 days, 7 for the Nasdaq-100 and STOXX Europe 600).
- `earnings-calendar --from YYYY-MM-DD --to YYYY-MM-DD` with `--index`, or `--tickers` / `--symbols-file`, or `--region us,ca`. Bulk pass is Finnhub's earnings calendar when `FINNHUB_API_KEY` is set, otherwise the Yahoo screener via `yfinance.Calendars` (US and CA). Names that bulk pass misses get a per-ticker Yahoo earnings-date lookup (4 workers, one throttle retry). JSON rows include date, ticker, company, BMO/AMC/intraday/unknown, EPS estimate, source, and as-of. `counts` reports found, no date, and unmapped. Optional `--csv` and `--md`.
- `doctor` reports the registry path, the constituents cache, whether yfinance Calendars is available (needs yfinance 1.8 or newer), and that openpyxl is optional. `./selftest.sh` checks the new commands offline, then live `constituents tsx60`, `constituents nasdaq-100`, and a one-day US earnings calendar. A block or an unreachable host prints `SKIP`.
- `examples/index-registry.example.json`, the seed registry plus the SPDR and iShares fallbacks. The live registry path is not part of this repo.

### Limitation

A block page, captcha, HTTP 403, or HTTP 406 stops that source. The attempt records it and the client does not retry with another identity. Slickcharts answered HTTP 403 ("Just a moment...") from the environment used to cut this release, so `constituents nasdaq-100` stops there until the registry has another source or you pass `--file`. The Wikipedia S&P/TSX 60 table has an empty symbol cell for National Bank of Canada; that row stays unmapped. SPDR and iShares files are ETF holdings, not the official index, and can include a residual line. The Nasdaq.com earnings API is not used. Yahoo screener dates are projected.

## 1.0.0 — 2026-11-26

First semantic version. The in-file label before this release was an informal `1.0`.

### Added

- `__version__` (`1.0.0`), `fin.py --version`, and `version` in `fin.py doctor`.
- `sedar` command: look up a TSX/TSXV/NEO/CSE ticker or a Canadian issuer name on the SEDAR+ public site, and download one `sedarplus.ca` document URL with `--document` and `--save`.
- `filings` tries SEDAR+ after SEC EDGAR when the symbol has no CIK and is a `.TO` / `.V` / `.NE` / `.CN` ticker or a company name. Interlisted issuers that resolve to a CIK stay on EDGAR. `--source sedarplus` forces the Canadian site when a base ticker collides with a different SEC registrant.
- A per-machine pause of at least 5 seconds between SEDAR+ requests, an identifiable User-Agent, and a hard stop when the response is a block page or captcha. The client does not bypass either.
- `./selftest.sh` offline checks for that routing and block detection, plus live SEDAR+ calls that print `SKIP` when the site is blocked or unreachable.

### Limitation

SEDAR+ has no public API. Its terms prohibit robots, scraping, automated searches, and building a database. On 2026-11-26 the public site answered this client with HTTP 403 (`server: rdwr`) and with HTTP 200 titled "Radware Block Page" (hCaptcha from `captcha.perfdrive.com`). Stock headless Chrome received the same block page. This release detects that and reports it. It does not list filings from behind the challenge, and it does not save a block page when `--document` is used. If a later response is a 200 page this client does not recognize as a filing list, the attempt is `empty` with a layout-changed message rather than a guessed parse.

### Unchanged

Yahoo Finance, Google Finance, Alpha Vantage, Finnhub, and SEC EDGAR commands. Quotes, financials, facts, and transcripts are not routed to SEDAR+.
