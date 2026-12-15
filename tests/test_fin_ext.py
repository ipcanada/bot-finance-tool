"""Offline checks for the 1.5.0 data commands. Fixtures are fictional."""
import contextlib
import datetime as dt
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import fin
import fin_ext

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures"


def _load(name):
    return (FIX / name).read_text()


def _run(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fin.main(argv)
    return code, json.loads(buf.getvalue())


class FinExtTests(unittest.TestCase):
    def setUp(self):
        self._get = fin.requests.get
        self._sec = fin.sec_get
        self._cik = fin.resolve_cik
        self._yf = fin.yf_ticker
        self._cache = fin.CACHE
        self._av_data = fin.av_data

    def tearDown(self):
        fin.requests.get = self._get
        fin.sec_get = self._sec
        fin.resolve_cik = self._cik
        fin.yf_ticker = self._yf
        fin.CACHE = self._cache
        fin.av_data = self._av_data

    def test_new_files_have_no_contact_or_key(self):
        for path in [ROOT / "fin_ext.py", Path(__file__), *FIX.rglob("*")]:
            if path.is_dir():
                continue
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text), path.name)
        for path in [ROOT / "fin_ext.py", *FIX.rglob("*")]:
            if path.is_dir():
                continue
            self.assertNotIn("SEC_USER_AGENT", path.read_text(encoding="utf-8"), path.name)

    def test_version_and_help_name_the_new_sources(self):
        self.assertEqual(fin.__version__, "1.5.3")
        help_text = subprocess.check_output([sys.executable, str(ROOT / "fin.py"), "--help"], text=True)
        self.assertIn("FRED", help_text)
        self.assertIn("Bank of Canada", help_text)

    def test_block_stops_without_a_second_request(self):
        calls = {"n": 0}

        class Resp:
            status_code = 406
            text = "captcha just a moment"

            def raise_for_status(self):
                raise AssertionError("blocked response was retried as success")

        def fake_get(*_a, **_k):
            calls["n"] += 1
            return Resp()

        fin.requests.get = fake_get
        with self.assertRaises(fin.Skip):
            fin.sec_get("https://data.sec.gov/example")
        self.assertEqual(calls["n"], 1)
        self.assertTrue(fin_ext.blocked_response(403, "ok"))
        self.assertFalse(fin_ext.blocked_response(200, "ordinary filing text"))

    def test_facts_series_and_tie_gap(self):
        facts = json.loads(_load("companyfacts_min.json"))["facts"]
        rows = fin_ext.attach_filing_links("0000000001", fin_ext.concept_rows(facts, ["Revenues"]))
        self.assertEqual(fin_ext.select_period_row(rows, "FY2025")["val"], 1000)
        comparative = [
            {"val": 391, "end": "2024-09-28", "start": "2023-10-01", "fy": 2026, "fp": "FY", "form": "10-K", "filed": "2026-11-03"},
            {"val": 479, "end": "2026-09-26", "start": "2025-09-28", "fy": 2026, "fp": "FY", "form": "10-K", "filed": "2026-11-03"},
        ]
        self.assertEqual(fin_ext.select_period_row(comparative, "FY2026")["val"], 479)
        ytd = [
            {"val": 900, "end": "2026-06-27", "start": "2025-09-28", "fy": 2026, "fp": "Q3", "form": "10-Q", "filed": "2026-08-01"},
            {"val": 100, "end": "2026-06-27", "start": "2026-03-29", "fy": 2026, "fp": "Q3", "form": "10-Q", "filed": "2026-08-01"},
        ]
        self.assertEqual(fin_ext.select_period_row(ytd, "Q3-2026")["val"], 100)
        self.assertEqual(fin_ext.select_period_row(rows, "Q3-2025")["val"], 250)
        self.assertIn("/Archives/edgar/data/1/", rows[0]["filing_url"])
        self.assertIn("0000000001-26-000001-index.html", rows[0]["filing_url"])
        grouped = fin_ext.group_by_period(rows)
        self.assertEqual(grouped[0]["end"], "2025-12-31")
        wide = fin_ext.compare_pair(100, 110, "revenue")
        tight = fin_ext.compare_pair(100, 101, "revenue")
        self.assertTrue(wide["flag"])
        self.assertEqual(wide["wins"], "edgar")
        self.assertFalse(tight["flag"])
        self.assertIsNone(fin_ext.compare_pair(None, 1, "revenue")["gap_pct"])

    def test_tie_command_uses_the_fixture_and_does_not_require_yahoo(self):
        payload = json.loads(_load("companyfacts_min.json"))
        fin.resolve_cik = lambda sym, notes: ("0000000001", "EX", "Example Corp")
        fin.sec_get = lambda url, as_json=True: payload
        fin.yf_ticker = lambda sym: (_ for _ in ()).throw(RuntimeError("yahoo down"))
        fin.CACHE = Path(tempfile.mkdtemp())
        code, out = _run(["tie", "EX", "--period", "FY2025", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertFalse(out["cache"]["hit"])
        lines = {row["line"]: row for row in out["data"]["lines"]}
        self.assertEqual(lines["revenue"]["edgar"], 1000)
        self.assertEqual(lines["diluted_eps"]["edgar"], 2.5)
        self.assertIsNone(lines["revenue"]["yahoo"])
        self.assertIn("filing_url", lines["revenue"]["edgar_detail"])

    def test_form4_summary_separates_open_market(self):
        parsed = fin_ext.parse_form4(_load("form4.xml"))
        self.assertEqual(parsed["insider"], "Example Officer")
        self.assertIn("Chief Example Officer", parsed["role"])
        summary = fin_ext.summarize_insider(parsed["transactions"])
        self.assertEqual(summary["open_market_buys"], 1)
        self.assertEqual(summary["open_market_buy_value"], 1000)
        self.assertEqual(summary["open_market_sells"], 1)
        self.assertEqual(summary["open_market_sell_value"], 480)
        self.assertEqual(summary["net_open_market_value"], 520)
        self.assertEqual(summary["grants"], 1)
        self.assertEqual(summary["exercises"], 1)
        bought = parsed["transactions"][0]
        self.assertEqual(bought["holdings_after"], 500)
        self.assertTrue(bought["open_market"])
        self.assertFalse(parsed["transactions"][2]["open_market"])

    def test_13f_changes(self):
        current = fin_ext.parse_13f_infotable(_load("infotable_current.xml"))
        prior = fin_ext.parse_13f_infotable(_load("infotable_prior.xml"))
        changes = fin_ext.holdings_changes(current, prior)
        by_cusip = {row["cusip"]: row for row in changes}
        self.assertEqual(by_cusip["000000000"]["share_change"], 20)
        self.assertIsNone(by_cusip["000000001"]["prior_shares"])
        self.assertEqual(current[0]["name"], "Example Issuer")

    def test_macro_snapshots(self):
        text = _load("fred_dgs.csv")
        self.assertEqual(fin_ext.parse_fred_csv("observation_date,DGS10\n2025-12-15,4.05\n", "DGS10"), [("2025-12-15", 4.05)])
        dgs10 = fin_ext.series_snapshot(fin_ext.parse_fred_csv(text, "DGS10"))
        dgs2 = fin_ext.series_snapshot(fin_ext.parse_fred_csv(text, "DGS2"))
        self.assertEqual(dgs10["value"], 4.05)
        self.assertEqual(dgs10["changes"]["1m"], round(4.05 - 4.00, 4))
        snaps = {"DGS10": dgs10, "DGS2": dgs2}
        self.assertEqual(fin_ext.curve_slope(snaps, "DGS10", "DGS2"), round(4.05 - 3.60, 4))
        boc = json.loads(_load("boc_obs.json"))
        policy = fin_ext.series_snapshot(fin_ext.parse_boc_json(boc, "V39079"))
        self.assertEqual(policy["value"], 2.25)
        cpi = fin_ext.series_snapshot([("2024-12-15", 100.0), ("2025-12-15", 103.0)], cpi=True)
        self.assertEqual(cpi["changes"]["12m"], 3.0)

    def test_main_filing_html_skips_exhibits_and_report_shards(self):
        names = ["a10-qexhibit311.htm", "R1.htm", "R10.htm", "aapl-20260627.htm", "0000320193-26-000020-index.html"]
        self.assertEqual(fin._main_filing_html(names, "aapl-20260627.htm"), "aapl-20260627.htm")
        self.assertEqual(fin._main_filing_html(names, None), "aapl-20260627.htm")

    def test_filing_diff_and_missing_section(self):
        prior = fin.html_to_text(_load("filing_prior.html"))
        current = fin.html_to_text(_load("filing_current.html"))
        risk = fin_ext.paragraph_diff(fin_ext.extract_section(prior, "risk"), fin_ext.extract_section(current, "risk"))
        self.assertGreaterEqual(risk["counts"]["changed"], 1)
        self.assertGreaterEqual(risk["counts"]["added"], 1)
        self.assertIsNone(fin_ext.extract_section(current, "segments"))
        policies = fin_ext.paragraph_diff(
            fin_ext.extract_section(prior, "policies"), fin_ext.extract_section(current, "policies")
        )
        self.assertEqual(policies["counts"]["changed"], 0)
        self.assertNotIn("trailing item", fin_ext.extract_section(prior, "segments").lower())

    def test_credit_metrics_and_rate_shock(self):
        metrics = fin_ext.credit_metrics({
            "long_term_debt": 800, "current_debt": 200, "cash": 90, "sti": 10,
            "ebit": 200, "da": 20, "interest_expense": 50, "ocf": 150, "capex": -30,
            "maturity_next_12_months": 200,
        }, rate_shock_bps=100)
        self.assertEqual(metrics["total_debt"], 1000)
        self.assertEqual(metrics["ebitda"], 220)
        self.assertEqual(metrics["fcf"], 120)
        self.assertEqual(metrics["net_leverage"], round(900 / 220, 3))
        self.assertEqual(metrics["interest_coverage"], 4.0)
        self.assertEqual(metrics["interest_coverage_rate_shock"], round(200 / 52, 3))
        self.assertIn("next twelve months", metrics["rate_shock_assumption"])
        missing = fin_ext.credit_metrics({"ebit": 10, "interest_expense": 2}, rate_shock_bps=50)
        self.assertIn("not applied", missing["rate_shock_assumption"])
        self.assertIsNone(fin_ext.credit_metrics({})["total_debt"])

    def test_credit_command_names_concepts(self):
        payload = json.loads(_load("companyfacts_min.json"))
        fin.resolve_cik = lambda sym, notes: ("0000000001", "EX", "Example Corp")
        fin.sec_get = lambda url, as_json=True: payload
        fin.CACHE = Path(tempfile.mkdtemp())
        code, out = _run(["credit", "EX", "--rate-shock", "100", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(out["data"]["lines"]["long_term_debt"]["concept"], "LongTermDebtNoncurrent")
        self.assertEqual(out["data"]["maturities"]["next_12_months"]["val"], 200)
        self.assertEqual(out["data"]["metrics"]["interest_coverage_rate_shock"], round(200 / 52, 3))
        self.assertTrue(any("basis points" in note for note in out["notes"]))

    def test_watchlist_flags_and_since(self):
        self.assertEqual(fin_ext.parse_since("2w"), 14)
        row = {"price_move_pct": 6.0, "form4_count": 2, "filings": [{"form": "8-K"}, {"form": "SC 13D/A"}]}
        flags = fin_ext.flag_watch_row(row, 5)
        self.assertIn("8-K", flags)
        self.assertIn("SC 13D/A", flags)
        self.assertIn("form 4 x2", flags)
        quiet = fin_ext.flag_watch_row({"price_move_pct": 1.0, "filings": [], "form4_count": 0}, 5)
        self.assertEqual(quiet, [])
        self.assertEqual(fin_ext.price_move([("2026-12-01", 100.0), ("2026-12-08", 110.0)]), 10.0)

    def test_cache_hit_and_stale_quote(self):
        fin.CACHE = Path(tempfile.mkdtemp())
        code, stats = _run(["cache", "stats"])
        self.assertEqual(code, 0)
        self.assertEqual(stats["data"]["files"], 0)
        self.assertIn("cache", stats)
        ident = {"command": "quote", "symbol": "EX"}
        old = "2026-12-10T16:00:00+00:00"
        fin.cache_write(ident, {"ok": True, "command": "quote", "symbol": "EX", "retrieved_at_utc": old, "notes": [], "data": {}})
        hit = fin.cache_read(ident, max_age=10 ** 9)
        fin.mark_cache(hit, hit=True, as_of=old, command="quote")
        self.assertTrue(hit["cache"]["hit"])
        self.assertTrue(hit["stale"])
        fresh = {"notes": [], "retrieved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
        fin.mark_cache(fresh, hit=False, as_of=fresh["retrieved_at_utc"], command="quote")
        self.assertNotIn("stale", fresh)
        self.assertEqual(fin_ext.trading_days_between("2026-12-11T21:00:00+00:00", dt.date(2026, 12, 14)), 1)
        self.assertEqual(fin_ext.trading_days_between("2026-12-10T21:00:00+00:00", dt.date(2026, 12, 14)), 2)
        cleared = fin.cache_clear()
        self.assertEqual(cleared["removed"], 1)

    def test_transcript_quarter_from_reported_eps(self):
        today = dt.date(2026, 12, 14)
        rows = [
            {"Earnings Date": "2027-01-29", "EPS Estimate": 2.0, "Reported EPS": None},
            {"Earnings Date": "2026-10-30", "Reported EPS": 1.85},
            {"Earnings Date": "2026-07-31", "Reported EPS": 1.4},
            {"Earnings Date": "2026-05-01", "Reported EPS": float("nan")},
            {"Earnings Date": "2026-01-30", "Reported EPS": 2.4},
        ]
        picked = fin_ext.reported_quarter_candidates(rows, today, 12)
        self.assertEqual([row["quarter"] for row in picked], ["2026Q3", "2026Q2"])
        self.assertEqual(picked[0]["date"], "2026-10-30")
        apple = fin_ext.fiscal_quarter_label(dt.date(2026, 1, 29), 9)
        self.assertEqual(apple, "2026Q1")
        self.assertEqual(fin_ext.fiscal_quarter_label(dt.date(2026, 1, 30), 12), "2025Q4")
        self.assertEqual(fin_ext.reported_quarter_candidates([{"Earnings Date": "2026-01-01", "Reported EPS": None}], today), [])

    def test_transcripts_uses_latest_reported_quarter_then_the_prior(self):
        fin.CACHE = Path(tempfile.mkdtemp())
        calls = []

        class Frame:
            empty = False

            def reset_index(self):
                return self

            @property
            def columns(self):
                return ["Earnings Date", "Reported EPS"]

            @columns.setter
            def columns(self, _value):
                pass

            def to_dict(self, orient="records"):
                return [
                    {"Earnings Date": "2026-10-30", "Reported EPS": 1.85},
                    {"Earnings Date": "2026-07-31", "Reported EPS": 1.40},
                    {"Earnings Date": "2027-01-29", "Reported EPS": None},
                ]

        class Ticker:
            info = {"lastFiscalYearEnd": dt.datetime(2025, 12, 31, tzinfo=dt.timezone.utc).timestamp()}

            def get_earnings_dates(self, limit=16):
                return Frame()

        def fake_av(function, **params):
            calls.append(params.get("quarter"))
            if params.get("quarter") == "2026Q3":
                return {"transcript": []}, "https://example.test/empty"
            return {"transcript": [{"speaker": "Example", "title": "CEO", "content": "Demand held up."}]}, "https://example.test/prior"

        fin.yf_ticker = lambda _symbol: Ticker()
        fin.av_data = fake_av
        code, out = _run(["transcripts", "EX", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["2026Q3", "2026Q2"])
        self.assertEqual(out["data"]["quarter"], "2026Q2")
        self.assertTrue(any("Resolved quarter 2026Q3" in note and "2026-10-30" in note for note in out["notes"]))
        self.assertTrue(any("trying 2026Q2" in note for note in out["notes"]))

    def test_transcripts_explicit_quarter_skips_yahoo(self):
        fin.CACHE = Path(tempfile.mkdtemp())
        fin.yf_ticker = lambda _symbol: (_ for _ in ()).throw(AssertionError("earnings dates should not be read"))
        fin.av_data = lambda function, **params: (
            {"transcript": [{"speaker": "A", "title": "B", "content": "words"}]},
            "https://example.test/q",
        )
        code, out = _run(["transcripts", "EX", "--quarter", "2024Q1", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(out["data"]["quarter"], "2024Q1")
        self.assertFalse(any("Resolved quarter" in note for note in out["notes"]))

    def test_missing_keys_do_not_raise(self):
        self.assertEqual(fin_ext.parse_form4("<ownershipDocument></ownershipDocument>")["transactions"], [])
        self.assertIsNone(fin_ext.select_period_row([], "latest"))
        self.assertIsNone(fin_ext.series_snapshot([]))
        self.assertEqual(fin_ext.paragraph_diff(None, None)["counts"]["added"], 0)

    def test_schedule_13_names_match_both_generations(self):
        allowed = fin_ext.expand_form_filter(["SC 13G/A"])
        self.assertIn("SCHEDULE 13G/A", allowed)
        flags = fin_ext.flag_watch_row({"price_move_pct": 0, "filings": [{"form": "SCHEDULE 13G/A"}], "form4_count": 0}, 5)
        self.assertIn("SCHEDULE 13G/A", flags)
        missing = fin_ext.compare_pair(1.0, None, "diluted_eps")
        self.assertIsNone(missing["flag"])
        self.assertFalse(missing["compared"])

    def test_credit_does_not_borrow_another_year(self):
        facts = {"us-gaap": {
            "InterestExpense": {"units": {"USD": [
                {"val": 5, "start": "2022-10-01", "end": "2023-09-30", "fp": "FY", "fy": 2023, "form": "10-K", "filed": "2023-11-01"},
            ]}},
            "OperatingIncomeLoss": {"units": {"USD": [
                {"val": 200, "start": "2025-09-28", "end": "2026-09-26", "fp": "FY", "fy": 2026, "form": "10-K", "filed": "2026-11-03"},
            ]}},
        }}
        end = fin_ext.latest_fy_end(facts)
        self.assertEqual(end, "2026-09-26")
        self.assertIsNone(fin_ext.first_fact_for_end(facts, fin_ext.CREDIT_CONCEPTS["interest_expense"], end, "FY"))
        self.assertEqual(fin_ext.first_fact_for_end(facts, fin_ext.CREDIT_CONCEPTS["ebit"], end, "FY")["val"], 200)
        self.assertEqual(fin_ext.period_mismatch({"interest": {"end": "2023-09-30"}}, end), ["interest"])

    def test_sections_do_not_overlap_and_reject_a_sales_table(self):
        text = "\n".join([
            "Item 1A. Risk Factors .... 4",
            "Item 7. Management's Discussion .... 12",
            "Item 1A. Risk Factors",
            "The example business faces supply concentration and a demand shock that could reduce results for several quarters.",
            "Item 7. Management's Discussion and Analysis",
            "Revenue rose because example volume increased across both regions during the fiscal year.",
            "Item 8. Financial Statements",
            "Note 1. Summary of Significant Accounting Policies",
            "Revenue is recognized when control of the example product transfers to the customer.",
            "Note 2. Segment Information",
            "The company has two reportable segments, North and South, based on how resources are allocated.",
        ])
        sections = fin_ext.extract_sections(text, "10-K")
        self.assertTrue(sections["risk"]["found"])
        self.assertIn("supply concentration", sections["risk"]["text"])
        self.assertTrue(sections["mdna"]["found"])
        self.assertNotIn("supply concentration", sections["mdna"]["text"])
        self.assertTrue(sections["policies"]["found"])
        self.assertIn("recognized when control", sections["policies"]["text"])
        self.assertTrue(sections["segments"]["found"])
        sales = "Summary of Significant Accounting Policies\n" + "Net sales 100 200 300 " * 30
        rejected = fin_ext.extract_sections(sales, "10-K")["policies"]
        self.assertFalse(rejected["found"])
        self.assertEqual(rejected["confidence"], "low")

    def test_diff_reports_truncation_and_13f_units(self):
        old = "\n\n".join(f"Paragraph {i} describes the example business in enough words to be kept." for i in range(4))
        new = "\n\n".join(f"Paragraph {i} describes a changed example business in enough words to be kept." for i in range(4))
        diff = fin_ext.paragraph_diff(old, new, limit=1)
        self.assertTrue(diff["truncated"])
        self.assertEqual(diff["limit"], 1)
        self.assertGreater(diff["counts"]["changed"], 1)
        dollars = fin_ext.parse_13f_infotable(_load("infotable_current.xml"), "2026-02-14")
        thousands = fin_ext.parse_13f_infotable(_load("infotable_prior.xml"), "2022-11-14")
        self.assertIn("value_usd", dollars[0])
        self.assertEqual(dollars[0]["value_units"], "dollars")
        self.assertIn("value_usd_thousands", thousands[0])
        self.assertEqual(fin_ext.estimate_change({"eps": 1}, {"eps": 2}, None)["source"], "cached_scan")


class Fixes152Tests(unittest.TestCase):
    def test_form4_filing_level_footnote_sets_10b5(self):
        xml = """<ownershipDocument>
          <reportingOwner><reportingOwnerId><rptOwnerName>Example Officer</rptOwnerName></reportingOwnerId></reportingOwner>
          <nonDerivativeTable><nonDerivativeTransaction>
            <transactionDate><value>2026-03-01</value></transactionDate>
            <transactionCoding><transactionCode>S</transactionCode></transactionCoding>
            <transactionAmounts>
              <transactionShares><value>10</value></transactionShares>
              <transactionPricePerShare><value>5</value></transactionPricePerShare>
            </transactionAmounts>
            <footnoteId id="F1"/>
          </nonDerivativeTransaction></nonDerivativeTable>
          <footnotes><footnote id="F1">The sale was made pursuant to a Rule 10b5-1 trading plan.</footnote></footnotes>
        </ownershipDocument>"""
        parsed = fin_ext.parse_form4(xml)
        self.assertTrue(parsed["transactions"][0]["rule_10b5_1"])
        self.assertEqual(fin_ext.summarize_insider(parsed["transactions"])["rule_10b5_1"], 1)

    def test_debt_falls_back_and_flags_a_partial_ladder(self):
        debt, source, partial = fin_ext.resolve_total_debt(
            {"long_term_debt": None, "current_debt": 10, "debt_carrying": None}, 100
        )
        self.assertEqual(debt, 100)
        self.assertEqual(source, "maturity_ladder")
        self.assertTrue(partial)
        whole, source, partial = fin_ext.resolve_total_debt(
            {"long_term_debt": 80, "current_debt": 20}, 100
        )
        self.assertEqual(whole, 100)
        self.assertFalse(partial)

    def test_ttm_derives_quarters_and_refuses_a_gap(self):
        def row(start, end, val, concept="NetCashProvidedByUsedInOperatingActivities"):
            return {"start": start, "end": end, "val": val, "concept": concept, "filed": "2026-11-01", "form": "10-Q", "fp": "Q1"}
        rows = [
            row("2025-09-28", "2025-12-27", 10),
            row("2025-09-28", "2026-03-28", 25),
            row("2025-09-28", "2026-06-27", 40),
            row("2025-09-28", "2026-09-26", 70),
        ]
        quarters = fin_ext.discrete_quarters(rows)
        by_end = {item["end"]: item["val"] for item in quarters}
        self.assertEqual(by_end["2025-12-27"], 10)
        self.assertEqual(by_end["2026-03-28"], 15)
        self.assertEqual(by_end["2026-06-27"], 15)
        self.assertEqual(by_end["2026-09-26"], 30)
        four, reason = fin_ext.last_four_contiguous(quarters)
        self.assertIsNone(reason)
        self.assertEqual(sum(item["val"] for item in four), 70)
        hole = [
            {"end": "2025-06-28", "val": 1},
            {"end": "2025-12-27", "val": 1},
            {"end": "2026-06-27", "val": 1},
            {"end": "2026-09-26", "val": 1},
        ]
        missing, why = fin_ext.last_four_contiguous(hole)
        self.assertIsNone(missing)
        self.assertIn("contiguous", why)

    def test_basis_spread_is_not_a_floating_share(self):
        facts = {"us-gaap": {"DebtInstrumentBasisSpreadOnVariableRate1": {"units": {"pure": [
            {"val": 0.04, "end": "2026-09-26", "form": "10-K", "filed": "2026-11-01"}
        ]}}}}
        self.assertEqual(fin_ext.variable_rate_share(facts, "2026-09-26"), (None, None))
        facts["us-gaap"]["VariableRateDebtPercentage"] = {"units": {"pure": [
            {"val": 25, "end": "2026-09-26", "form": "10-K", "filed": "2026-11-01"}
        ]}}
        share, concept = fin_ext.variable_rate_share(facts, "2026-09-26")
        self.assertEqual(share, 0.25)
        self.assertEqual(concept, "VariableRateDebtPercentage")

    def test_interest_fallback_and_bank_period(self):
        facts = {"us-gaap": {"InterestPaidNet": {"units": {"USD": [
            {"val": 9, "start": "2025-09-28", "end": "2026-09-26", "fp": "FY", "form": "10-K", "filed": "2026-11-01"}
        ]}}}}
        row = fin_ext.first_fact_for_end(facts, fin_ext.CREDIT_CONCEPTS["interest_expense"], "2026-09-26", "FY")
        self.assertEqual(row["concept"], "InterestPaidNet")
        sub = {"filings": {"recent": {
            "form": ["10-K", "10-Q"],
            "filingDate": ["2026-02-01", "2026-08-01"],
            "reportDate": ["2025-12-31", "2026-06-30"],
        }}}
        self.assertEqual(fin_ext.latest_report_period(sub)["end"], "2026-06-30")

    def test_segment_heading_does_not_take_mdna_prose(self):
        text = "\n".join([
            "Item 7. Management's Discussion and Analysis",
            "",
            "Results improved. The business has one reportable segment mentioned here inside the discussion of revenue and margins for the year.",
            "",
            "Item 8. Financial Statements",
            "",
            "Note 1. Summary of Significant Accounting Policies",
            "",
            "Revenue is recognized when control of the example product transfers to the customer.",
            "",
            "Inventory is carried at the lower of cost and net realizable value.",
            "",
            "Note 2. Segment Information",
            "",
            "The company has two reportable segments, North and South, reviewed by the chief decision maker.",
        ])
        sections = fin_ext.extract_sections(text, "10-K")
        self.assertTrue(sections["policies"]["found"])
        self.assertIn("Inventory is carried", sections["policies"]["text"])
        self.assertNotIn("Results improved", sections["policies"]["text"])
        self.assertTrue(sections["segments"]["found"])
        self.assertIn("North and South", sections["segments"]["text"])
        self.assertNotIn("Results improved", sections["segments"]["text"])

    def test_estimate_delta_and_versioned_cache(self):
        change = fin_ext.estimate_change(1.2, 1.0, None, "2026-12-01T00:00:00+00:00", 3)
        self.assertEqual(change["delta_pct"], 20.0)
        self.assertEqual(change["prior_asof"], "2026-12-01T00:00:00+00:00")
        self.assertTrue(change["flag"])
        quiet = fin_ext.estimate_change(1.01, 1.0, None, "2026-12-01T00:00:00+00:00", 3)
        self.assertFalse(quiet["flag"])
        fin.CACHE = Path(tempfile.mkdtemp())
        old = fin.CACHE / "responses" / "1.5.1"
        old.mkdir(parents=True)
        (old / "stale.json").write_text("{}")
        fin._cache_purged[0] = False
        removed = fin.cache_purge_other_versions()
        self.assertGreaterEqual(removed, 1)
        self.assertFalse((old / "stale.json").exists())

    def test_partial_debt_nulls_net_leverage(self):
        metrics = fin_ext.credit_metrics({
            "long_term_debt": None, "current_debt": 10, "maturity_ladder": 100,
            "ebit": 50, "cash": 20, "interest_expense": 5,
        }, rate_shock_bps=100, floating_share=0.5, floating_source="override")
        self.assertTrue(metrics["debt_partial"])
        self.assertIsNone(metrics["net_leverage"])
        self.assertIn("debt_partial", metrics["net_leverage_note"])
        self.assertIsNone(metrics["rate_shocks"])

    def test_interest_prefers_finance_costs_before_cash_interest(self):
        facts = {
            "us-gaap": {"InterestPaidNet": {"units": {"USD": [
                {"val": 1, "start": "2025-09-28", "end": "2026-09-26", "fp": "FY", "form": "10-K", "filed": "2026-11-01"}
            ]}}},
            "ifrs-full": {"FinanceCosts": {"units": {"USD": [
                {"val": 4, "start": "2025-09-28", "end": "2026-09-26", "fp": "FY", "form": "20-F", "filed": "2026-11-01"}
            ]}}},
        }
        row = fin_ext.first_fact_for_end(facts, fin_ext.CREDIT_CONCEPTS["interest_expense"], "2026-09-26", "FY")
        self.assertEqual(row["concept"], "FinanceCosts")
        self.assertEqual(row["taxonomy"], "ifrs-full")

    def test_ifrs_bank_deposit_on_40f(self):
        facts = {"ifrs-full": {"DepositsFromCustomers": {"units": {"CAD": [
            {"val": 800, "end": "2026-10-31", "form": "40-F", "filed": "2026-12-01"}
        ]}}}}
        row = fin_ext.first_fact_for_end(facts, fin.BANK_CONCEPTS["deposits"], "2026-10-31")
        self.assertEqual(row["val"], 800)
        self.assertEqual(row["taxonomy"], "ifrs-full")

    def test_40f_bank_lines_fall_back_to_latest_tagged_period(self):
        facts = {"ifrs-full": {
            "Assets": {"units": {"CAD": [
                {"val": 2000, "end": "2025-10-31", "form": "40-F", "filed": "2025-12-01"},
            ]}},
            "BalancesOnTermDepositsFromCustomers": {"units": {"CAD": [
                {"val": 700, "end": "2025-10-31", "form": "40-F", "filed": "2025-12-01"},
            ]}},
            "RevenueFromInterest": {"units": {"CAD": [
                {"val": 40, "start": "2024-11-01", "end": "2025-10-31", "fp": "FY", "form": "40-F", "filed": "2025-12-01"},
            ]}},
            "InterestExpense": {"units": {"CAD": [
                {"val": 25, "start": "2024-11-01", "end": "2025-10-31", "fp": "FY", "form": "40-F", "filed": "2025-12-01"},
            ]}},
        }}
        lines, missing, used, shifted = fin_ext.bank_lines(facts, fin.BANK_CONCEPTS, "2026-10-31")
        self.assertTrue(shifted)
        self.assertEqual(used, "2025-10-31")
        self.assertEqual(lines["total_assets"]["val"], 2000)
        self.assertEqual(lines["deposits"]["val"], 700)
        self.assertTrue(lines["deposits"]["partial"])
        self.assertEqual(lines["net_interest_income"]["val"], 15)
        self.assertTrue(lines["net_interest_income"]["derived"])
        self.assertIn("loans", missing)
        self.assertIn("cet1", missing)

    def test_paragraphs_split_headings_from_body(self):
        html = (
            "<h2>Item 1A. Risk Factors</h2>"
            "<p>Supply of example parts remains concentrated among two vendors and would reduce output for several quarters.</p>"
            "<p>A second risk about demand stays its own paragraph for the example business and is long enough.</p>"
        )
        parts = fin_ext.paragraphs(fin.html_to_text(html))
        self.assertTrue(any(part.startswith("Item 1A") for part in parts))
        self.assertTrue(any(part.startswith("Supply of example") for part in parts))
        self.assertTrue(any(part.startswith("A second risk") for part in parts))
        self.assertFalse(any("Item 1A" in part and "Supply of example" in part for part in parts))

    def test_consensus_trend_beats_the_previous_scan(self):
        estimates = {"earnings_estimate": {"Avg. Estimate": {
            "Current Qtr": 1.2, "Next Qtr": 1.3, "Current Year": 5.0, "Next Year": 5.5,
        }}, "revenue_estimate": {"Avg. Estimate": {"Current Year": 400.0, "Next Year": 420.0}}}
        revisions = {"eps_trend": {"Current Qtr": {"current": 1.2, "7daysAgo": 1.1, "30daysAgo": 1.0, "90daysAgo": 0.9}}}
        moves = fin_ext.consensus_moves(estimates, revisions, {"eps:current_quarter": 2.0}, "2026-12-01T00:00:00+00:00", 3)
        current_q = next(row for row in moves["lines"] if row["metric"] == "eps" and row["period"] == "current_quarter")
        self.assertEqual(current_q["baseline_source"], "yahoo_trend_30d")
        self.assertEqual(current_q["delta_pct"], 20.0)
        self.assertTrue(current_q["flag"])
        periods = {(row["metric"], row["period"]) for row in moves["lines"]}
        self.assertIn(("eps", "next_quarter"), periods)
        self.assertIn(("eps", "next_year"), periods)
        self.assertIn(("revenue", "current_year"), periods)
        with open("fin.py", encoding="utf-8") as handle:
            body = handle.read().split("def cmd_watchlist", 1)[1][:2500]
        self.assertIn("13D/13G", body)


if __name__ == "__main__":
    unittest.main()
