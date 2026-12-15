# Insider and institutional flow: Form 4 and 13F

Load `finance-market-data` first (citation rules, stale and conflict flags, pre-export check). This skill needs fin.py 1.5.2 or newer (`python3 $FIN --version`; if older, tell the user and follow the version-check steps before relying on the fields below). If a field named here is missing, fin.py is older than 1.5.2 or the result is stale: rerun with `--no-cache`. Flow is a weak, lagged signal. Report what was filed; keep the reading of why separate and labelled as inference. Never recommend a trade.

## Insider trades: `insider`
```bash
FIN=/home/box/finance-tools/fin.py
python3 $FIN insider SYM --days 90 --max-filings 40     # Form 4 XML, newest first; ~20 s for busy filers
```
Output: `transactions` (insider, date, `code`, shares, price, value, `holdings_after`, `open_market`, `grant`, `exercise`, `tax_withholding`, `rule_10b5_1`, accession, link), `filings`, `summary`, `filings_in_window`, `max_filings`, `capped`, `unparsed` and `unparsed_count`. `date` is the trade date; `filed` can be two business days later.

| Code | Meaning | Treat as |
|---|---|---|
| P | Open-market purchase | The informative buy signal |
| S | Open-market sale | Weak signal; most are routine |
| A, G | Grant or award, gift | Not a market trade |
| M, X | Option or derivative exercise | Compensation mechanics; often paired with a same-day S |
| F | Shares withheld for tax | Not a sale to the market; summarized separately (`tax_withholding`) |
| D, C, J | Disposition to issuer, conversion, other | Read the footnote |

Report buys and sells apart; never blend grants, exercises or withholding into one "net insider activity". Derivative rows have no price or value.

**Completeness.** `--max-filings` defaults to 25. When the window holds more, `capped` is true and the extra accessions are listed in `unparsed` with a reason; `filings_in_window` equals parsed plus unparsed. The `summary` covers parsed filings only: raise `--max-filings` to cover the window, or say the summary is partial. Recompute `summary` from `transactions` before quoting it. Foreign private issuers and TSX-only issuers do not file Form 4: write "not covered", not "no insider activity".

**10b5-1.** `rule_10b5_1` is true when the filing's flag or a filing-level footnote mentions a Rule 10b5-1 plan (in testing, 31 of 35 open-market sales were true). A planned sale is a weaker signal than a discretionary one. `false` means no plan text was found, not proof of discretion: open the `link` and read the footnotes before you call a sale discretionary, and note the plan adoption date and whether the sale followed an exercise. A plan adopted shortly before bad news is a dated fact worth stating, not a conclusion.

**Reading the pattern (inference; say so):**
- **Cluster buy:** three or more insiders making open-market purchases within about 30 days (a working definition: state it). Weight CEO and CFO over directors, size against `holdings_after` and pay, and price against the 52-week range (`prices SYM --period 1y`). Token buys are weak. Bear case: insiders are early and often wrong on timing.
- **Sales:** usually tax, diversification or a plan. Compare with `holdings_after`: selling 2% of a position is not selling 40%.

## Institutional holdings: `13f`
```bash
python3 $FIN 13f --filer <CIK or ticker> --quarters 2 --limit 20   # filer mode: one manager's 13F-HR
python3 $FIN 13f SYM --limit 10                                       # issuer mode: Yahoo top holders
```
- **Filer mode (EDGAR 13F-HR):** `filer` (name from the filing), top positions with `value_usd`, `value_units` (dollars from 2023-01-03, thousands before), shares, `prior_shares`, `share_change`, put/call, filing and period dates. Sanity-check value divided by shares against the quarter-end price.
- **Issuer mode:** `source: yahoo_holders`, `holder_source: yahoo_top_holders`. It is Yahoo's largest institutional and fund holders, **not** an aggregation of 13F filings and not a full register. The EDGAR CUSIP-mention search runs only when Yahoo supplies a CUSIP; otherwise a note says it did not run. It cannot answer "who bought this stock across the market".

State these limits every time:
- **45-day lag.** A 13F-HR shows quarter-end positions and is due up to 45 days later, so the newest data is 6 to 19 weeks old. Give the period-end and filed dates.
- **Coverage.** Long positions in US-listed securities of managers above the threshold. No shorts, most non-US holdings, cash or bonds; confidential positions are omitted until later; amendments (13F-HR/A) can restate.
- **Meaning.** A smaller share count may be a trim, rebalance, redemption or index change; intra-quarter trades and reasons are invisible. Do not copy a manager's book as a thesis.
- **Ownership filings.** A holder above 5% files a 13D (may seek influence, filed fast) or 13G (passive, slower). Those are current events; a 13F is a snapshot. List them with `filings SYM --forms "SCHEDULE 13D,SCHEDULE 13G"` (old "SC" names and amendments match too).

## Output
A short table per mode with source, EDGAR links and as-of times in the user's zone. Lead with the number: "open-market purchases: N filings, $X, M insiders, dates; open-market sales: … (K under a 10b5-1 plan); grants, exercises and withholding excluded; N filings unparsed". Then fact versus inference, then the bear case. Save longer work as a file and report the path. Run the pre-export check before any PDF, chart or image. Draft for professional review, not investment advice.
