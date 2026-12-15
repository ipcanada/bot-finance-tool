"""Extra market-data commands for fin.py 1.5.0.

Imported by fin.py. Does not import fin at module level (callers pass helpers
or this module imports fin only inside a function, after fin has finished loading).
No API keys and no contact details are stored here.
"""
from __future__ import annotations

import calendar
import csv
import datetime as dt
import difflib
import io
import re
import xml.etree.ElementTree as ET
from collections import defaultdict

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
BOC_OBS = "https://www.bankofcanada.ca/valet/observations/{series}/json?recent={n}"
BLOCK_MARKERS = ("captcha", "just a moment", "access denied", "verifying your browser", "cf-browser-verification")

US_PRESET = ["DGS3MO", "DGS2", "DGS10", "DGS30", "T10Y2Y", "CPIAUCSL", "FEDFUNDS", "UNRATE"]
CA_PRESET = [
    ("boc", "V39079", "policy_rate"),
    ("boc", "BD.CDN.2YR.DQ.YLD", "bond_2y"),
    ("boc", "BD.CDN.5YR.DQ.YLD", "bond_5y"),
    ("boc", "BD.CDN.10YR.DQ.YLD", "bond_10y"),
    ("boc", "V41690973", "cpi"),
]
CPI_IDS = {"CPIAUCSL", "V41690973"}
OPEN_MARKET = {"P", "S"}
GRANT_CODES = {"A", "G"}
EXERCISE_CODES = {"M", "X"}

