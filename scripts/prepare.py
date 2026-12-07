"""Turn the raw pull into a chart of accounts, vendor history and three closes of test payments.

    python scripts/prepare.py      # writes data/coa.json, data/cases.json, data/prep.json

Vendor history for a payment uses only months before that payment's month, so the
agent never sees the answer for the month it is coding. Code also checks how often
the description already names the account (a leak) and reports it.
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from calib import config as C  # noqa: E402


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).strip()


def load(m):
    rows = json.loads((ROOT / f"data/raw/{m}.json").read_text())
    keep = []
    for r in rows:
        if norm(r.get("spending_category")) in C.SKIP_SPENDING_CATEGORIES:
            continue
        try:
            amt = float(str(r.get("check_amount", "0")).replace(",", "").replace("$", ""))
        except ValueError:
            continue
        cat = (r.get("expense_category") or "").strip()
        if amt <= 0 or not cat or not r.get("payee_name"):
            continue
        keep.append({**r, "check_amount": round(amt, 2), "expense_category": cat, "month": m})
    return keep


def build_coa(history):
    counts = Counter(r["expense_category"] for r in history)
    total, acc, coa = sum(counts.values()), 0, []
    for cat, n in counts.most_common():
        if acc / total >= C.COA_COVERAGE or len(coa) >= C.COA_MAX:
            break
        coa.append({"account": cat, "history_payments": n})
        acc += n
    return coa, acc / total


def vendor_history(rows):
    h = defaultdict(Counter)
    for r in rows:
        h[norm(r["payee_name"])][r["expense_category"]] += 1
    return h


def leaks(case):
    acct = norm(case["expense_category"])
    text = norm(" ".join([case.get("contract_purpose", ""), case.get("department", ""), case.get("industry", "")]))
    return len(acct) > 3 and acct in text


def main():
    months = C.HISTORY_MONTHS + C.CLOSES
    by_month = {m: load(m) for m in months}
    history = [r for m in C.HISTORY_MONTHS for r in by_month[m]]
    coa, coverage = build_coa(history)
    accounts = {a["account"] for a in coa}
    rnd = random.Random(C.SEED)
    cases, prep = [], {"coa_coverage": round(coverage, 4), "closes": {}}
    for i, m in enumerate(C.CLOSES):
        prior = history + [r for mm in C.CLOSES[:i] for r in by_month[mm]]
        vh = vendor_history(prior)
        pool = by_month[m]
        in_coa = [r for r in pool if r["expense_category"] in accounts]
        sample = rnd.sample(in_coa, min(C.PER_CLOSE, len(in_coa)))
        for j, r in enumerate(sorted(sample, key=lambda r: (r["issue_date"], r["payee_name"]))):
            past = vh.get(norm(r["payee_name"]), Counter())
            cases.append({
                "id": f"{m}-{j + 1:03d}", "close": i + 1, "month": m,
                "payee_name": r["payee_name"], "issue_date": r["issue_date"], "amount": r["check_amount"],
                "department": r.get("department", ""), "spending_category": r.get("spending_category", ""),
                "contract_purpose": r.get("contract_purpose", ""), "industry": r.get("industry", ""),
                "vendor_history": dict(past.most_common(5)), "vendor_history_n": sum(past.values()),
                "expense_category": r["expense_category"],
            })
        prep["closes"][m] = {"payments_in_month": len(pool), "in_chart": len(in_coa),
                             "outside_chart": len(pool) - len(in_coa), "sampled": len(sample)}
    leak = [c["id"] for c in cases if leaks(c)]
    prep.update({
        "history_payments": len(history), "accounts": len(coa), "cases": len(cases),
        "new_vendor_cases": sum(1 for c in cases if not c["vendor_history_n"]),
        "leak_cases": len(leak), "leak_ids": leak,
    })
    (ROOT / "data/coa.json").write_text(json.dumps(coa, indent=1))
    (ROOT / "data/cases.json").write_text(json.dumps(cases, indent=1))
    (ROOT / "data/prep.json").write_text(json.dumps(prep, indent=1))
    print(json.dumps({k: v for k, v in prep.items() if k != "leak_ids"}, indent=1))


if __name__ == "__main__":
    main()
