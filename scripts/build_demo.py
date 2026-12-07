"""Build docs/index.html from runs/results.json (keeps the page design on rebuild).

    python scripts/build_demo.py
"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "autopost-threshold-ramp"
DASH = re.compile("[–—]")
SHORT = {"confidence": "Confidence alone", "confidence_history": "Confidence plus usual account"}


def clean(s):
    s = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1 to \2", s or "")
    return re.sub(r"\s*[–—]\s*", ", ", s)


def go(res, key):
    """GO: every run within the limit in closes 2 and 3. WATCH: only one run-close over, by a single posting.
    NO-GO: anything worse."""
    t = res["target_error"]
    over = []
    for run in res["runs"]:
        for c in run["ramps"][key][1:]:
            if c["auto"] and c["wrong"] > t * c["auto"]:
                over.append(c["wrong"] - int(t * c["auto"]))
    if not over:
        return "go"
    return "watch" if len(over) == 1 and over[0] == 1 else "nogo"


def main():
    res = json.loads((ROOT / "runs/results.json").read_text())
    prep = res["prep"]
    S = res["summary"]
    agents_go = {k: go(res, k) for k in SHORT}
    pool = [k for k in SHORT if agents_go[k] == "go"] or [k for k in SHORT if agents_go[k] == "watch"] or list(SHORT)
    rec = max(pool, key=lambda k: (S[k][2]["auto_min"], -S[k][2]["wrong_max"]))
    # Headline run: the weakest run for the recommended policy (most wrong in close 3, then fewest auto-posted).
    hr = min(range(len(res["runs"])), key=lambda i: (-res["runs"][i]["ramps"][rec][2]["wrong"],
                                                       res["runs"][i]["ramps"][rec][2]["auto"]))
    r1 = res["runs"][hr]
    rows = []
    for k in SHORT:
        c3 = r1["ramps"][k][2]
        rows.append({"key": k, "kind": "agent", "name": SHORT[k], "desc": res["policies"][k],
                     "share": c3["auto_share"], "auto": c3["auto"], "wrong": c3["wrong"],
                     "go": agents_go[k], "t3run1": c3["threshold"]})
    b = res["rule_baseline"][2]
    rb_ok = all(c["wrong"] <= res["target_error"] * c["auto"] for c in res["rule_baseline"][1:] if c["auto"])
    rows.append({"key": "rule", "kind": "rule", "name": "Rule, no model",
                 "desc": "Post to the payee's usual account when it took 90% of 3 or more past payments",
                 "share": b["auto_share"], "auto": b["auto"], "wrong": b["wrong"], "go": "go" if rb_ok else "nogo"})
    # pooled calibration across runs
    cal = []
    for i, bn in enumerate(r1["calibration"]):
        n = sum(run["calibration"][i]["n"] for run in res["runs"])
        right = sum((run["calibration"][i]["accuracy"] or 0) * run["calibration"][i]["n"] for run in res["runs"])
        cal.append({"bin": bn["bin"], "n": n, "accuracy": right / n if n else None})
    curves = {k: r1["curves"][k] for k in SHORT}
    ymax = max([p["error_rate"] for v in curves.values() for p in v if p["auto"] >= 20] + [0.02])
    ymax = min(0.2, (int(ymax * 100 / 2) + 1) * 2 / 100)
    lines = {k: [c["threshold"] for c in r1["ramps"][k]] for k in SHORT}
    acc = [run["accuracy"] for run in res["runs"]]
    nr = len(res["runs"])
    sr, c3 = S[rec], S[rec][2]
    ramp_text = (f"Close 1 runs in shadow: a person codes every payment and the agent is only scored. Its answers set the "
                 f"line for close 2: the lowest confidence at which close 1's auto-posted payments stay within 1 wrong per 100, "
                 f"with at least {res['min_auto']} of them. Close 3 resets the line on closes 1 and 2.")
    ramp_note = (f"Review time assumes {res['review_minutes']:g} minutes per payment coded by hand, for the {c3['n']} sampled "
                 f"payments a close. The agency issued about {prep['closes'][res['closes'][2]]['payments_in_month']:,} non-payroll "
                 f"payments in {res['closes'][2]}, so the same shares cover far more hours at full volume.")
    hi = cal[-1]
    cal_text = (f"Across {nr} runs and {sum(b['n'] for b in cal):,} answers, the agent was right "
                f"{min(acc) * 100:.1f}% to {max(acc) * 100:.1f}% of the time overall. When it said "
                f"{hi['bin']}, it was right {hi['accuracy'] * 100:.1f}% of the time.") if hi["accuracy"] is not None else ""
    how = (f"Data: one year of NYC Parks payments from the Checkbook NYC Spending API ({prep['history_payments']:,} non-payroll "
           f"payments in the nine history months). The chart of accounts is the {prep['accounts']} expense categories that "
           f"cover {prep['coa_coverage'] * 100:.0f}% of history payments; each close samples {res['prep']['closes'][res['closes'][0]]['sampled']} "
           f"payments from that month inside the chart. The agent sees payee, department, amount, date, spending type, contract "
           f"purpose, payee industry, and the accounts that payee's earlier payments went to (only months before the payment). "
           f"It returns an account from the chart and a confidence from 0 to 100 as structured output. All requests run on "
           f"{res['model']} (effort {res['effort']}) through the Message Batches API with the chart cached; {nr} full runs cost "
           f"${res['total_cost_usd']:.2f}. Code checked how often the contract purpose already names the account: "
           f"{prep['leak_cases']} of {prep['cases']}. Headline numbers use the worst of the {nr} runs.")
    data_note = ("Public data: NYC Parks payments from the Checkbook NYC Spending API, fiscal year 2025 (July 2024 to June 2025). "
                 "The city's expense categories stand in for a company's chart of accounts. Nothing is synthetic; the review "
                 "minutes per payment are an assumption.")
    desc = (f"{SHORT[rec]}: {c3['auto_min'] / c3['n'] * 100:.0f}% of close 3 payments posted without review with "
            f"{c3['wrong_max']} wrong (worst of {nr} runs) on real NYC Parks payments.")
    data = {"rec": rec, "policyRows": rows, "summary": S, "closes": res["closes"], "curves": curves, "curveYmax": ymax,
            "target": res["target_error"], "calibration": cal, "lines": lines, "stable": res["stable_share"],
            "policies": {k: {"short": SHORT[k]} for k in SHORT},
            "hr": hr + 1, "nruns": len(res["runs"]),
            "table": [{k: v for k, v in t.items() if k not in ("picks", "confs", "oks", "reasons")}
                      | {"pick": t["picks"][hr], "conf": t["confs"][hr], "ok": t["oks"][hr],
                         "reason": clean(t["reasons"][hr])} for t in res["table"]],
            "rampText": html.escape(ramp_text), "rampNote": html.escape(ramp_note), "calText": html.escape(cal_text),
            "how": html.escape(how), "dataNote": html.escape(data_note)}
    page = (ROOT / "docs/template.html").read_text()
    page = page.replace("__DESC__", html.escape(desc)).replace("__CLOSE3__", str(c3["n"]))
    page = page.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    out = ROOT / "docs/index.html"
    out.write_text(page)
    subprocess.run([sys.executable, str(ROOT / "scripts/demo_chrome.py"), str(out), "--repo", REPO], check=True)
    vis = re.sub(r"<script.*?</script>", "", out.read_text(), flags=re.S)
    if DASH.search(vis):
        sys.exit("dash in visible page text")
    print("wrote", out, "rec", rec)


if __name__ == "__main__":
    main()
