"""The coding agent: put each payment in an account, with a confidence score.

    python scripts/code_payments.py --runs 3     # runs/coding/run1.json .. run3.json

Each request carries the chart of accounts (cached system prompt) and one payment with
its vendor's past accounts. All requests go through the Message Batches API. A run whose
prompt matches the current prompt is reused, never paid for twice.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from calib import config as C  # noqa: E402

OUT = ROOT / "runs/coding"
PRICE_IN, PRICE_OUT, PRICE_CACHE_READ, PRICE_CACHE_WRITE = 4.0, 20.0, 0.20, 5.0  # $/M, Opus 5.5 list
BATCH_DISCOUNT = 0.5

SYSTEM_HEAD = """You code accounts payable for the finance team of {agency}. Each payment must go to one account in the chart of accounts below, the same account the team's accountant would book it to.

You see what the team's system shows at close: payee, department, amount, date, spending type, the contract purpose when there is one, the payee's industry, and which accounts this payee's earlier payments were booked to.

Confidence is your probability, from 0 to 100, that the accountant would book the payment to the account you picked. The team will let payments above a confidence line post without review, so be calibrated. Give 95 or more only when you would be surprised to be wrong. A payee that always went to one account is strong evidence. A payee with mixed history, a new payee, or a vague purpose is not.

Chart of accounts (account name, then how many payments it took last year):
{coa}"""


def system_prompt(coa):
    lines = "\n".join(f"- {a['account']} ({a['history_payments']})" for a in coa)
    return SYSTEM_HEAD.format(agency=C.AGENCY_NAME, coa=lines)


def schema(coa):
    return {
        "type": "object", "additionalProperties": False,
        "required": ["account", "confidence", "reason"],
        "properties": {
            "account": {"type": "string", "enum": [a["account"] for a in coa]},
            "confidence": {"type": "integer"},
            "reason": {"type": "string"},
        },
    }


def payment_text(c):
    if c["vendor_history_n"]:
        hist = "; ".join(f"{k} ({v})" for k, v in c["vendor_history"].items())
        hist = f"{c['vendor_history_n']} earlier payments booked to: {hist}"
    else:
        hist = "none, this is a new payee"
    return (f"Payee: {c['payee_name']}\nDepartment: {c['department'] or 'not given'}\n"
            f"Amount: ${c['amount']:,.2f}\nIssue date: {c['issue_date']}\n"
            f"Spending type: {c['spending_category'] or 'not given'}\n"
            f"Contract purpose: {c['contract_purpose'] or 'none'}\nPayee industry: {c['industry'] or 'not given'}\n"
            f"Payee history: {hist}\n\nPick the account. Keep the reason to one sentence.")


def prompt_hash(coa):
    return hashlib.sha256((system_prompt(coa) + json.dumps(schema(coa)) + C.MODEL + C.EFFORT).encode()).hexdigest()[:12]


def params(coa, c):
    return MessageCreateParamsNonStreaming(
        model=C.MODEL, max_tokens=4000,
        system=[{"type": "text", "text": system_prompt(coa), "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": C.EFFORT, "format": {"type": "json_schema", "schema": schema(coa)}},
        messages=[{"role": "user", "content": payment_text(c)}],
    )


def run_batch(client, coa, cases):
    reqs = [Request(custom_id=c["id"], params=params(coa, c)) for c in cases]
    b = client.messages.batches.create(requests=reqs)
    print(f"batch {b.id}: {len(reqs)} requests")
    while True:
        b = client.messages.batches.retrieve(b.id)
        if b.processing_status == "ended":
            break
        time.sleep(30)
    out, usage = {}, {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0,
                      "cache_creation_input_tokens": 0}
    for r in client.messages.batches.results(b.id):
        if r.result.type != "succeeded":
            out[r.custom_id] = {"error": r.result.type}
            continue
        msg = r.result.message
        for k in usage:
            usage[k] += getattr(msg.usage, k, 0) or 0
        if msg.stop_reason == "refusal":
            out[r.custom_id] = {"error": "refusal"}
            continue
        text = next((x.text for x in msg.content if x.type == "text"), "")
        try:
            out[r.custom_id] = json.loads(text)
        except json.JSONDecodeError:
            out[r.custom_id] = {"error": "bad json"}
    cost = BATCH_DISCOUNT * (usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT
                             + usage["cache_read_input_tokens"] * PRICE_CACHE_READ
                             + usage["cache_creation_input_tokens"] * PRICE_CACHE_WRITE) / 1e6
    return out, usage, round(cost, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()
    coa = json.loads((ROOT / "data/coa.json").read_text())
    cases = json.loads((ROOT / "data/cases.json").read_text())
    h = prompt_hash(coa)
    OUT.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic()
    for k in range(1, args.runs + 1):
        path = OUT / f"run{k}.json"
        if path.exists() and json.loads(path.read_text()).get("prompt") == h:
            print(f"run{k}: reusing (prompt {h})")
            continue
        out, usage, cost = run_batch(client, coa, cases)
        path.write_text(json.dumps({"prompt": h, "model": C.MODEL, "effort": C.EFFORT, "usage": usage,
                                    "cost_usd": cost, "results": out}, indent=1))
        print(f"run{k}: {len(out)} coded, ${cost:.2f}, usage {usage}")


if __name__ == "__main__":
    main()
