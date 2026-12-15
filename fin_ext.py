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
INDEX_IDS = {"CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE", "V41690973"}
CPI_IDS = INDEX_IDS
FRED_ALIASES = {"FXUSDCAD": "DEXCAUS"}
VALUE_DOLLARS_SINCE = "2023-01-03"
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
    "current_debt": ["LongTermDebtCurrent", "DebtCurrent"],
    "interest_expense": [
        "InterestExpense",
        "InterestExpenseNonoperating",
        "InterestExpenseDebt",
        "InterestAndDebtExpense",
        "InterestExpenseNet",
        "InterestExpenseBorrowings",
        "FinanceCosts",
        "InterestPaidNet",
    ],
    "commercial_paper": ["CommercialPaper"],
    "short_term_borrowings": ["ShortTermBorrowings"],
    "marketable_current": ["MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent"],
    "marketable_noncurrent": ["MarketableSecuritiesNoncurrent", "AvailableForSaleSecuritiesNoncurrent", "LongTermInvestments"],
    "lease_current": ["OperatingLeaseLiabilityCurrent", "FinanceLeaseLiabilityCurrent"],
    "lease_noncurrent": ["OperatingLeaseLiabilityNoncurrent", "FinanceLeaseLiabilityNoncurrent", "OperatingLeaseLiability", "FinanceLeaseLiability"],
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
    if edgar is None or other is None:
        return {
            "line": line,
            "edgar": edgar,
            "yahoo": other,
            "gap_pct": None,
            "flag": None,
            "compared": False,
            "wins": "edgar" if edgar is not None else None,
        }
    gap = gap_pct(edgar, other)
    return {
        "line": line,
        "edgar": edgar,
        "yahoo": other,
        "gap_pct": None if gap is None else round(gap, 2),
        "flag": bool(gap is not None and gap > 2),
        "compared": True,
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


_PLAN_10B5 = re.compile(r"10b5\s*[-‐‑–—]?\s*1", re.I)


def _xml_id(el):
    for key, val in el.attrib.items():
        if key == "id" or key.endswith("}id"):
            return val
    return None


def _mentions_10b5(text):
    return bool(_PLAN_10B5.search(text or ""))


def parse_form4(xml_text):
    root = ET.fromstring(xml_text)
    owner = None
    role_bits = []
    footnotes = {}
    remarks = []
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
        elif tag == "footnote":
            text = "".join(el.itertext()).strip()
            fid = _xml_id(el)
            if fid and text:
                footnotes[fid] = text
        elif tag == "remarks":
            text = "".join(el.itertext()).strip()
            if text:
                remarks.append(text)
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
        aff = _nested(el, "aff10b5One")
        refs = []
        local_notes = []
        for node in el.iter():
            kind = local_tag(node.tag)
            if kind == "footnoteId":
                rid = _xml_id(node)
                if rid:
                    refs.append(rid)
            elif kind == "footnote":
                local_notes.append("".join(node.itertext()).strip())
        planned = (
            str(aff or "").strip().lower() in {"1", "true"}
            or any(_mentions_10b5(footnotes.get(rid, "")) for rid in refs)
            or any(_mentions_10b5(note) for note in local_notes)
            or any(_mentions_10b5(note) for note in remarks)
        )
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
            "tax_withholding": code == "F",
            "rule_10b5_1": planned,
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
    buys = sells = grants = exercises = withholding = planned = 0
    buy_val = sell_val = withhold_val = 0.0
    for txn in transactions:
        code = txn.get("code")
        value = txn.get("value") or 0.0
        if code == "P":
            buys += 1
            buy_val += value
        elif code == "S":
            sells += 1
            sell_val += value
        elif code == "F":
            withholding += 1
            withhold_val += value
        elif code in GRANT_CODES:
            grants += 1
        elif code in EXERCISE_CODES:
            exercises += 1
        if txn.get("rule_10b5_1"):
            planned += 1
    return {
        "open_market_buys": buys,
        "open_market_buy_value": round(buy_val, 2),
        "open_market_sells": sells,
        "open_market_sell_value": round(sell_val, 2),
        "net_open_market_value": round(buy_val - sell_val, 2),
        "grants": grants,
        "exercises": exercises,
        "tax_withholding": withholding,
        "tax_withholding_value": round(withhold_val, 2),
        "rule_10b5_1": planned,
    }


def value_units_for_filing(filed):
    """13F values are dollars for filings on or after 2023-01-03, thousands before that."""
    if filed and str(filed)[:10] >= VALUE_DOLLARS_SINCE:
        return "value_usd", "dollars"
    if filed:
        return "value_usd_thousands", "thousands"
    return "value_usd", "dollars_assumed"


def _position_value(row):
    if row.get("value_usd") is not None:
        return row.get("value_usd")
    return row.get("value_usd_thousands")


def parse_13f_infotable(xml_text, filed=None):
    root = ET.fromstring(xml_text)
    key, units = value_units_for_filing(filed)
    rows = []
    for el in root.iter():
        if local_tag(el.tag) not in {"infoTable", "infotable"}:
            continue
        rows.append({
            "name": child_text(el, "nameOfIssuer"),
            "class": child_text(el, "titleOfClass"),
            "cusip": child_text(el, "cusip"),
            key: _num(child_text(el, "value")),
            "value_units": units,
            "shares": _num(child_text(el, "sshPrnamt")),
            "put_call": child_text(el, "putCall"),
        })
    rows.sort(key=lambda r: _position_value(r) or 0, reverse=True)
    return rows


def holdings_changes(current, prior):
    prior_map = {(r.get("cusip") or r.get("name")): r for r in prior}
    changes = []
    for row in current:
        key = row.get("cusip") or row.get("name")
        old = prior_map.get(key)
        old_shares = (old or {}).get("shares") or 0
        new_shares = row.get("shares") or 0
        change = {
            **row,
            "prior_shares": old.get("shares") if old else None,
            "share_change": None if old is None else new_shares - old_shares,
        }
        if old and old.get("value_usd") is not None:
            change["prior_value_usd"] = old.get("value_usd")
        elif old and old.get("value_usd_thousands") is not None:
            change["prior_value_usd_thousands"] = old.get("value_usd_thousands")
        changes.append(change)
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


def series_snapshot(rows, *, index=False, cpi=False):
    index = index or cpi
    if not rows:
        return None
    end_date, latest = rows[-1]
    end = dt.date.fromisoformat(end_date)
    out = {"date": end_date, "value": latest, "value_kind": "index" if index else "level", "changes": {}}
    for label, days in (("1m", 30), ("3m", 91), ("12m", 365)):
        prior = _value_on_or_before(rows, end - dt.timedelta(days=days))
        if not prior or prior[1] in (None, 0):
            out["changes"][label] = None
            continue
        if index:
            out["changes"][label] = round((latest / prior[1] - 1) * 100, 2)
        else:
            out["changes"][label] = round(latest - prior[1], 4)
    if index:
        out["yoy_pct"] = out["changes"].get("12m")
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


ITEM_HEAD = re.compile(r"(?im)^[ \t]{0,3}item\s+(\d+[a-z]?)\b[.\):\s\-–—]*([^\n]{0,160})")
NOTE_HEAD = re.compile(
    r"(?im)^[ \t]{0,3}(?:note\s+\d+\b|item\s+\d+[a-z]?\b|segment information|reportable segments?|(?:summary of )?significant accounting policies)\b[^\n]{0,80}"
)


def item_spans(text):
    """Item headings bounded by the next item heading. Clustered or dotted lines are the table of contents."""
    matches = list(ITEM_HEAD.finditer(text or ""))
    spans = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else min(len(text), match.start() + 80000)
        title = (match.group(2) or "").strip()
        heading = match.group(0)
        toc = bool(re.search(r"\.{4,}", heading)) or bool(re.search(r"\b\d{1,3}\s*$", title) and (end - match.start()) < 280)
        spans.append({"item": match.group(1).lower(), "title": title, "start": match.start(), "end": end, "toc": toc})
    return spans


def _span_text(text, span):
    if not span:
        return ""
    return (text or "")[span["start"]:span["end"]].strip()


def _pick_item(spans, item):
    cands = [span for span in spans if span["item"] == item and not span["toc"]]
    if not cands:
        return None
    return max(cands, key=lambda span: span["end"] - span["start"])


def _looks_like_sales_table(body):
    lines = (body or "").splitlines()
    rest = "\n".join(lines[1:]) if len(lines) > 1 else (body or "")
    low = rest.lower()
    if "revenue recognition" in low or "recognized when" in low:
        return False
    digits = sum(ch.isdigit() for ch in rest)
    letters = sum(ch.isalpha() for ch in rest)
    return "net sales" in low and letters > 0 and digits > letters * 0.2


def _looks_like_other_section(body, section):
    head = (body or "")[:600].lower()
    if section == "mdna" and "risk factor" in head and "management" not in head:
        return "looks like risk factors"
    if section == "risk" and "management's discussion" in head and "risk factor" not in head:
        return "looks like MD&A"
    if section == "policies" and _looks_like_sales_table(body):
        return "looks like a product sales table"
    if section == "segments":
        if body.lower().count("segment") < 2:
            return "segment keywords are missing"
        if "management's discussion" in head or "management’s discussion" in head:
            return "looks like MD&A"
    if section == "policies" and "accounting polic" not in body.lower() and "revenue recognition" not in body.lower():
        return "accounting policy keywords are missing"
    return None


def _section_result(body, section):
    body = (body or "").strip()
    if len(body) < 80:
        return {"found": False, "confidence": "low", "reason": "heading not found or section too short", "text": body or None}
    reason = _looks_like_other_section(body, section)
    if reason:
        return {"found": False, "confidence": "low", "reason": reason, "text": body[:400]}
    head = body[:500].lower()
    expected = {
        "risk": ("risk factor", "risk factors"),
        "mdna": ("management", "discussion"),
        "policies": ("accounting polic", "revenue recognition"),
        "segments": ("segment",),
    }[section]
    confidence = "high" if any(token in head for token in expected) else "medium"
    if section == "policies" and body.count("\n\n") < 1 and len(body) > 1500:
        confidence = "medium"
    if section == "segments" and len(body) > 12000:
        confidence = "medium"
    return {"found": True, "confidence": confidence, "text": body}


_NOTE_TITLE = re.compile(r"(?im)^[ \t]{0,3}(?:note\s+\d+[a-z]?\b[.\):\s\-–—]*|item\s+\d+[a-z]?\b)")
_POLICY_TITLE = re.compile(r"(?im)^[ \t]{0,3}(?:note\s+\d+[a-z]?\b[.\):\s\-–—]*)?(?:summary of )?significant accounting policies\s*$")
_SEGMENT_TITLE = re.compile(r"(?im)^[ \t]{0,3}(?:note\s+\d+[a-z]?\b[.\):\s\-–—]*)?(?:segment information(?: and geographic data)?|reportable segments?)\s*$")


def _note_slice(text, start, end, section):
    window = (text or "")[start:end]
    title = _POLICY_TITLE if section == "policies" else _SEGMENT_TITLE
    match = title.search(window)
    if not match:
        return ""
    rest = window[match.start():]
    nxt = _NOTE_TITLE.search(rest, match.end() - match.start() + 1)
    # The title itself matches _NOTE_TITLE, so start the next search after this heading line.
    line_end = rest.find("\n")
    if line_end == -1:
        line_end = len(rest)
    nxt = _NOTE_TITLE.search(rest, line_end + 1)
    if nxt:
        rest = rest[:nxt.start()]
    return rest.strip()


def _spans_overlap(a, b):
    if not a or not b:
        return False
    return a["start"] < b["end"] and b["start"] < a["end"] and abs(a["start"] - b["start"]) < 80


def extract_sections(text, form="10-K"):
    """Item 1A, MD&A, accounting policies, and segments, skipping the table of contents."""
    form_name = (form or "10-K").upper()
    spans = item_spans(text or "")
    mdna_item = "2" if form_name.startswith("10-Q") else "7"
    notes_item = "1" if form_name.startswith("10-Q") else "8"
    risk = _pick_item(spans, "1a")
    mdna = _pick_item(spans, mdna_item)
    notes = _pick_item(spans, notes_item)
    notes_start = notes["start"] if notes else 0
    notes_end = notes["end"] if notes else len(text or "")
    policies = _note_slice(text or "", notes_start, notes_end, "policies")
    segments = _note_slice(text or "", notes_start, notes_end, "segments")
    if _spans_overlap(risk, mdna):
        mdna = None
        mdna_body = ""
    else:
        mdna_body = _span_text(text, mdna)
    out = {
        "risk": _section_result(_span_text(text, risk), "risk"),
        "mdna": _section_result(mdna_body, "mdna"),
        "policies": _section_result(policies, "policies"),
        "segments": _section_result(segments, "segments"),
    }
    if risk and mdna is None and form_name.startswith("10-K"):
        out["mdna"] = {"found": False, "confidence": "low", "reason": "overlaps Item 1A or Item 7 was not found", "text": None}
    risk_text = (out["risk"].get("text") or "")[:400]
    mdna_text = (out["mdna"].get("text") or "")[:400]
    if out["mdna"].get("found") and risk_text and mdna_text and risk_text == mdna_text:
        out["mdna"] = {"found": False, "confidence": "low", "reason": "same text as risk factors", "text": mdna_text}
    return out


def extract_section(text, section, form="10-Q"):
    """One section's text, or None when it was not found. Prefer extract_sections for confidence."""
    found = extract_sections(text, form).get(section) or {}
    if not found.get("found"):
        return None
    return found.get("text")


_HEADING_LINE = re.compile(
    r"(?i)^(item\s+\d+[a-z]?\.?(?:\s+\S+){0,8}|note\s+\d+[a-z]?\.?(?:\s+\S+){0,8}|(?:summary of )?significant accounting policies|segment information(?: and geographic data)?|reportable segments?)$"
)


def _is_heading_line(line):
    text = (line or "").strip()
    if not text or len(text) > 120:
        return False
    return bool(_HEADING_LINE.match(text))


def paragraphs(text):
    """Blank lines separate paragraphs. A heading line is its own block, not glued to the body."""
    blocks = []
    for chunk in re.split(r"\n\s*\n", text or ""):
        lines = [line.strip() for line in chunk.split("\n") if line.strip()]
        body = []
        for line in lines:
            if _is_heading_line(line):
                if body:
                    blocks.append(" ".join(body))
                    body = []
                blocks.append(line)
            else:
                body.append(line)
        if body:
            blocks.append(" ".join(body))
    return [block for block in blocks if _is_heading_line(block) or len(block) > 40]


def paragraph_diff(old_text, new_text, limit=30):
    old_p, new_p = paragraphs(old_text), paragraphs(new_text)
    used = set()
    changed, removed, added = [], [], []
    for src in old_p:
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
    counts = {"added": len(added), "removed": len(removed), "changed": len(changed)}
    cap = max(int(limit or 0), 0)
    truncated = any(counts[key] > cap for key in counts)
    return {
        "added": added[:cap],
        "removed": removed[:cap],
        "changed": changed[:cap],
        "counts": counts,
        "truncated": truncated,
        "limit": cap,
    }


def _sum_present(values, keys):
    present = [values.get(key) for key in keys if values.get(key) is not None]
    if not present:
        return None
    return sum(present)


def parse_bps_list(text):
    if text is None or text == "":
        return None
    if isinstance(text, (int, float)):
        return [float(text)]
    return [float(part.strip()) for part in str(text).split(",") if part.strip()]


def credit_metrics(values, rate_shock_bps=None, floating_share=None, floating_source=None):
    """values: {key: number or None}. Capex is treated as a cash outflow.

    total_debt includes commercial paper and short-term borrowings. Lease
    liabilities are separate. Cash includes current marketable securities.
    """
    debt, debt_source, debt_partial = resolve_total_debt(values, values.get("maturity_ladder"))
    leases = _sum_present(values, ("lease_current", "lease_noncurrent"))
    cash = _sum_present(values, ("cash", "sti", "marketable_current"))
    ebit = values.get("ebit")
    da = values.get("da") or 0
    ebitda = None if ebit is None else ebit + (da or 0)
    if ebit is None:
        ebitda = None
    interest = values.get("interest_expense")
    ocf = values.get("ocf")
    capex = values.get("capex")
    fcf = None
    if ocf is not None and capex is not None:
        fcf = ocf - abs(capex)
    net_lev = None
    leverage_note = None
    if debt_partial:
        leverage_note = "net_leverage is null because debt_partial is true: the debt total is incomplete or does not reconcile to the maturity ladder within 10%, so it is not presented as a clean ratio."
    elif ebitda not in (None, 0) and debt is not None and cash is not None:
        net_lev = round((debt - cash) / ebitda, 3)
    elif ebitda not in (None, 0) and debt is not None:
        net_lev = round(debt / ebitda, 3)
    coverage = None
    if interest not in (None, 0) and ebit is not None:
        coverage = round(ebit / abs(interest), 3)
    shocks_in = parse_bps_list(rate_shock_bps)
    shocked = None
    assumption = None
    rate_shocks = []
    if shocks_in:
        maturity = values.get("maturity_next_12_months")
        if debt_partial and floating_share is not None:
            base = None
            assumption = "Rate shock was not applied to total debt because debt_partial is true and that total is not a clean figure."
        elif floating_share is not None and debt is not None:
            base = debt * float(floating_share)
            assumption = (
                f"Rate shock reprices {float(floating_share):.0%} of total debt"
                + (f" ({floating_source})." if floating_source else " (floating share supplied for this run).")
                + " The rest keeps the reported interest expense."
            )
        elif maturity is not None:
            base = maturity
            assumption = (
                "No variable-rate share was tagged. The listed basis points reprice only debt maturing in the next twelve months. "
                "The rest of the debt keeps the reported interest expense."
            )
        else:
            base = None
            assumption = "Rate shock was not applied: no variable-rate share was tagged and the next-twelve-months maturity was missing."
        if base is None or interest is None or ebit is None:
            if interest is None or ebit is None:
                assumption = "Rate shock was not applied: EBIT or interest expense was missing for this period."
        else:
            for bps in shocks_in:
                extra = base * (float(bps) / 10000.0)
                new_interest = abs(interest) + extra
                coverage_bps = None if new_interest == 0 else round(ebit / new_interest, 3)
                rate_shocks.append({"bps": bps, "repriced_principal": round(base, 2), "interest_coverage": coverage_bps})
            if len(rate_shocks) == 1:
                shocked = rate_shocks[0]["interest_coverage"]
    return {
        "total_debt": debt,
        "debt_source": debt_source,
        "debt_partial": debt_partial,
        "interest_source": values.get("interest_source"),
        "floating_share_source": floating_source,
        "lease_liabilities": leases,
        "total_debt_incl_leases": None if debt is None and leases is None else (debt or 0) + (leases or 0),
        "cash_and_sti": cash,
        "marketable_noncurrent": values.get("marketable_noncurrent"),
        "ebitda": ebitda,
        "fcf": fcf,
        "net_leverage": net_lev,
        "net_leverage_note": leverage_note,
        "interest_coverage": coverage,
        "interest_coverage_rate_shock": shocked,
        "rate_shocks": rate_shocks or None,
        "rate_shock_assumption": assumption,
    }


def fact_for_end(rows, end, fp_hint=None):
    """A fact for this period end only. Comparative columns filed later are a different end."""
    if not end:
        return None
    same = [row for row in rows if (row.get("end") or "")[:10] == end[:10] and row.get("val") is not None]
    if not same:
        return None
    if fp_hint:
        same = _closest_duration(same, fp_hint)
    forms = [row for row in same if row.get("form") in {"10-K", "10-Q", "20-F", "40-F", "TTM"}]
    pool = forms or same
    pool.sort(key=lambda row: row.get("filed") or "", reverse=True)
    return pool[0]


def first_fact_for_end(facts, names, end, fp_hint=None):
    for name in names:
        row = fact_for_end(concept_rows(facts, [name]), end, fp_hint)
        if row:
            return row
    return None


def latest_fy_end(facts):
    for names in (TIE_CONCEPTS["revenue"], CREDIT_CONCEPTS["ebit"], TIE_CONCEPTS["net_income"]):
        rows = [row for row in concept_rows(facts, names, {"10-K", "20-F", "40-F"}) if (row.get("fp") or "").upper() == "FY"]
        if not rows:
            continue
        current = _same_period(rows)
        current = _closest_duration(current, "FY")
        if current:
            return current[0]["end"][:10]
    return None


def _band_fact(group, low, high):
    cands = []
    for row in group:
        days = _duration_days(row)
        if days is not None and low <= days <= high and row.get("val") is not None and row.get("end"):
            cands.append(row)
    if not cands:
        return None
    cands.sort(key=lambda row: ((row.get("end") or ""), (row.get("filed") or "")), reverse=True)
    top = cands[0]["end"]
    same = [row for row in cands if row["end"] == top]
    same.sort(key=lambda row: row.get("filed") or "", reverse=True)
    return same[0]


def discrete_quarters(rows):
    """Turn year-to-date facts into single quarters. Q2 = H1 minus Q1, Q4 = FY minus the nine-month total."""
    by_start = defaultdict(list)
    for row in rows:
        if row.get("start") and row.get("end") and row.get("val") is not None:
            by_start[row["start"][:10]].append(row)
    quarters = []
    for group in by_start.values():
        q1 = _band_fact(group, 60, 130)
        half = _band_fact(group, 150, 220)
        nine = _band_fact(group, 240, 320)
        fy = _band_fact(group, 330, 400)
        if q1:
            quarters.append({"end": q1["end"][:10], "val": float(q1["val"]), "concept": q1.get("concept"), "fp": "Q1", "accn": q1.get("accn"), "filed": q1.get("filed")})
        if half and q1:
            quarters.append({"end": half["end"][:10], "val": float(half["val"]) - float(q1["val"]), "concept": half.get("concept"), "fp": "Q2", "accn": half.get("accn"), "filed": half.get("filed")})
        if nine and half:
            quarters.append({"end": nine["end"][:10], "val": float(nine["val"]) - float(half["val"]), "concept": nine.get("concept"), "fp": "Q3", "accn": nine.get("accn"), "filed": nine.get("filed")})
        if fy and nine:
            quarters.append({"end": fy["end"][:10], "val": float(fy["val"]) - float(nine["val"]), "concept": fy.get("concept"), "fp": "Q4", "accn": fy.get("accn"), "filed": fy.get("filed")})
    quarters.sort(key=lambda row: row["end"])
    deduped = []
    for row in quarters:
        if deduped and deduped[-1]["end"] == row["end"]:
            deduped[-1] = row
        else:
            deduped.append(row)
    return deduped


def last_four_contiguous(quarters):
    if len(quarters) < 4:
        return None, "fewer than four discrete quarters"
    chosen = [quarters[-1]]
    for row in reversed(quarters[:-1]):
        gap = (dt.date.fromisoformat(chosen[-1]["end"]) - dt.date.fromisoformat(row["end"])).days
        if 70 <= gap <= 130:
            chosen.append(row)
            if len(chosen) == 4:
                break
        elif gap > 130:
            break
    if len(chosen) < 4:
        return None, "four contiguous quarters could not be built"
    chosen.reverse()
    return chosen, None


def ttm_flow(facts, names):
    rows = []
    for name in names:
        rows.extend(concept_rows(facts, [name]))
    four, reason = last_four_contiguous(discrete_quarters(rows))
    if not four:
        return None, reason
    return {
        "val": sum(row["val"] for row in four),
        "concept": four[-1].get("concept"),
        "end": four[-1]["end"],
        "start": four[0]["end"],
        "ends": [row["end"] for row in four],
        "quarters": four,
        "form": "TTM",
        "fp": "TTM",
        "filed": four[-1].get("filed"),
        "accn": four[-1].get("accn"),
    }, None


def resolve_total_debt(values, ladder_sum=None):
    """Prefer a full long-term total, then carrying amount, then the maturity ladder."""
    long_term = values.get("long_term_debt")
    current = values.get("current_debt")
    paper = values.get("commercial_paper")
    borrowings = values.get("short_term_borrowings")
    carrying = values.get("debt_carrying")
    extras = [val for val in (current, paper, borrowings) if val is not None]
    extra = sum(extras) if extras else 0
    if long_term is not None:
        debt = long_term + extra
        source = "LongTermDebtNoncurrent+LongTermDebtCurrent"
    elif carrying is not None:
        debt = carrying
        source = "DebtInstrumentCarryingAmount"
    elif ladder_sum is not None:
        debt = ladder_sum
        source = "maturity_ladder"
    elif extras:
        debt = extra
        source = "partial_components"
    else:
        return None, None, False
    component = None
    if long_term is not None or extras:
        component = (long_term or 0) + extra
    partial = source == "partial_components"
    compared = component if component not in (None, 0) else debt
    if compared is not None and ladder_sum not in (None, 0):
        if abs(float(compared) - float(ladder_sum)) / abs(float(ladder_sum)) > 0.10:
            partial = True
    return debt, source, partial


def variable_rate_share(facts, end):
    """A percentage of debt at a floating rate. Basis spreads are not a share."""
    for taxonomy, concepts in (facts or {}).items():
        if not isinstance(concepts, dict):
            continue
        for name, node in concepts.items():
            if re.search(r"spread|basis", name, re.I):
                continue
            if not re.search(r"variable|floating", name, re.I):
                continue
            if not re.search(r"percent|percentage|portion|share|ratio", name, re.I):
                continue
            row = fact_for_end(concept_rows({taxonomy: {name: node}}, [name]), end, None)
            if not row or row.get("val") is None:
                continue
            val = float(row["val"])
            if 1 < val <= 100:
                val = val / 100.0
            if 0 <= val <= 1:
                return val, name
    return None, None


def ladder_total(maturities):
    present = [val for val in (maturities or {}).values() if val is not None]
    if not present:
        return None
    return sum(present)


def ttm_on_ends(facts, names, ends):
    if len(ends) < 4:
        return None, "four contiguous quarters could not be built"
    rows = []
    for name in names:
        rows.extend(concept_rows(facts, [name]))
    series = {row["end"]: row for row in discrete_quarters(rows)}
    missing = [end for end in ends if end not in series]
    if missing:
        return None, "missing a discrete quarter for " + ", ".join(missing)
    quarters = [series[end] for end in ends]
    return {
        "val": sum(row["val"] for row in quarters),
        "concept": quarters[-1].get("concept"),
        "end": quarters[-1]["end"],
        "start": quarters[0]["end"],
        "ends": list(ends),
        "quarters": quarters,
        "form": "TTM",
        "fp": "TTM",
        "filed": quarters[-1].get("filed"),
        "accn": quarters[-1].get("accn"),
    }, None


_DEPOSIT_TOTALS = ("Deposits", "DepositsFromCustomers", "CustomerDeposits")
_DEPOSIT_PARTS = ("BalancesOnDemandDepositsFromCustomers", "BalancesOnTermDepositsFromCustomers")


def _latest_instant_end(facts, names):
    rows = [row for row in concept_rows(facts, names) if row.get("end") and not row.get("start")]
    if not rows:
        return None
    rows.sort(key=lambda row: (row["end"], row.get("filed") or ""), reverse=True)
    return rows[0]["end"][:10]


def _combined_deposits(facts, names, end):
    totals = [name for name in names if name in _DEPOSIT_TOTALS] or list(_DEPOSIT_TOTALS)
    row = first_fact_for_end(facts, totals, end)
    if row:
        return row
    parts = []
    for name in _DEPOSIT_PARTS:
        part = first_fact_for_end(facts, [name], end)
        if part:
            parts.append(part)
    if not parts:
        return first_fact_for_end(facts, names, end)
    if len(parts) == 1:
        one = dict(parts[0])
        one["partial"] = True
        return one
    return {
        "concept": "+".join(part["concept"] for part in parts),
        "taxonomy": parts[0].get("taxonomy"),
        "unit": parts[0].get("unit"),
        "val": sum(float(part["val"]) for part in parts),
        "end": parts[0].get("end"),
        "form": parts[0].get("form"),
        "filed": max((part.get("filed") or "") for part in parts),
        "accn": parts[0].get("accn"),
        "fp": parts[0].get("fp"),
    }


def _derived_net_interest(facts, end):
    revenue = first_fact_for_end(facts, ["RevenueFromInterest"], end)
    cost = first_fact_for_end(facts, ["InterestExpense"], end)
    if not revenue or not cost:
        return None
    if (revenue.get("start") or "")[:10] != (cost.get("start") or "")[:10]:
        return None
    return {
        "concept": "RevenueFromInterest-InterestExpense",
        "taxonomy": revenue.get("taxonomy"),
        "unit": revenue.get("unit"),
        "val": float(revenue["val"]) - float(cost["val"]),
        "end": revenue.get("end"),
        "start": revenue.get("start"),
        "form": revenue.get("form"),
        "filed": revenue.get("filed"),
        "accn": revenue.get("accn"),
        "derived": True,
    }


def bank_lines(facts, concepts, end):
    """Bank lines for one period. If that period has no assets, use the latest tagged instant and say so."""
    concepts = concepts or {}
    asset_names = concepts.get("total_assets") or ["Assets"]
    used = (end or "")[:10] or None
    shifted = False
    if used and first_fact_for_end(facts, asset_names, used) is None:
        alt = _latest_instant_end(facts, asset_names)
        if alt and alt != used:
            used = alt
            shifted = True
    out = {}
    missing = []
    for key, names in concepts.items():
        if not used:
            row = None
        elif key == "deposits":
            row = _combined_deposits(facts, names, used)
        elif key == "net_interest_income":
            row = first_fact_for_end(facts, names, used) or _derived_net_interest(facts, used)
        else:
            row = first_fact_for_end(facts, names, used)
        out[key] = row
        if row is None:
            missing.append(key)
    return out, missing, used, shifted


def latest_report_period(sub):
    """Period of report on the newest 10-Q or 10-K, not a comparative column inside it."""
    rec = ((sub or {}).get("filings") or {}).get("recent") or {}
    forms = rec.get("form") or []
    best = None
    for i, form in enumerate(forms):
        if str(form).upper() not in {"10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "40-F"}:
            continue
        filed = ((rec.get("filingDate") or [""]) + [""])[i]
        period = ((rec.get("reportDate") or [""]) + [""])[i]
        if period and (best is None or filed > best["filed"]):
            best = {"filed": filed, "end": period[:10], "form": form}
    return best


def financial_issuer(sic, ebit_missing):
    if sic and str(sic).isdigit() and 6000 <= int(sic) <= 6799:
        return True
    return bool(ebit_missing)


def period_mismatch(lines, anchor_end):
    bad = []
    for key, row in (lines or {}).items():
        if not row or not isinstance(row, dict):
            continue
        end = (row.get("end") or "")[:10]
        if end and anchor_end and end != anchor_end[:10]:
            bad.append(key)
    return bad


def expand_form_filter(forms):
    """Treat legacy SC 13D/G names and the 2024 SCHEDULE 13D/G names as the same filter."""
    if not forms:
        return None
    out = set()
    for raw in forms:
        form = (raw or "").upper().strip()
        if not form:
            continue
        out.add(form)
        if "13D" in form or "13G" in form:
            if form.startswith("SCHEDULE "):
                out.add("SC " + form[len("SCHEDULE "):])
            elif form.startswith("SC "):
                out.add("SCHEDULE " + form[len("SC "):])
    return out


def schedule_13_label(form):
    """Keep the form name EDGAR used, including SCHEDULE 13G/A."""
    name = (form or "").upper().strip()
    if ("13D" in name or "13G" in name) and (name.startswith("SC ") or name.startswith("SCHEDULE ")):
        return name
    return None


def _consensus_number(payload):
    if isinstance(payload, bool) or payload is None:
        return None
    if isinstance(payload, (int, float)):
        return float(payload)
    if isinstance(payload, dict):
        for key in ("avg", "mean", "consensus", "eps"):
            if key in payload and isinstance(payload[key], (int, float)) and not isinstance(payload[key], bool):
                return float(payload[key])
        for val in payload.values():
            found = _consensus_number(val)
            if found is not None:
                return found
    if isinstance(payload, list):
        for val in payload:
            found = _consensus_number(val)
            if found is not None:
                return found
    return None


_ESTIMATE_PERIODS = (
    (("current qtr", "currentqtr", "currentq", "0q", "current quarter"), "current_quarter"),
    (("next qtr", "nextqtr", "nextq", "+1q", "next quarter"), "next_quarter"),
    (("current year", "currentyear", "currenty", "0y", "current fy"), "current_year"),
    (("next year", "nextyear", "nexty", "+1y", "next fy"), "next_year"),
)


def _norm_key(key):
    return re.sub(r"[^a-z0-9+]", "", str(key).lower())


def _table_cell(table, period_names, value_names):
    if not isinstance(table, dict):
        return None
    periods = {_norm_key(name) for name in period_names}
    values = {_norm_key(name) for name in value_names}

    def number(val):
        return float(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None

    for key, val in table.items():
        if _norm_key(key) in values and isinstance(val, dict):
            for sub, subval in val.items():
                if _norm_key(sub) in periods:
                    found = number(subval)
                    if found is not None:
                        return found
    for key, val in table.items():
        if _norm_key(key) in periods and isinstance(val, dict):
            for sub, subval in val.items():
                if _norm_key(sub) in values:
                    found = number(subval)
                    if found is not None:
                        return found
    return None


def consensus_moves(estimates, revisions=None, prior_values=None, prior_asof=None, threshold=3.0):
    """EPS and revenue for this quarter, next quarter, this year and next year.

    The baseline is the Yahoo 30-day trend when present, else 7-day, else 90-day.
    A stored scan is used only for the current-quarter line when no trend exists.
    """
    estimates = estimates or {}
    revisions = revisions or {}
    prior_values = prior_values or {}
    lines = []
    specs = (
        ("eps", estimates.get("earnings_estimate"), revisions.get("eps_trend")),
        ("revenue", estimates.get("revenue_estimate"), None),
    )
    for metric, table, trend in specs:
        for aliases, period in _ESTIMATE_PERIODS:
            current = _table_cell(table, aliases, ("avg. estimate", "avg", "average", "mean", "current"))
            baseline = None
            source = None
            if isinstance(trend, dict):
                for names, label in ((("30daysago",), "yahoo_trend_30d"), (("7daysago",), "yahoo_trend_7d"), (("90daysago",), "yahoo_trend_90d")):
                    baseline = _table_cell(trend, aliases, names)
                    if baseline is not None:
                        source = label
                        break
            if baseline is None and period == "current_quarter":
                baseline = prior_values.get(f"{metric}:{period}")
                if baseline is not None:
                    source = "cached_scan"
            if current is None:
                continue
            delta = None
            flag = False
            if baseline not in (None, 0):
                delta = round((float(current) - float(baseline)) / abs(float(baseline)) * 100.0, 2)
                flag = abs(delta) >= float(threshold)
            lines.append({
                "metric": metric,
                "period": period,
                "current": current,
                "baseline": baseline,
                "baseline_source": source,
                "delta_pct": delta,
                "flag": flag,
            })
    primary = next((row for row in lines if row["metric"] == "eps" and row["period"] == "current_quarter"), None)
    return {
        "source": None if primary is None else primary.get("baseline_source"),
        "baseline": None if primary is None else primary.get("baseline_source"),
        "lines": lines,
        "prior_asof": prior_asof if any(row.get("baseline_source") == "cached_scan" for row in lines) else None,
        "current": None if primary is None else primary.get("current"),
        "prior": None if primary is None else primary.get("baseline"),
        "delta_pct": None if primary is None else primary.get("delta_pct"),
        "flag": any(row.get("flag") for row in lines),
    }


def estimate_change(current, prior, revisions=None, prior_asof=None, threshold=3.0):
    current_value = _consensus_number(current)
    prior_value = _consensus_number(prior)
    out = {
        "source": None,
        "prior_asof": prior_asof,
        "current": current_value,
        "prior": prior_value,
        "delta_pct": None,
        "flag": False,
    }
    if prior_value not in (None, 0) and current_value is not None:
        delta = (current_value - prior_value) / abs(prior_value) * 100.0
        out.update(source="cached_scan", delta_pct=round(delta, 2), flag=abs(delta) >= float(threshold))
        return out
    if revisions:
        out["source"] = "yahoo_revisions"
        out["revisions"] = revisions
        return out
    return out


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
        label = schedule_13_label(form)
        if label is None:
            for prefix in ("8-K", "10-Q", "10-K"):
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
