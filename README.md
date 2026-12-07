# autopost-threshold-ramp

Demo page: https://pranavgudise.dev/autopost-threshold-ramp/

When an AI agent codes a company's payments to its chart of accounts, someone has to decide how sure the agent must be before a payment posts without a person looking at it. This build makes that call on real payments and shows how it would play out over the first three month-end closes.

1. **Real books.** A year of one New York City agency's payments from the Checkbook NYC Spending API. The agency's own expense categories are the chart of accounts and the answer key. Nine months are history; the last three months are three closes.
2. **Coding agent.** For each payment the agent picks an account and a confidence from 0 to 100. It sees what an accountant sees at close (payee, department, amount, contract purpose, the payee's industry, and where the payee's earlier payments were booked), never the answer. Vendor history uses only months before the payment's month.
3. **The go-live ramp.** Close 1 runs in shadow mode: every payment goes to a person and the agent's answers are only scored. The auto-post line for close 2 is the lowest confidence at which close 1's auto-posted payments would have stayed within 1 wrong per 100. Close 3 resets the line on closes 1 and 2. Two policies are compared: confidence alone, and confidence plus a match with the payee's usual account. A no-model rule (post to the payee's usual account when it took 90% of its past payments) is the baseline.

The headline numbers use the worst of three runs.

## Run

```
pip install -r requirements.txt
python scripts/fetch_checkbook.py     # Checkbook NYC Spending API
python scripts/prepare.py             # chart of accounts, vendor history, three closes
python scripts/code_payments.py --runs 3   # Message Batches API (ANTHROPIC_API_KEY)
python scripts/calibrate.py           # ramp, curves, runs/results.json
python scripts/build_demo.py          # docs/index.html
pytest -q
```

The `record` workflow runs it in GitHub Actions and publishes the page.

## Notes

- The agency stands in for one customer; city expense categories stand in for a company's accounts.
- Payments whose category is outside the chart of accounts (the long tail beyond 95% of history) are left out of the closes; the count is reported.
- Review time assumes 2 minutes per payment coded by hand.
