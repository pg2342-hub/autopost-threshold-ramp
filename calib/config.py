"""Every assumption in one place."""

# Source: Checkbook NYC Spending API (https://www.checkbooknyc.com/spending-api).
# One city agency stands in for one mid-market customer: its own vendors,
# its own chart of accounts (the city's expense categories), a year of history.
API_URL = "https://www.checkbooknyc.com/api"
AGENCY_CODE = "846"            # Department of Parks and Recreation
AGENCY_NAME = "NYC Parks"
FISCAL_YEAR = 2025             # July 2024 to June 2025

# History the agent may learn from (vendor patterns), then three month-end closes.
HISTORY_MONTHS = ["2024-07", "2024-08", "2024-09", "2024-10", "2024-11", "2024-12",
                  "2025-01", "2025-02", "2025-03"]
CLOSES = ["2025-04", "2025-05", "2025-06"]
PER_CLOSE = 200                # payments sampled per close
SEED = 7

# Chart of accounts: the expense categories that cover this share of history payments.
COA_COVERAGE = 0.95
COA_MAX = 40
SKIP_SPENDING_CATEGORIES = {"payroll"}

# Go-live policy.
TARGET_ERROR = 0.01            # at most 1 wrong posting per 100 auto-posted
MIN_AUTO = 20                  # need at least this many auto-posted payments to trust a threshold
THRESHOLDS = list(range(50, 100))
REVIEW_MINUTES = 2.0           # assumption: minutes for a person to code one payment by hand

MODEL = "claude-opus-5-5"
EFFORT = "low"