TIE_CONCEPTS = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "Revenue",
    ],
    "net_income": ["NetIncomeLoss", "ProfitLoss", "ProfitLossAttributableToOwnersOfParent"],
    "diluted_eps": ["EarningsPerShareDiluted", "DilutedEarningsLossPerShare"],
    "diluted_shares": [
        "WeightedAverageNumberOfDilutedSharesOutstanding",
        "WeightedAverageNumberOfDilutedSharesOutstandingBasicAndDiluted",
    ],
}
CREDIT_CONCEPTS = {
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "current_debt": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings", "CommercialPaper"],
    "interest_expense": ["InterestExpense"],
    "ebit": ["OperatingIncomeLoss"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "sti": ["ShortTermInvestments"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
}
MATURITY_CONCEPTS = [
    ("next_12_months", "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"),
    ("year_two", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo"),
    ("year_three", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree"),
    ("year_four", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour"),
    ("year_five", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive"),
    ("thereafter", "LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"),
]
SECTION_STARTS = {
    "risk": [r"item\s*1a\b.{0,80}risk factors"],
    "mdna": [
        r"item\s*7\b.{0,80}management.{0,20}discussion",
        r"item\s*2\b.{0,80}management.{0,20}discussion",
    ],
    "policies": [r"summary of significant accounting policies", r"significant accounting policies"],
    "segments": [r"segment information", r"reportable segment"],
}


def blocked_response(status, text):
    if status in (403, 406):
        return True
    sample = (text or "")[:4000].lower()
    return any(marker in sample for marker in BLOCK_MARKERS)


def filing_index_url(cik, accn):
    if not cik or not accn:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{str(accn).replace('-', '')}/{accn}-index.html"


def local_tag(tag):
    return tag.rsplit("}", 1)[-1] if tag else ""


def child_text(node, name):
    for el in node.iter():
        if local_tag(el.tag) == name and el.text and el.text.strip():
            return el.text.strip()
    return None


def parse_period_spec(spec):
    """Return (kind, fy, fp). kind is latest|match."""
    text = (spec or "latest").strip()
    if text.lower() == "latest":
        return "latest", None, None
    m = re.fullmatch(r"FY(\d{4})", text, re.I)
    if m:
        return "match", int(m.group(1)), "FY"
    m = re.fullmatch(r"Q([1-4])-(\d{4})", text, re.I)
    if m:
        return "match", int(m.group(2)), "Q" + m.group(1)
    m = re.fullmatch(r"(\d{4})Q([1-4])", text, re.I)
    if m:
        return "match", int(m.group(1)), "Q" + m.group(2)
    raise ValueError(f"period must be latest, FY2025, or Q3-2026, not {spec!r}")


def concept_rows(facts, names, forms=None):
    rows = []
    for taxonomy in ("us-gaap", "ifrs-full", "dei"):
        bucket = facts.get(taxonomy) or {}
        for name in names:
            node = bucket.get(name)
            if not node:
                continue
            for unit, arr in (node.get("units") or {}).items():
                for raw in arr:
                    form = raw.get("form")
                    if forms and form not in forms:
                        continue
                    rows.append({
                        "concept": name,
                        "taxonomy": taxonomy,
                        "unit": unit,
                        "val": raw.get("val"),
                        "start": raw.get("start"),
                        "end": raw.get("end"),
                        "fy": raw.get("fy"),
                        "fp": raw.get("fp"),
                        "form": form,
                        "filed": raw.get("filed"),
                        "accn": raw.get("accn"),
                        "frame": raw.get("frame"),
                    })
    return rows


def latest_instant(rows):
    inst = [r for r in rows if not r.get("start")]
    return _prefer_row(inst or rows)


def latest_annual(rows):
    annual = [r for r in rows if (r.get("fp") or "").upper() == "FY" and r.get("start")]
    return _prefer_row(annual or [r for r in rows if r.get("start")] or rows)


def _duration_days(row):
    start, end = row.get("start"), row.get("end")
    if not start or not end:
        return None
    try:
        return (dt.date.fromisoformat(end[:10]) - dt.date.fromisoformat(start[:10])).days
    except ValueError:
        return None


def _closest_duration(rows, fp):
    """Prefer a single quarter (~90 days) or a full year (~365). Drops year-to-date totals."""
    target = 365 if (fp or "").upper() == "FY" else 90 if (fp or "").upper().startswith("Q") else None
    if target is None or len(rows) < 2:
        return rows
    scored = [(abs((_duration_days(row) if _duration_days(row) is not None else 10**6) - target), row) for row in rows]
    best = min(gap for gap, _row in scored)
    return [row for gap, row in scored if gap == best]


def _same_period(rows):
    """Drop comparative columns. Later filings repeat prior years under the new fy tag; the current column has the latest end."""
    dated = [row for row in rows if row.get("end")]
    if not dated:
        return rows
    latest = max(row["end"] for row in dated)
    return [row for row in dated if row["end"] == latest]


def _prefer_row(rows):
    """Latest period-end 10-K/10-Q/20-F/40-F fact, else the latest row."""
    preferred = [r for r in rows if r.get("form") in {"10-K", "10-Q", "20-F", "40-F"} and r.get("end")]
    pool = preferred or [r for r in rows if r.get("end")]
    if not pool:
        return None
    pool = _closest_duration(_same_period(pool), (pool and max(pool, key=lambda r: r.get("end") or "").get("fp")))
    pool.sort(key=lambda r: (r.get("end") or "", r.get("filed") or ""), reverse=True)
    return pool[0]


def select_period_row(rows, spec):
    kind, fy, fp = parse_period_spec(spec)
    usable = [r for r in rows if r.get("val") is not None]
    if kind == "latest":
        return _prefer_row(usable)
    matched = [r for r in usable if r.get("fy") == fy and (r.get("fp") or "").upper() == fp]
    if not matched:
        return None
    matched = _closest_duration(_same_period(matched), fp)
    filed_forms = [r for r in matched if r.get("form") in {"10-K", "10-Q", "20-F", "40-F"}]
    pool = filed_forms or matched
    pool.sort(key=lambda r: r.get("filed") or "", reverse=True)
    return pool[0]


def attach_filing_links(cik, rows):
    for row in rows:
        row["filing_url"] = filing_index_url(cik, row.get("accn"))
    return rows


def group_by_period(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.get("end") or ""].append(row)
    return [{"end": end, "values": values} for end, values in sorted(grouped.items(), reverse=True)]


def gap_pct(edgar, other):
    if edgar in (None, 0) or other is None:
        return None
    try:
        return abs(float(other) - float(edgar)) / abs(float(edgar)) * 100.0
    except (TypeError, ValueError):
        return None


def compare_pair(edgar, other, line):
    gap = gap_pct(edgar, other)
    return {
        "line": line,
        "edgar": edgar,
        "yahoo": other,
        "gap_pct": None if gap is None else round(gap, 2),
        "flag": bool(gap is not None and gap > 2),
        "wins": "edgar",
    }


def _norm_line(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def yahoo_line(row, candidates):
    folded = {_norm_line(k): v for k, v in (row or {}).items()}
    for cand in candidates:
        if cand in folded and folded[cand] not in (None, ""):
            try:
                return float(folded[cand])
            except (TypeError, ValueError):
                continue
    return None


YAHOO_LINES = {
    "revenue": ["totalrevenue", "operatingrevenue"],
    "net_income": ["netincome", "netincomecommonstockholders"],
    "diluted_eps": ["dilutedeps"],
    "diluted_shares": ["dilutedaverageshares", "dilutedaveragesharesoutstanding"],
}


def match_yahoo_column(columns, end):
    """columns: list of (date_str, row_dict). Pick the column closest to end within 5 days."""
    if not end:
        return None
    target = dt.date.fromisoformat(end[:10])
    best = None
    best_days = 99
    for date_str, row in columns:
        try:
            day = dt.date.fromisoformat(str(date_str)[:10])
        except ValueError:
            continue
        delta = abs((day - target).days)
        if delta < best_days:
            best_days = delta
            best = row
    return best if best_days <= 5 else None


def dataframe_columns(df):
    """yfinance statement -> [(YYYY-MM-DD, {line: value})], newest first if the frame is."""
    out = []
    if df is None:
        return out
    for col in df.columns:
        date_str = col.date().isoformat() if hasattr(col, "date") else str(col)[:10]
        row = {}
        for idx, val in df[col].items():
            row[str(idx)] = None if val is None or (isinstance(val, float) and val != val) else val
        out.append((date_str, row))
    return out


def parse_form4(xml_text):
    root = ET.fromstring(xml_text)
    owner = None
    role_bits = []
    for el in root.iter():
        tag = local_tag(el.tag)
        if tag == "rptOwnerName" and el.text:
            owner = el.text.strip()
        elif tag == "officerTitle" and el.text and el.text.strip():
            role_bits.append(el.text.strip())
        elif tag == "isDirector" and (el.text or "").strip() in {"1", "true", "True"}:
            role_bits.append("director")
        elif tag == "isOfficer" and (el.text or "").strip() in {"1", "true", "True"}:
            role_bits.append("officer")
        elif tag == "isTenPercentOwner" and (el.text or "").strip() in {"1", "true", "True"}:
            role_bits.append("10% owner")
    txns = []
    for el in root.iter():
        tag = local_tag(el.tag)
        if tag not in {"nonDerivativeTransaction", "derivativeTransaction"}:
            continue
        code = _nested(el, "transactionCode")
        shares = _num(_nested(el, "transactionShares"))
        price = _num(_nested(el, "transactionPricePerShare"))
        acquired = _nested(el, "transactionAcquiredDisposedCode")
        after = _num(_nested(el, "sharesOwnedFollowingTransaction"))
        date = None
        for node in el.iter():
            if local_tag(node.tag) == "transactionDate":
                date = _nested(node, "value") or (node.text or "").strip() or date
        value = round(shares * price, 2) if shares is not None and price is not None else None
        txns.append({
            "kind": "derivative" if tag == "derivativeTransaction" else "non_derivative",
            "date": date,
            "code": code,
            "acquired_disposed": acquired,
            "shares": shares,
            "price": price,
            "value": value,
            "holdings_after": after,
            "open_market": code in OPEN_MARKET,
            "grant": code in GRANT_CODES,
            "exercise": code in EXERCISE_CODES,
        })
    return {"insider": owner or "unknown", "role": ", ".join(dict.fromkeys(role_bits)), "transactions": txns}


def _nested(node, name):
    for el in node.iter():
        if local_tag(el.tag) == name:
            text = (el.text or "").strip()
            if text:
                return text
            for child in list(el):
                if local_tag(child.tag) == "value" and child.text:
                    return child.text.strip()
    return None


def _num(text):
    if text in (None, ""):
        return None
    try:
        return float(str(text).replace(",", ""))
    except ValueError:
        return None


def summarize_insider(transactions):
    buys = sells = grants = exercises = 0
    buy_val = sell_val = 0.0
    for txn in transactions:
        code = txn.get("code")
        value = txn.get("value") or 0.0
        if code == "P":
            buys += 1
            buy_val += value
        elif code == "S":
            sells += 1
            sell_val += value
        elif code in GRANT_CODES:
            grants += 1
        elif code in EXERCISE_CODES:
            exercises += 1
    return {
        "open_market_buys": buys,
        "open_market_buy_value": round(buy_val, 2),
        "open_market_sells": sells,
        "open_market_sell_value": round(sell_val, 2),
        "net_open_market_value": round(buy_val - sell_val, 2),
        "grants": grants,
        "exercises": exercises,
    }


def parse_13f_infotable(xml_text):
    root = ET.fromstring(xml_text)
    rows = []
    for el in root.iter():
        if local_tag(el.tag) not in {"infoTable", "infotable"}:
            continue
        rows.append({
            "name": child_text(el, "nameOfIssuer"),
            "class": child_text(el, "titleOfClass"),
            "cusip": child_text(el, "cusip"),
            "value_usd_thousands": _num(child_text(el, "value")),
            "shares": _num(child_text(el, "sshPrnamt")),
            "put_call": child_text(el, "putCall"),
        })
    rows.sort(key=lambda r: r.get("value_usd_thousands") or 0, reverse=True)
    return rows


def holdings_changes(current, prior):
    prior_map = {(r.get("cusip") or r.get("name")): r for r in prior}
    changes = []
    for row in current:
        key = row.get("cusip") or row.get("name")
        old = prior_map.get(key)
        old_shares = (old or {}).get("shares") or 0
        new_shares = row.get("shares") or 0
        changes.append({
            **row,
            "prior_shares": old.get("shares") if old else None,
            "share_change": None if old is None else new_shares - old_shares,
            "prior_value_usd_thousands": old.get("value_usd_thousands") if old else None,
        })
    return changes


def parse_fred_csv(text, series):
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        raw = row.get(series) or row.get(series.upper())
        if raw in (None, "", "."):
            continue
        date = row.get("observation_date") or row.get("DATE") or row.get("date")
        val = _num(raw)
        if date and val is not None:
            rows.append((date[:10], val))
    rows.sort()
    return rows


def parse_boc_json(payload, series):
    rows = []
    for obs in payload.get("observations") or []:
        cell = (obs.get(series) or {})
        val = _num(cell.get("v") if isinstance(cell, dict) else None)
        if obs.get("d") and val is not None:
            rows.append((obs["d"][:10], val))
    rows.sort()
    return rows


def _value_on_or_before(rows, day):
    chosen = None
    for date, val in rows:
        if dt.date.fromisoformat(date) <= day:
            chosen = (date, val)
        else:
            break
    return chosen


def series_snapshot(rows, *, cpi=False):
    if not rows:
        return None
    end_date, latest = rows[-1]
    end = dt.date.fromisoformat(end_date)
    out = {"date": end_date, "value": latest, "changes": {}}
    for label, days in (("1m", 30), ("3m", 91), ("12m", 365)):
        prior = _value_on_or_before(rows, end - dt.timedelta(days=days))
        if not prior or prior[1] in (None, 0):
            out["changes"][label] = None
            continue
        if cpi:
            out["changes"][label] = round((latest / prior[1] - 1) * 100, 2)
        else:
            out["changes"][label] = round(latest - prior[1], 4)
    return out


def curve_slope(snapshots, long_key, short_key):
    long_v = (snapshots.get(long_key) or {}).get("value")
    short_v = (snapshots.get(short_key) or {}).get("value")
    if long_v is None or short_v is None:
        return None
    return round(long_v - short_v, 4)


def normalize_ws(text):
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text or "")
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def extract_section(text, section):
    """Cut one section out of filing text. Prefer the longest match so a table-of-contents hit loses to the body."""
    lowered = (text or "").lower()
    best = None
    for pat in SECTION_STARTS[section]:
        for match in re.finditer(pat, lowered, re.S):
            rest = text[match.start():]
            nxt = re.search(r"\n\s*item\s+\d+[a-z]?\b", rest[80:], re.I)
            chunk = rest[:80 + nxt.start()] if nxt else rest[:80000]
            if best is None or len(chunk) > len(best):
                best = chunk
    if not best or len(best.strip()) < 80:
        return None
    return best.strip()


def paragraphs(text):
    return [p.strip() for p in re.split(r"\n\s*\n", text or "") if len(p.strip()) > 40]


def paragraph_diff(old_text, new_text):
    old_p, new_p = paragraphs(old_text), paragraphs(new_text)
    used = set()
    changed, removed, added = [], [], []
    for i, src in enumerate(old_p):
        best_j, best = None, 0.0
        for j, dst in enumerate(new_p):
            if j in used:
                continue
            score = difflib.SequenceMatcher(None, src, dst).ratio()
            if score > best:
                best, best_j = score, j
        if best_j is None or best < 0.55:
            removed.append({"text": src[:800], "similarity": round(best, 3)})
            continue
        used.add(best_j)
        if best < 0.98:
            changed.append({"old": src[:800], "new": new_p[best_j][:800], "similarity": round(best, 3)})
    for j, dst in enumerate(new_p):
        if j not in used:
            added.append({"text": dst[:800]})
    return {
        "added": added[:30],
        "removed": removed[:30],
        "changed": changed[:30],
        "counts": {"added": len(added), "removed": len(removed), "changed": len(changed)},
    }


def credit_metrics(values, rate_shock_bps=None):
    """values: {key: number or None}. Capex is treated as a cash outflow."""
    debt = (values.get("long_term_debt") or 0) + (values.get("current_debt") or 0)
    cash = (values.get("cash") or 0) + (values.get("sti") or 0)
    ebit = values.get("ebit")
    da = values.get("da") or 0
    ebitda = None if ebit is None else ebit + da
    interest = values.get("interest_expense")
    ocf = values.get("ocf")
    capex = values.get("capex")
    fcf = None
    if ocf is not None and capex is not None:
        fcf = ocf - abs(capex)
    net_lev = None
    if ebitda not in (None, 0):
        net_lev = round((debt - cash) / ebitda, 3)
    coverage = None
    if interest not in (None, 0) and ebit is not None:
        coverage = round(ebit / abs(interest), 3)
    shocked = None
    assumption = None
    if rate_shock_bps is not None:
        floating = values.get("maturity_next_12_months")
        if floating is None:
            assumption = "Rate shock was not applied: the next-twelve-months maturity concept was not reported."
        elif interest is None or ebit is None:
            assumption = "Rate shock was not applied: EBIT or interest expense was missing."
        else:
            extra = floating * (float(rate_shock_bps) / 10000.0)
            new_interest = abs(interest) + extra
            shocked = None if new_interest == 0 else round(ebit / new_interest, 3)
            assumption = (
                "Rate shock assumes only debt maturing in the next twelve months reprices, "
                f"by {rate_shock_bps:g} basis points. The rest of the debt keeps the reported interest expense. "
                "This is not a split of floating versus fixed rate debt."
            )
    return {
        "total_debt": debt or None,
        "cash_and_sti": cash or None,
        "ebitda": ebitda,
        "fcf": fcf,
        "net_leverage": net_lev,
        "interest_coverage": coverage,
        "interest_coverage_rate_shock": shocked,
        "rate_shock_assumption": assumption,
    }


def parse_since(text):
    m = re.fullmatch(r"(\d+)\s*([dw])", (text or "7d").strip().lower())
    if not m:
        raise ValueError("--since must look like 7d or 2w")
    n = int(m.group(1))
    return n * 7 if m.group(2) == "w" else n


def _as_date(value):
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value).strip()
    if not text or text.lower() in {"nat", "none", "nan"}:
        return None
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


def _reported_eps(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, str) and value.strip().lower() in {"", "nan", "none", "-", "n/a"}:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _quarter_end_months(fye_month):
    months = set()
    month = int(fye_month)
    for _ in range(4):
        months.add(month)
        month = ((month - 4) % 12) + 1
    return months


def latest_quarter_end(announce, fye_month):
    """Latest fiscal quarter-end strictly before the earnings announcement."""
    months = _quarter_end_months(fye_month)
    day = announce
    for _ in range(130):
        day -= dt.timedelta(days=1)
        if day.month in months and day.day == calendar.monthrange(day.year, day.month)[1]:
            return day
    return None


def fiscal_quarter_label(announce, fye_month=12):
    """YYYYQn for the fiscal quarter an earnings date is reporting.

    Q4 ends in the fiscal-year-end month. The year is the calendar year in which
    that fiscal year ends. A December year end makes the label a calendar quarter.
    """
    month = int(fye_month) if int(fye_month) in range(1, 13) else 12
    end = latest_quarter_end(announce, month)
    if end is None:
        return None
    fy_start = month % 12 + 1
    quarter = ((end.month - fy_start) % 12) // 3 + 1
    fiscal_year = end.year + 1 if end.month > month else end.year
    return f"{fiscal_year}Q{quarter}"


def reported_quarter_candidates(records, today, fye_month=12):
    """Newest past earnings dates that have a reported EPS, as quarter labels.

    Future dates and rows without a reported EPS are ignored. At most two
    labels are returned: the latest, then the one before it.
    """
    found = []
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        day = None
        eps = None
        for key, val in rec.items():
            name = str(key).strip().lower().replace("_", " ")
            if name in {"earnings date", "index", "date"} and day is None:
                day = _as_date(val)
            elif name in {"reported eps", "eps actual"} and eps is None:
                eps = _reported_eps(val)
        if day is None or eps is None or day > today:
            continue
        label = fiscal_quarter_label(day, fye_month)
        if label:
            found.append((day, label))
    found.sort(key=lambda item: item[0], reverse=True)
    out = []
    seen = set()
    for day, label in found:
        if label in seen:
            continue
        seen.add(label)
        out.append({"date": day.isoformat(), "quarter": label})
        if len(out) == 2:
            break
    return out


def price_move(closes):
    """closes: list of (date, close) ascending. Return pct from first to last."""
    if len(closes) < 2 or not closes[0][1]:
        return None
    return round((closes[-1][1] / closes[0][1] - 1) * 100, 2)


def flag_watch_row(row, move_pct):
    flags = []
    move = row.get("price_move_pct")
    if move is not None and abs(move) >= move_pct:
        flags.append(f"price move {move}%")
    seen = set()
    for filing in row.get("filings") or []:
        form = (filing.get("form") or "").upper()
        label = None
        for prefix in ("8-K", "10-Q", "10-K", "SC 13D", "SC 13G"):
            if form.startswith(prefix):
                label = prefix
                break
        if label and label not in seen:
            seen.add(label)
            flags.append(label)
    if row.get("form4_count"):
        flags.append(f"form 4 x{row['form4_count']}")
    return flags


def trading_days_between(as_of, today):
    """Weekdays strictly after as_of's date, up to and including today."""
    if isinstance(as_of, str):
        as_of = dt.datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=dt.timezone.utc)
    today_d = today.date() if isinstance(today, dt.datetime) else today
    cur = as_of.date()
    n = 0
    while cur < today_d:
        cur += dt.timedelta(days=1)
        if cur.weekday() < 5:
            n += 1
    return n
