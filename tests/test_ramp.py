import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calib import ramp as R  # noqa: E402


def row(close, conf, correct, usual="A", pick="A"):
    return {"id": f"{close}-{conf}-{correct}", "close": close, "truth": "A" if correct else "B", "pick": pick,
            "conf": conf, "usual": usual, "new_vendor": usual is None, "correct": correct}


def test_choose_picks_lowest_line_within_target():
    rows = [row(1, 99, True) for _ in range(30)] + [row(1, 80, False) for _ in range(5)]
    assert R.choose(rows, "confidence") == 81


def test_choose_none_when_too_few():
    rows = [row(1, 99, True) for _ in range(5)]
    assert R.choose(rows, "confidence") is None


def test_close_one_is_shadow_and_later_closes_post():
    rows = []
    for k in (1, 2, 3):
        rows += [row(k, 97, True) for _ in range(40)] + [row(k, 60, False) for _ in range(10)]
    out = R.ramp(rows, "confidence")
    assert out[0]["auto"] == 0 and out[0]["threshold"] is None
    assert out[1]["auto"] == 40 and out[1]["wrong"] == 0
    assert out[2]["auto"] == 40


def test_history_policy_needs_usual_account():
    r = row(2, 99, True, usual=None)
    assert R.auto(r, 90, "confidence") and not R.auto(r, 90, "confidence_history")
    r2 = row(2, 99, True, usual="A", pick="C")
    assert not R.auto(r2, 90, "confidence_history")


def test_rule_baseline():
    cases = [{"close": 1, "vendor_history": {"A": 9, "B": 1}, "vendor_history_n": 10, "expense_category": "A"},
             {"close": 1, "vendor_history": {"A": 2}, "vendor_history_n": 2, "expense_category": "A"}]
    out = R.rule_baseline(cases)
    assert out[0]["auto"] == 1 and out[0]["wrong"] == 0
