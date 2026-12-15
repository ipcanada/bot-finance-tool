"""Live Finnhub and Alpha Vantage checks. Skipped unless explicitly enabled.

Set FIN_LIVE_TESTS=1 and provide FINNHUB_API_KEY and ALPHAVANTAGE_API_KEY in the
environment. This file never prints those values.
"""
import json
import os
import unittest

import fin

LIVE = os.environ.get("FIN_LIVE_TESTS") == "1"
HAS_FH = bool(os.environ.get("FINNHUB_API_KEY", "").strip())
HAS_AV = bool(os.environ.get("ALPHAVANTAGE_API_KEY", "").strip())


def _run(argv):
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fin.main(argv)
    raw = buf.getvalue()
    return code, json.loads(raw), raw


@unittest.skipUnless(LIVE and HAS_FH, "set FIN_LIVE_TESTS=1 and FINNHUB_API_KEY")
class LiveFinnhubTests(unittest.TestCase):
    def test_quote_does_not_echo_the_key(self):
        secret = os.environ["FINNHUB_API_KEY"].strip()
        code, out, raw = _run(["quote", "AAPL", "--source", "finnhub", "--no-cache"])
        self.assertNotIn(secret, raw)
        self.assertNotIn("token=", raw)
        if code == 0:
            self.assertEqual(out["source"], "finnhub")
            self.assertIsNotNone(out["data"].get("last_price"))
        else:
            self.assertIn(out["attempts"][0]["status"], {"skipped", "empty", "error"})


@unittest.skipUnless(LIVE and HAS_AV, "set FIN_LIVE_TESTS=1 and ALPHAVANTAGE_API_KEY")
class LiveAlphaTests(unittest.TestCase):
    def test_quote_does_not_echo_the_key(self):
        secret = os.environ["ALPHAVANTAGE_API_KEY"].strip()
        code, out, raw = _run(["quote", "IBM", "--source", "alphavantage", "--no-cache"])
        self.assertNotIn(secret, raw)
        self.assertNotIn("apikey=", raw.lower())
        if code == 0:
            self.assertEqual(out["source"], "alphavantage")
        else:
            self.assertIn(out["attempts"][0]["status"], {"skipped", "empty", "error"})


if __name__ == "__main__":
    unittest.main()
