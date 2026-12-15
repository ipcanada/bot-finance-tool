"""Offline Finnhub and Alpha Vantage replays. No network and no real keys."""
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

import fin
import tests.record_fixtures as recorder

ROOT = Path(__file__).resolve().parents[1]
FH = ROOT / "tests" / "fixtures" / "finnhub"
AV = ROOT / "tests" / "fixtures" / "alphavantage"

FH_PATHS = {
    "quote": "quote.json",
    "stock/profile2": "profile.json",
    "stock/earnings": "earnings.json",
    "calendar/earnings": "calendar.json",
    "stock/eps-estimate": "eps-estimate.json",
    "stock/recommendation": "recommendation.json",
    "stock/peers": "peers.json",
    "company-news": "news.json",
    "stock/ownership": "ownership.json",
    "stock/financials-reported": "financials.json",
    "stock/candle": "candle.json",
    "stock/transcripts/list": "transcripts.json",
}
AV_FUNCTIONS = {
    "GLOBAL_QUOTE": "global_quote.json",
    "OVERVIEW": "overview.json",
    "INCOME_STATEMENT": "income.json",
    "BALANCE_SHEET": "balance.json",
    "CASH_FLOW": "cashflow.json",
    "EARNINGS": "earnings.json",
    "EARNINGS_ESTIMATES": "estimates.json",
    "NEWS_SENTIMENT": "news.json",
    "TIME_SERIES_DAILY": "daily.json",
    "EARNINGS_CALL_TRANSCRIPT": "transcript.json",
    "EARNINGS_CALENDAR": "earnings_calendar.csv",
}


class Resp:
    def __init__(self, body, content_type):
        self.text = body
        self.content = body.encode()
        self.status_code = 200
        self.headers = {"content-type": content_type}
        self.url = "https://example.test/replay"

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        return None


def replay(url, params=None, headers=None, timeout=None):
    params = params or {}
    if "finnhub.io" in url:
        path = url.split("/api/v1/", 1)[-1].split("?", 1)[0]
        name = FH_PATHS.get(path)
        if not name:
            raise AssertionError(f"unmapped finnhub path {path}")
        return Resp((FH / name).read_text(), "application/json")
    if "alphavantage.co" in url:
        function = params.get("function")
        name = AV_FUNCTIONS.get(function)
        if not name:
            raise AssertionError(f"unmapped alpha function {function}")
        body = (AV / name).read_text()
        kind = "text/csv" if name.endswith(".csv") else "application/json"
        return Resp(body, kind)
    raise AssertionError(f"unexpected host {url}")


def run(argv):
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fin.main(argv)
    return code, json.loads(buf.getvalue())


