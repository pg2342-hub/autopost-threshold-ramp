"""Threshold choice and the three-close ramp. Pure functions, no model calls."""
from . import config as C

POLICIES = {
    "confidence": "Post when the agent's confidence clears the line",
    "confidence_history": "Post when confidence clears the line and the pick matches the payee's usual account",
}


def top_account(case):
    h = case["vendor_history"]
    return max(h, key=h.get) if h else None


def rows_for(cases, result):
    """Join cases with one run's answers. A failed request counts as low confidence (goes to review)."""
    rows = []
    for c in cases:
        r = result.get(c["id"], {})
        ok = "account" in r
        rows.append({
            "id": c["id"], "close": c["close"], "truth": c["expense_category"],
            "pick": r.get("account"), "conf": int(r.get("confidence", 0)) if ok else -1,
            "usual": top_account(c), "new_vendor": not c["vendor_history_n"],
            "correct": ok and r.get("account") == c["expense_category"],
        })
    return rows


def auto(row, t, policy):
    if row["conf"] < t:
        return False
    if policy == "confidence_history":
        return row["usual"] is not None and row["pick"] == row["usual"]
    return True


def stats(rows, t, policy):
    posted = [r for r in rows if t is not None and auto(r, t, policy)]
    wrong = sum(not r["correct"] for r in posted)
    return {"n": len(rows), "auto": len(posted), "wrong": wrong,
            "auto_share": len(posted) / len(rows) if rows else 0.0,
            "error_rate": wrong / len(posted) if posted else 0.0}


def choose(rows, policy, target=C.TARGET_ERROR, min_auto=C.MIN_AUTO):
    """Lowest line whose auto-posted payments in the evidence stay within the error target."""
    for t in C.THRESHOLDS:
        s = stats(rows, t, policy)
        if s["auto"] >= min_auto and s["wrong"] <= target * s["auto"]:
            return t
    return None


def ramp(rows, policy):
    """Close 1 is shadow mode. Close 2 uses the line set on close 1. Close 3 re-sets it on closes 1 and 2."""
    by = {k: [r for r in rows if r["close"] == k] for k in (1, 2, 3)}
    out = []
    for k in (1, 2, 3):
        if k == 1:
            t = None
        else:
            t = choose([r for r in rows if r["close"] < k], policy)
        s = stats(by[k], t, policy)
        reviewed = s["n"] - s["auto"]
        out.append({"close": k, "threshold": t, **s, "reviewed": reviewed,
                    "review_hours": round(reviewed * C.REVIEW_MINUTES / 60, 1),
                    "agent_accuracy": sum(r["correct"] for r in by[k]) / len(by[k]) if by[k] else 0.0})
    return out


def curve(rows, policy):
    return [{"t": t, **stats(rows, t, policy)} for t in C.THRESHOLDS]


def rule_baseline(cases, min_n=3, min_share=0.9):
    """No model: post to the payee's usual account when it took 90% of 3 or more past payments."""
    out = []
    for k in (1, 2, 3):
        cs = [c for c in cases if c["close"] == k]
        posted = wrong = 0
        for c in cs:
            n = c["vendor_history_n"]
            u = top_account(c)
            if n >= min_n and c["vendor_history"][u] / n >= min_share:
                posted += 1
                wrong += u != c["expense_category"]
        out.append({"close": k, "n": len(cs), "auto": posted, "wrong": wrong,
                    "auto_share": posted / len(cs) if cs else 0.0,
                    "error_rate": wrong / posted if posted else 0.0})
    return out
