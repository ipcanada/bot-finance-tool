# Watchlist monitor: scan a ticker list, alert only on a flag

Load `finance-market-data` first (citation rules, stale and conflict flags, pre-export check). This skill needs fin.py 1.5.2 or newer (`python3 $FIN --version`; if older, tell the user and follow the version-check steps before relying on the fields below). If a field named here is missing, fin.py is older than 1.5.2 or the result is stale: rerun with `--no-cache`. Read and alert only: never trade, never contact anyone but the user.

## The scan
```bash
FIN=/home/box/finance-tools/fin.py
python3 $FIN watchlist scan SYM1,SYM2 --since 7d --move-pct 5 --filings-cap 60 --estimate-threshold 3
python3 $FIN watchlist scan --file /home/box/agent-data/finance/watchlists/<name>.txt --since 2d --move-pct 3
```
One row per ticker: `price_move_pct` (first close in the window to the latest; `price_window` has the dates), `filings` (8-K with `items`, 10-Q, 10-K, 13D/13G under the form name EDGAR filed, for example "SCHEDULE 13G/A", each with accession and URL), `form4_count`, `estimate_change`, `next_earnings`, `flags`, `error`, `filings_capped`. Top level: `flagged` and `notes`. Cached 15 minutes; `--no-cache` forces a fresh scan.

**Handle these row states every run:**
- `error` set (unknown ticker, TSX-only issuer with no EDGAR record): report "not covered", never "quiet".
- `filings_capped` true or a "filings cap hit" flag: the window holds more filings than were read. Re-run that ticker with a shorter `--since` or a higher `--filings-cap`.
- `form4_count` is a count only. For direction and size run `insider` (**insider-institutional-flow**).
- About 3-5 seconds per ticker (sequential EDGAR calls). Split lists above about 40 names.

## Estimate changes
`estimate_change` has `source`, `current`, `prior`, `prior_asof`, `delta_pct` and `flag`. The scan keeps the last eight dated snapshots per ticker and flags a move at or above `--estimate-threshold` (default 3%); the flag also lands in `flags` as "estimate move X%". On a ticker's first scan there is no prior: `source` is `yahoo_revisions` and a `revisions` block (`eps_trend`: now vs 7, 30, 60, 90 days ago; `eps_revisions`: up and down counts) is attached.
Limits, still true in testing: the tracked value is the **current-quarter EPS consensus only** (no revenue, no annual EPS), and `prior` is the previous snapshot from **any** run, manual or `--no-cache` runs included. So the delta is run-over-run, and a slow drift never trips a daily 3%. For a 30-day view read `revisions.eps_trend` or `estimates SYM`; for revenue or annual EPS keep your own dated values in the state file. Cite it as Yahoo consensus with analyst count and date; older than 30 days is stale.

## The list file
- `/home/box/agent-data/finance/watchlists/<name>.txt`: one Yahoo-style ticker per line (for example `SYM`, `BRK-B`, `SYM.TO`). Full-line `#` comments only. No position sizes or personal details. Create the folder if missing.
- Optional `<name>.state.json` beside it: accessions already alerted, your own dated consensus values, last run time. No keys.
- Add, remove or show tickers on request; echo the final list.

## Setting up the routine
Ask for the tickers, a list name, the cadence (weekdays after the US close, or weekly), the move threshold (suggest 3% daily, 5% weekly) and the time in the user's zone. Then create the routine yourself (load **routines**). The routine prompt must say:
1. Load finance-market-data and watchlist-monitor; read the list and state files.
2. Run the scan with `--since` set to cadence plus one day, then read `estimate_change` and the 30-day `eps_trend`.
3. Skip anything already in the state file or outside the window.
4. **Message the user only if something is flagged.** Otherwise update the state file, append one line (date, tickers scanned, flagged, not covered) to `<name>.log` and send nothing.
5. If the scan fails (`ok: false`, sources blocked), send one short failure notice, then at most one per day. A broken routine must not look like a quiet market.
6. Use the alert format below; draft for review, not investment advice; no trade recommendations.
7. Change the list or thresholds only when the user asks.

## Alert format
One message, flagged tickers first. Each item: what happened, the number, source and as-of time in the user's zone, link.
- **Price:** "-X.X% from <start> close to <end> close (Yahoo Finance, retrieved <time>)". Name a possible cause (a flagged filing, an earnings date, a sector move via `prices` on a peer) or say "unexplained in the filings checked". A cause is an inference until a filing says so.
- **8-K:** open it (`filings SYM --accession A`) and say in one line what it says. Items are labels. Rank 4.02 (non-reliance), 4.01 (auditor change), 1.03 (bankruptcy), 3.01 (delisting notice), 1.05 (cyber), 2.06 (impairment), 1.01/1.02 (material agreement), 2.05 (exit costs), 5.02 (officer or director change), 2.02 (results) above routine 5.07, 7.01, 8.01.
- **10-Q or 10-K:** offer **quarterly-earnings-analysis** and **filing-diff**; do not summarize from the headline.
- **13D or 13G:** 13D means a holder over 5% that may seek influence; 13G is passive; "/A" is an amendment. Name the filer and percentage after reading it.
- **Earnings date:** confirmed by a company release or a Yahoo projection; flag any date in the next 7 days; it can move.
- **Bear case:** for each positive flag, one line on how a bear reads it.

## Rules
Check the date first. A quote older than one trading day gets a stale note; two prices more than 1% apart get both shown (`quote SYM --compare`). Use [UNSOURCED] for any empty field. Run the pre-export check before any PDF, chart or image. Save any report as a file and give the path. Draft for professional review, not investment advice.