class VendorReplayTests(unittest.TestCase):
    def setUp(self):
        self._get = fin.requests.get
        self._av = fin.AV_KEY
        self._fh = fin.FH_KEY
        self._cache = fin.CACHE
        fin.requests.get = replay
        fin.AV_KEY = "test-av"
        fin.FH_KEY = "test-fh"
        fin.CACHE = Path(tempfile.mkdtemp())

    def tearDown(self):
        fin.requests.get = self._get
        fin.AV_KEY = self._av
        fin.FH_KEY = self._fh
        fin.CACHE = self._cache

    def test_missing_keys_skip_and_exit_2(self):
        fin.AV_KEY = ""
        fin.FH_KEY = ""
        code, out = run(["quote", "EX", "--source", "finnhub,alphavantage", "--no-cache"])
        self.assertEqual(code, 2)
        statuses = {row["source"]: row["status"] for row in out["attempts"]}
        self.assertEqual(statuses["finnhub"], "skipped")
        self.assertEqual(statuses["alphavantage"], "skipped")
        self.assertFalse(out["ok"])

    def test_finnhub_quote_peers_news_and_estimates(self):
        code, quote = run(["quote", "EX", "--source", "finnhub", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(quote["source"], "finnhub")
        self.assertEqual(quote["data"]["last_price"], 190.5)
        self.assertNotIn("token=", quote["source_url"])
        code, peers = run(["peers", "EX", "--source", "finnhub", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(peers["data"]["peers"], ["EX", "PEER1", "PEER2"])
        self.assertIn("Finnhub peers", peers["data"]["method"])
        code, news = run(["news", "EX", "--source", "finnhub", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(news["data"][0]["title"], "Example ships a product")
        self.assertEqual(news["source"], "finnhub")
        code, estimates = run(["estimates", "EX", "--source", "finnhub", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertIn("recommendation_trends", estimates["data"])
        self.assertEqual(estimates["attempts"][0]["status"], "ok")

    def test_finnhub_earnings_calendar_labels(self):
        rows, url = fin.finnhub_earnings_calendar(
            __import__("datetime").date(2026, 12, 1), __import__("datetime").date(2026, 12, 31)
        )
        self.assertEqual(rows[0]["source"], "finnhub")
        self.assertEqual(rows[0]["timing"], "AMC")
        self.assertEqual(rows[0]["eps_estimate"], 1.2)
        self.assertNotIn("token", url)

    def test_alphavantage_quote_estimates_news_transcript(self):
        code, quote = run(["quote", "EX", "--source", "alphavantage", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(quote["source"], "alphavantage")
        self.assertNotIn("apikey", quote["source_url"].lower())
        code, estimates = run(["estimates", "EX", "--source", "alphavantage", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(estimates["data"]["estimates"][0]["eps_estimate_average"], "2.10")
        code, news = run(["news", "EX", "--source", "alphavantage", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(news["data"][0]["sentiment"], "Neutral")
        code, transcript = run(["transcripts", "EX", "--quarter", "2024Q1", "--source", "alphavantage", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(transcript["data"]["quarter"], "2024Q1")
        self.assertIn("Demand held up", transcript["data"]["text"])
        self.assertEqual(transcript["attempts"][0]["source"], "alphavantage")

    def test_attempt_urls_are_redacted(self):
        secret = "Z" * 16
        fh_secret = "b" * 20
        fin.AV_KEY = secret
        fin.FH_KEY = fh_secret

        def explode(url, params=None, headers=None, timeout=None):
            raise fin.requests.ConnectionError(f"down {url}?apikey={secret}&token={fh_secret}")

        fin.requests.get = explode
        _code, out = run(["quote", "EX", "--source", "alphavantage", "--no-cache"])
        blob = json.dumps(out)
        self.assertNotIn(secret, blob)
        self.assertNotIn(fh_secret, blob)
        self.assertIn("REDACTED", blob)

    def test_recorder_strips_keys_before_write(self):
        secret = "Z" * 16
        token = "c" * 20
        cleaned = recorder.redact_text(
            f"https://example.test/query?apikey={secret}&token={token}",
            [secret, token],
        )
        self.assertNotIn(secret, cleaned)
        self.assertNotIn(token, cleaned)
        self.assertIn("REDACTED", cleaned)
        obj = recorder.redact_obj({"apikey": secret, "note": f"header X-Finnhub-Token: {token}", "ok": True}, [secret, token])
        self.assertNotIn("apikey", obj)
        self.assertNotIn(token, obj["note"])

    def test_remaining_vendor_paths(self):
        code, profile = run(["profile", "EX", "--source", "finnhub", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(profile["data"]["name"], "Example Corp")
        code, financials = run(["financials", "EX", "--source", "alphavantage", "--statement", "income", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(financials["data"]["income"][0]["totalRevenue"], "100")
        code, earnings = run(["earnings", "EX", "--source", "alphavantage", "--kind", "history", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(earnings["data"]["quarterly"][0]["reportedEPS"], "1.50")
        code, prices = run(["prices", "EX", "--source", "finnhub", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertEqual(prices["data"]["rows"][0]["close"], 1.5)
        code, holders = run(["holders", "EX", "--source", "finnhub", "--no-cache"])
        self.assertEqual(code, 0)
        self.assertIn("ownership", holders["data"])
        code, fh_tr = run(["transcripts", "EX", "--source", "finnhub", "--no-cache"])
        self.assertIn(code, (0, 2))
        self.assertEqual(fh_tr["attempts"][0]["source"], "finnhub")

    def test_watchlist_estimate_change_names_its_source(self):
        change = fin.fin_ext.estimate_change({"eps": 1.1}, None, {"eps_revisions": {"7daysAgo": 0.2}})
        self.assertEqual(change["source"], "yahoo_revisions")
        cached = fin.fin_ext.estimate_change({"eps": 1.2}, {"eps": 1.0}, None)
        self.assertEqual(cached["source"], "cached_scan")


class LeakGuardTests(unittest.TestCase):
    def test_tracked_files_have_no_keys_or_private_headers(self):
        roots = [ROOT / "tests", ROOT / ".github", ROOT / "fin.py", ROOT / "fin_ext.py", ROOT / "README.md", ROOT / "CHANGELOG.md"]
        email = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
        token_near = re.compile(r"(?i)token(=|:|\s+)(?!REDACTED\b)(?!placeholder\b)(?!example\b)(?!your_key\b)[A-Za-z0-9]{20}\b")
        apikey_near = re.compile(r"(?i)apikey(=|:|\s+)(?!REDACTED\b)(?!placeholder\b)(?!example\b)[A-Z0-9]{16}\b")
        generic = re.compile(r"(?i)(?:token|apikey)=([^\s&\"']+)")
        for path in roots:
            files = [path] if path.is_file() else [item for item in path.rglob("*") if item.is_file()]
            for item in files:
                if item.suffix.lower() in {".png", ".jpg", ".pyc"}:
                    continue
                text = item.read_text(encoding="utf-8", errors="replace")
                self.assertNotIn("-----BEGIN " + "PRIVATE KEY", text, item.name)
                self.assertIsNone(token_near.search(text), item.name)
                self.assertIsNone(apikey_near.search(text), item.name)
                for match in generic.finditer(text):
                    value = match.group(1).strip().lower()
                    self.assertTrue(
                        value.startswith("{")
                        or value.startswith("<")
                        or value in {"redacted", "placeholder", "example", "your_key", "changeme"}
                        or value.endswith("redacted"),
                        f"{item.name} has a real-looking secret assignment",
                    )
                for found in email.findall(text):
                    self.assertTrue(found.endswith("@example.com"), f"{item.name} contains {found}")


if __name__ == "__main__":
    unittest.main()
