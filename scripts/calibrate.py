"""Score the coding runs and simulate the go-live ramp.

    python scripts/calibrate.py     # runs/results.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from calib import config as C  # noqa: E402
from calib import ramp as R  # noqa: E402

BINS = [(0, 69), (70, 79), (80, 89), (90, 94), (95, 97), (98, 100)]


def calibration(rows):
    out = []
    for lo, hi in BINS:
        b = [r for r in rows if lo <= r["conf"] <= hi]
        out.append({"bin": f"{lo} to {hi}", "n": len(b),
                    "accuracy": sum(r["correct"] for r in b) / len(b) if b else None})
    return out


def main():
    cases = json.loads((ROOT / "data/cases.json").read_text())
    prep = json.loads((ROOT / "data/prep.json").read_text())
    runs = []
    for p in sorted((ROOT / "runs/coding").glob("run*.json")):
        runs.append(json.loads(p.read_text()))
    if not runs:
        sys.exit("no runs yet")
    per_run = []
    for i, run in enumerate(runs, 1):
        rows = R.rows_for(cases, run["results"])
        per_run.append({
            "run": i, "cost_usd": run["cost_usd"],
            "errors": sum(1 for v in run["results"].values() if "error" in v),
            "accuracy": sum(r["correct"] for r in rows) / len(rows),
            "accuracy_known_vendor": (lambda k: sum(r["correct"] for r in k) / len(k) if k else None)(
                [r for r in rows if not r["new_vendor"]]),
            "accuracy_new_vendor": (lambda k: sum(r["correct"] for r in k) / len(k) if k else None)(
                [r for r in rows if r["new_vendor"]]),
            "calibration": calibration(rows),
            "ramps": {p: R.ramp(rows, p) for p in R.POLICIES},
            "curves": {p: R.curve(rows, p) for p in R.POLICIES},
        })
    # Worst run decides the headline: fewest auto-posted, most wrong postings.
    summary = {}
    for p in R.POLICIES:
        closes = []
        for k in range(3):
            cl = [r["ramps"][p][k] for r in per_run]
            closes.append({"close": k + 1, "threshold": [c["threshold"] for c in cl],
                           "auto_min": min(c["auto"] for c in cl), "auto_max": max(c["auto"] for c in cl),
                           "wrong_max": max(c["wrong"] for c in cl), "n": cl[0]["n"],
                           "review_hours_max": max(c["review_hours"] for c in cl)})
        summary[p] = closes
    # One table for the page: every run's answer for each payment.
    table = []
    all_rows = [{r["id"]: r for r in R.rows_for(cases, run["results"])} for run in runs]
    for c in cases:
        rs = [ar[c["id"]] for ar in all_rows]
        u, n = rs[0]["usual"], c["vendor_history_n"]
        rule_post = bool(u) and n >= 3 and c["vendor_history"][u] / n >= 0.9
        table.append({"id": c["id"], "close": c["close"], "payee": c["payee_name"], "amount": c["amount"],
                      "purpose": c["contract_purpose"], "truth": c["expense_category"], "usual": u,
                      "new": not n, "rule_post": rule_post, "rule_ok": rule_post and u == c["expense_category"],
                      "picks": [r["pick"] for r in rs], "confs": [r["conf"] for r in rs],
                      "oks": [r["correct"] for r in rs],
                      "reasons": [run["results"].get(c["id"], {}).get("reason", "") for run in runs],
                      "stable": len({r["pick"] for r in rs}) == 1})
    out = {"agency": C.AGENCY_NAME, "fiscal_year": C.FISCAL_YEAR, "closes": C.CLOSES, "model": runs[0]["model"],
           "effort": runs[0]["effort"], "target_error": C.TARGET_ERROR, "min_auto": C.MIN_AUTO,
           "review_minutes": C.REVIEW_MINUTES, "prep": prep, "runs": per_run, "summary": summary,
           "rule_baseline": R.rule_baseline(cases),
           "stable_share": sum(t["stable"] for t in table) / len(table),
           "total_cost_usd": round(sum(r["cost_usd"] for r in runs), 2), "table": table,
           "policies": R.POLICIES}
    (ROOT / "runs/results.json").write_text(json.dumps(out, indent=1))
    for p in R.POLICIES:
        print(p, json.dumps(summary[p]))
    print("baseline", json.dumps(out["rule_baseline"]))
    for r in per_run:
        print(f"run {r['run']}: accuracy {r['accuracy']:.3f} known {r['accuracy_known_vendor']} new {r['accuracy_new_vendor']}")
        print("  calibration", r["calibration"])


if __name__ == "__main__":
    main()
