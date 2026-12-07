"""Pull one agency's real payments from the Checkbook NYC Spending API, month by month.

    python scripts/fetch_checkbook.py            # writes data/raw/<YYYY-MM>.json

The API takes an XML request and returns up to 1,000 records a call. Each month is
queried by issue date range; if the API rejects the range filter, the script falls
back to the whole fiscal year and splits by issue date locally.
"""
import calendar
import json
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from calib import config as C  # noqa: E402

COLUMNS = ["agency", "department", "payee_name", "issue_date", "check_amount", "expense_category",
           "spending_category", "contract_purpose", "contract_id", "document_id", "industry", "budget_code"]
PAGE = 1000
MAX_PAGES = 40
OUT = ROOT / "data/raw"


def request_xml(criteria, start):
    crit = "".join(criteria)
    cols = "".join(f"<column>{c}</column>" for c in COLUMNS)
    return (f"<request><type_of_data>Spending</type_of_data><records_from>{start}</records_from>"
            f"<max_records>{PAGE}</max_records><search_criteria>{crit}</search_criteria>"
            f"<response_columns>{cols}</response_columns></request>")


def value(name, v):
    return f"<criteria><name>{name}</name><type>value</type><value>{v}</value></criteria>"


def rng(name, a, b):
    return f"<criteria><name>{name}</name><type>range</type><start>{a}</start><end>{b}</end></criteria>"


def call(criteria, start):
    body = request_xml(criteria, start)
    for attempt in range(4):
        try:
            r = requests.post(C.API_URL, data=body.encode(), headers={"Content-Type": "text/xml"}, timeout=180)
            r.raise_for_status()
            return ET.fromstring(r.content)
        except (requests.RequestException, ET.ParseError) as e:
            print(f"  retry {attempt + 1}: {e}")
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("Checkbook API did not answer")


def parse(root):
    status = (root.findtext(".//status/result") or "").lower()
    if status and status != "success":
        msgs = [m.text for m in root.iter() if m.tag in ("message", "description") and m.text]
        raise ValueError(f"API error: {status} {msgs[:3]}")
    count = root.findtext(".//record_count")
    rows = []
    for el in root.iter():
        kids = list(el)
        if kids and sum(k.tag in COLUMNS for k in kids) >= 4:
            rows.append({k.tag: (k.text or "").strip() for k in kids if k.tag in COLUMNS})
    return (int(count) if count and count.isdigit() else None), rows


def pull(criteria, label):
    out, start, total = [], 1, None
    for _ in range(MAX_PAGES):
        total, rows = parse(call(criteria, start))
        out += rows
        print(f"{label}: {len(out)} of {total}")
        if not rows or len(rows) < PAGE or (total and len(out) >= total):
            break
        start += PAGE
    return out, total


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    base = [value("agency_code", C.AGENCY_CODE)]
    months = C.HISTORY_MONTHS + C.CLOSES
    meta = {"agency_code": C.AGENCY_CODE, "fiscal_year": C.FISCAL_YEAR, "months": {}}
    try:
        for m in months:
            y, mo = map(int, m.split("-"))
            last = calendar.monthrange(y, mo)[1]
            rows, total = pull(base + [rng("issue_date", f"{m}-01", f"{m}-{last:02d}")], m)
            rows = [r for r in rows if r.get("issue_date", "").startswith(m)]
            (OUT / f"{m}.json").write_text(json.dumps(rows))
            meta["months"][m] = {"rows": len(rows), "api_total": total, "mode": "issue_date range"}
    except ValueError as e:
        print(f"range filter refused ({e}); pulling the fiscal year instead")
        rows, total = pull(base + [value("fiscal_year", C.FISCAL_YEAR)], f"FY{C.FISCAL_YEAR}")
        for m in months:
            mr = [r for r in rows if r.get("issue_date", "").startswith(m)]
            (OUT / f"{m}.json").write_text(json.dumps(mr))
            meta["months"][m] = {"rows": len(mr), "api_total": total, "mode": "fiscal year, split locally"}
    meta["fetched_at"] = time.strftime("%Y-%m-%d")
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
