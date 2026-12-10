"""Round 3: the back-test, on invented history where demand decides listing gains."""
import csv
import json
import random
from datetime import date, timedelta

import pytest

from ipo_agents.backtest import (REQUIRED, auc, fit_logistic, load_history, render, run_backtest,
                                 save_weights, to_weights)
from ipo_agents.facts import FIELDS
from ipo_agents.scoring import load_weights

HEADER = REQUIRED + ["red_flag"] + list(FIELDS)


def write_history(path, n=160, seed=1, extra=()):
    rng = random.Random(seed)
    rows = []
    start = date(2022, 1, 3)
    for i in range(n):
        opened = start + timedelta(days=7 * i)
        qib = 10 ** rng.uniform(-0.3, 2.2)            # 0.5x to 160x
        up = qib * rng.uniform(0.5, 2.0) > 12          # demand decides, with noise
        price = 100
        rows.append({
            "name": f"Company {i} Ltd", "segment": "Mainboard",
            "open_date": opened.isoformat(), "close_date": (opened + timedelta(days=2)).isoformat(),
            "listing_date": (opened + timedelta(days=7)).isoformat(),
            "issue_price": price, "listing_price": price * (1.2 if up else 0.9),
            "qib_x": round(qib, 2), "total_x": round(qib * 0.6, 2),
            # financials: pure noise, unrelated to listing
            "revenue_latest": round(rng.uniform(100, 200), 1), "revenue_prev": 100,
            "pat_latest": round(rng.uniform(5, 20), 1), "ronw_pct": round(rng.uniform(5, 25), 1),
            "debt_equity": round(rng.uniform(0.2, 2), 2),
            "pe_issue": round(rng.uniform(15, 50), 1), "pe_peer_median": 30,
            "ofs_pct": round(rng.uniform(0, 100)), "promoter_post_pct": round(rng.uniform(40, 75)),
        })
    rows += list(extra)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_fit_finds_the_part_that_predicts(tmp_path):
    result = run_backtest(str(write_history(tmp_path / "h.csv")))
    assert result.train == 120 and result.test == 40
    assert max(result.fitted, key=result.fitted.get) == "demand"
    assert abs(sum(result.fitted.values()) - 100) < 0.01
    assert result.auc_fitted > 0.8
    assert "Apply to every IPO" in render(result, "h.csv")


def test_rows_that_would_leak_or_are_sme_are_left_out(tmp_path):
    bad = [
        {"name": "Leaky Ltd", "segment": "Mainboard", "open_date": "2025-01-01", "close_date": "2025-01-03",
         "listing_date": "2025-01-02", "issue_price": 100, "listing_price": 150},
        {"name": "Small Ltd", "segment": "NSE SME", "open_date": "2025-01-01", "close_date": "2025-01-03",
         "listing_date": "2025-01-08", "issue_price": 100, "listing_price": 150},
        {"name": "Noprice Ltd", "segment": "Mainboard", "open_date": "2025-01-01", "close_date": "2025-01-03",
         "listing_date": "2025-01-08", "issue_price": "", "listing_price": 150},
    ]
    rows, notes = load_history(str(write_history(tmp_path / "h.csv", n=40, extra=bad)))
    assert len(rows) == 40 and len(notes) == 3
    assert any("not after bidding" in n for n in notes)
    assert any("SME" in n for n in notes)


def test_too_little_history_is_refused(tmp_path):
    with pytest.raises(ValueError, match="at least 30"):
        run_backtest(str(write_history(tmp_path / "h.csv", n=10)))


def test_missing_columns_are_reported(tmp_path):
    path = tmp_path / "h.csv"
    path.write_text("name,open_date\nA,2025-01-01\n")
    with pytest.raises(ValueError, match="lacks columns"):
        load_history(str(path))


def test_saved_weights_are_loaded_back(tmp_path):
    result = run_backtest(str(write_history(tmp_path / "h.csv")))
    target = tmp_path / "weights.json"
    save_weights(result, target)
    weights, note = load_weights(target)
    assert weights == result.fitted and "fitted by the back-test on 120 IPOs" in note


def test_bad_weights_file_is_refused(tmp_path):
    target = tmp_path / "weights.json"
    target.write_text(json.dumps({"weights": {"demand": 90, "financials": 90, "valuation": 0, "offer": 0}}))
    with pytest.raises(ValueError):
        load_weights(target)
    assert load_weights(tmp_path / "absent.json")[1] == "starting weights, not yet back-tested"


def test_helpers():
    assert to_weights([-1, -2, 0, 0]) is None
    assert to_weights([3, 1, 0, -1]) == {"demand": 75.0, "financials": 25.0, "valuation": 0.0, "offer": 0.0}
    assert auc([3, 2, 1], [True, False, False]) == 1 and auc([1, 2], [True, True]) is None
    w, _ = fit_logistic([[0.0], [1.0]] * 10, [0, 1] * 10)
    assert w[0] > 0
