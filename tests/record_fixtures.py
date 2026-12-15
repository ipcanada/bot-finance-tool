#!/usr/bin/env python3
"""Record Finnhub and Alpha Vantage fixtures.

Keys are read only from FINNHUB_API_KEY and ALPHAVANTAGE_API_KEY. Nothing is
written until the token parameter, the apikey parameter, and the X-Finnhub-Token header have been removed.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
FH_DIR = ROOT / "tests" / "fixtures" / "finnhub"
AV_DIR = ROOT / "tests" / "fixtures" / "alphavantage"
PLACEHOLDERS = {"redacted", "placeholder", "example", "your_key", "test-av", "test-fh", "changeme"}


def redact_text(text, secrets):
    out = str(text or "")
    out = re.sub(r"(?i)(apikey|api_key|token|x-finnhub-token)(=|:|\s+)\S+", r"\1\2REDACTED", out)
    for secret in secrets:
        if secret and len(secret) >= 6:
            out = out.replace(secret, "REDACTED")
    return out


def redact_obj(value, secrets):
    if isinstance(value, str):
        return redact_text(value, secrets)
    if isinstance(value, list):
        return [redact_obj(item, secrets) for item in value]
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if str(key).lower() in {"apikey", "token", "x-finnhub-token"}:
                continue
            cleaned[key] = redact_obj(item, secrets)
        return cleaned
    return value


def _get(url, params, secrets):
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    ctype = response.headers.get("content-type", "")
    if "json" in ctype or response.text.lstrip()[:1] in "{[":
        return redact_obj(response.json(), secrets)
    return redact_text(response.text, secrets)


def record(symbol="IBM"):
    fh_key = os.environ.get("FINNHUB_API_KEY", "").strip()
    av_key = os.environ.get("ALPHAVANTAGE_API_KEY", "").strip()
    if not fh_key or not av_key:
        print("Set FINNHUB_API_KEY and ALPHAVANTAGE_API_KEY in the environment. Nothing was written.", file=sys.stderr)
        return 2
    secrets = [fh_key, av_key]
    FH_DIR.mkdir(parents=True, exist_ok=True)
    AV_DIR.mkdir(parents=True, exist_ok=True)
    fh_calls = {
        "quote.json": ("https://finnhub.io/api/v1/quote", {"symbol": symbol}),
        "profile.json": ("https://finnhub.io/api/v1/stock/profile2", {"symbol": symbol}),
        "earnings.json": ("https://finnhub.io/api/v1/stock/earnings", {"symbol": symbol, "limit": 4}),
        "calendar.json": ("https://finnhub.io/api/v1/calendar/earnings", {"from": "2026-01-01", "to": "2026-01-15", "symbol": symbol}),
        "eps-estimate.json": ("https://finnhub.io/api/v1/stock/eps-estimate", {"symbol": symbol, "freq": "quarterly"}),
        "recommendation.json": ("https://finnhub.io/api/v1/stock/recommendation", {"symbol": symbol}),
        "peers.json": ("https://finnhub.io/api/v1/stock/peers", {"symbol": symbol}),
        "news.json": ("https://finnhub.io/api/v1/company-news", {"symbol": symbol, "from": "2026-01-01", "to": "2026-01-15"}),
        "ownership.json": ("https://finnhub.io/api/v1/stock/ownership", {"symbol": symbol, "limit": 3}),
        "financials.json": ("https://finnhub.io/api/v1/stock/financials-reported", {"symbol": symbol, "freq": "annual"}),
        "candle.json": ("https://finnhub.io/api/v1/stock/candle", {"symbol": symbol, "resolution": "D", "from": 1764547200, "to": 1767225600}),
        "transcripts.json": ("https://finnhub.io/api/v1/stock/transcripts/list", {"symbol": symbol}),
    }
    for name, (url, params) in fh_calls.items():
        body = _get(url, {**params, "token": fh_key}, secrets)
        (FH_DIR / name).write_text(json.dumps(body, indent=2) if not isinstance(body, str) else body)
    av_calls = {
        "global_quote.json": {"function": "GLOBAL_QUOTE", "symbol": symbol},
        "overview.json": {"function": "OVERVIEW", "symbol": symbol},
        "income.json": {"function": "INCOME_STATEMENT", "symbol": symbol},
        "balance.json": {"function": "BALANCE_SHEET", "symbol": symbol},
        "cashflow.json": {"function": "CASH_FLOW", "symbol": symbol},
        "earnings.json": {"function": "EARNINGS", "symbol": symbol},
        "estimates.json": {"function": "EARNINGS_ESTIMATES", "symbol": symbol},
        "news.json": {"function": "NEWS_SENTIMENT", "tickers": symbol},
        "daily.json": {"function": "TIME_SERIES_DAILY", "symbol": symbol},
        "transcript.json": {"function": "EARNINGS_CALL_TRANSCRIPT", "symbol": symbol, "quarter": "2024Q1"},
    }
    for name, params in av_calls.items():
        body = _get("https://www.alphavantage.co/query", {**params, "apikey": av_key}, secrets)
        (AV_DIR / name).write_text(json.dumps(body, indent=2) if not isinstance(body, str) else body)
    calendar = _get("https://www.alphavantage.co/query", {"function": "EARNINGS_CALENDAR", "symbol": symbol, "horizon": "3month", "apikey": av_key}, secrets)
    (AV_DIR / "earnings_calendar.csv").write_text(calendar if isinstance(calendar, str) else json.dumps(calendar))
    print(f"Wrote redacted fixtures for {symbol}.")
    return 0


if __name__ == "__main__":
    sys.exit(record(sys.argv[1] if len(sys.argv) > 1 else "IBM"))
