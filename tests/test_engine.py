import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.backtest.engine import run_backtest, metrics  # noqa: E402


def _rw(n=5000, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2000-01-01", periods=n)
    return pd.DataFrame({"A": 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))}, index=idx)


def test_signal_from_today_return_has_no_edge():
    """Momentum-of-1-day signal built from known data has no edge on a random walk."""
    px = _rw()
    legit = np.sign(px.pct_change()).fillna(0)
    s = metrics(run_backtest(px, legit, cost_bps=0)["net"])["sharpe"]
    assert abs(s) < 0.5, s


def test_random_walk_trend_signal_has_no_edge():
    sharpes = []
    for seed in range(20):
        px = _rw(seed=seed)
        fast = px.ewm(span=16).mean()
        slow = px.ewm(span=64).mean()
        sig = np.sign(fast - slow)
        sharpes.append(metrics(run_backtest(px, sig, cost_bps=0)["net"])["sharpe"])
    assert abs(np.mean(sharpes)) < 0.25, np.mean(sharpes)


def test_costs_reduce_returns():
    px = _rw()
    sig = np.sign(px.pct_change()).fillna(0)
    a = run_backtest(px, sig, cost_bps=0)["net"].sum()
    b = run_backtest(px, sig, cost_bps=5)["net"].sum()
    assert b < a


def test_buy_and_hold_matches_price_return():
    px = _rw(500)
    tgt = pd.DataFrame(1.0, index=px.index, columns=px.columns)
    r = run_backtest(px, tgt, cost_bps=0)["net"]
    expected = px["A"].iloc[-1] / px["A"].iloc[0] - 1
    got = (1 + r).prod() - 1
    assert abs(got - expected) < 1e-9


