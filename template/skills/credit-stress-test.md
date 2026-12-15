# Credit and balance-sheet stress test

Load `finance-market-data` first (citation rules, stale and conflict flags, pre-export check). This skill needs fin.py 1.5.2 or newer (`python3 $FIN --version`; if older, tell the user and follow the version-check steps before relying on the fields below). If a field named here is missing, fin.py is older than 1.5.2 or the result is stale: rerun with `--no-cache`. Every input comes from the filing; anything else is [UNSOURCED] or [ESTIMATE: method]. Operating companies only.

## Step 1: pull it
```bash
FIN=/home/box/finance-tools/fin.py
python3 $FIN credit SYM --period fy --rate-shock 100,200,300
python3 $FIN credit SYM --period fy --rate-shock 100,200,300 --floating-share 0.25 --interest-expense <amount in USD>
```
Output: one period (`period_end`; every line has its own `end` and accession), `lines`, `maturities` (next 12 months to thereafter), `metrics`: `total_debt` with `debt_source` and `debt_partial`, `total_debt_incl_leases`, `cash_and_sti`, `marketable_noncurrent`, `ebitda`, `fcf`, `net_leverage`, `interest_coverage` with `interest_source`, `rate_shocks` (per bps: `repriced_principal`, `interest_coverage`), `rate_shock_assumption`, `floating_share_source`; plus `period_mismatch` (must be empty) and `financial_issuer`. A concept missing for the period is **null with a note, never another year's value**: fill it from the filing and cite it, or write [UNSOURCED].

**State the repricing assumption.** `floating_share_source` is `override` (your `--floating-share`), a tagged variable-rate share, or `not_tagged`, in which case only principal due in the next 12 months reprices. Basis-spread tags are no longer taken as a share. Extra interest = repriced principal x shock; show the arithmetic and the bias (later fixed-rate maturities are treated as unaffected). Pass the debt note's variable-rate share when you can read it.

## Step 2: checks before using any metric
- **Debt.** `debt_source` says how the total was built: the two balance-sheet tags, `maturity_ladder` or `partial_components`. If `debt_partial` is true the sources disagree by more than 10%: do not use `net_leverage` until you rebuild debt from the balance sheet and debt note (`filings SYM --accession A --grep "long-term debt|notes payable"`) and say you overrode the tool. A ladder with `thereafter` null (seen in testing) understates debt; buckets should roughly tie to principal.
- **Interest.** `interest_source` names the tag, `override`, or an `InterestPaidNet` **cash proxy**, which is not expense: label it or replace it. If it is null (in testing, the latest year of one large issuer had no usable tag), coverage and shocks are null: take interest expense from the income statement or debt note, cite it, and pass `--interest-expense`.
- **Trailing twelve months.** `--period ttm` builds four contiguous quarters (Q4 = fiscal year minus nine months) and returns null with a reason when it cannot. Flow lines tied to the fiscal year in testing, but one issuer's ttm balance sheet had partial debt, an empty ladder and mismatched cash (wrong net leverage). Use `fy` for the balance sheet, `ttm` only for flows, and read `notes`.
- **Leases and securities.** Net leverage excludes leases; show `total_debt_incl_leases` too. `cash_and_sti` has current marketable securities only: show net leverage with and without `marketable_noncurrent` and say which you headline.
- **Financials.** `financial_issuer: true` (banks, insurers; SIC 6000-6799) means no EBITDA, coverage or net leverage: use the `bank` block (deposits, assets, equity; `bank_period_end` is the latest filing's period of report, which held for a US bank) and the filing's capital and liquidity measures, or stop. For a Canadian 40-F filer the block came back empty in testing: read the filing.
- Check whether a newer 10-Q exists (`filings SYM --forms 10-Q,10-K --limit 3`); if so, use its balance sheet and say so.

## Step 3: the five views
1. **Maturity ladder:** year, principal, % of total, cumulative %. Flag years above cash plus FCF and the "thereafter" share.
2. **Coverage:** EBIT / interest and EBITDA / interest, base and at +100, +200, +300 bps, with the assumption under the table.
3. **Net leverage:** (debt - cash and short-term investments) / EBITDA, plus gross leverage, with your adjustments listed.
4. **Liquidity runway:** sources = cash and short-term investments + **undrawn revolver only if the filing states it** (grep "revolving|credit facility|available|commercial paper"; else [UNSOURCED]); check its maturity and any borrowing-base or covenant condition. Uses = debt maturing in 12 and 24 months + cash burn if FCF is negative. Report liquidity / next-12-month maturities; if FCF is negative, runway in months = liquidity / monthly burn; if positive, say "not burning cash". Show dividends and buybacks separately as discretionary.
5. **Covenant headroom:** only from filing text (grep "covenant|in compliance|maximum leverage|minimum interest coverage|fixed charge"). Quote the covenant, threshold and reported ratio; headroom for a leverage test = 1 - reported / threshold, which is also the EBITDA decline that closes it. Covenant EBITDA follows the credit agreement, so never substitute the tool's EBITDA. No threshold or ratio in the filing: [UNSOURCED].

Sensitivities (EBITDA haircuts, refinancing spread) are labelled assumptions; coverage under 3x or net leverage over 4x are rules of thumb, so prefer the issuer's covenants.

## Output
Lead with the verdict and the number ("coverage falls from X to Y at +300 bps"). Then the five views, the checks and overrides, a **bear case** (what breaks first: a refinancing window, a covenant, cash burn), and sources with EDGAR links and dates. Ratings and spreads are [UNSOURCED]. Save a file and report the path; run the pre-export check before any PDF, chart or image. Draft for professional review, not investment advice and not a credit rating.
