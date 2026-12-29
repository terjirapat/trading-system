import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "research"))
import ict_backtest as ib  # noqa: E402

P = ib.Params()


def _m1(rows, start="2024-01-02 07:30"):
    idx = pd.date_range(start, periods=len(rows), freq="min")
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], index=idx)
    df["spr"] = 0.0
    return ib.M1(df), idx[0].value


def test_fvg_down_and_displacement():
    o = np.array([100, 100, 90, 80.0])
    h = np.array([101, 100.5, 91, 85.0])
    l = np.array([99, 88, 79, 78.0])
    c = np.array([100, 89, 80, 79.0])
    ot = ib.OT(o, h, l, c, np.arange(4), np.full(4, 2.0), 5)
    z = ib.fvg_down(ot, 1, P)  # low[0]=99 > high[2]=91
    assert z == (91.0, 99.0)
    assert ib.is_disp(ot, 1, P)  # body 11 >= 1.5*2, body/range 11/12.5 >= 0.7


def test_pick_tp_nearest_with_rr():
    # entry 100, sl 105 (risk 5) -> need target <= 90
    assert ib.pick_tp(100, 105, [95, 90, 80, 120], 2.0) == 90
    assert ib.pick_tp(100, 105, [95, 92], 2.0) is None


def test_short_limit_hits_tp2():
    # window start = 07:30 so signal at 07:30; limit sell 100, SL 105, TP2 90
    rows = [(99, 99, 98, 99)] * 3 + [(99, 100.5, 98, 100)] + [(100, 100, 92, 95)] + [(95, 95, 87, 90)] * 3
    m, t0 = _m1(rows)
    day_t0 = pd.Timestamp("2024-01-02").value
    sg = dict(t_sig=t0, entry=100.0, sl=105.0, tp=90.0, kind="limit")
    tr, _ = ib.simulate(m, sg, -1, 1, day_t0, P)
    assert tr is not None
    # leg1 at 95 (+5), leg2 at 90 (+10) -> pnl 7.5, risk 5 -> 1.5R
    assert abs(tr["pnl_pts"] - 7.5) < 1e-9 and abs(tr["r"] - 1.5) < 1e-9


def test_stop_first_in_same_bar():
    rows = [(99, 99, 98, 99), (99, 100.5, 98, 99), (99, 106, 89, 90)]
    m, t0 = _m1(rows)
    day_t0 = pd.Timestamp("2024-01-02").value
    sg = dict(t_sig=t0, entry=100.0, sl=105.0, tp=90.0, kind="limit")
    tr, _ = ib.simulate(m, sg, -1, 1, day_t0, P)
    assert tr["r"] < -1.0  # stop (with 1pt slippage), target in the same bar is ignored


def test_long_fill_uses_ask():
    # long limit 100, spread floor 2 -> needs low + 2 <= 100
    rows = [(101, 101, 99, 100), (100, 100, 97.5, 99), (100, 110, 99, 109)]
    m, t0 = _m1(rows)
    day_t0 = pd.Timestamp("2024-01-02").value
    sg = dict(t_sig=t0, entry=100.0, sl=95.0, tp=110.0, kind="limit")
    tr, _ = ib.simulate(m, sg, 1, 1, day_t0, P)
    assert tr is not None
    assert tr["t_fill"] == t0 + 60 * 10**9  # bar 0 ask low is 101 > 100, bar 1 is 99.5 <= 100


def test_dollar_sim_skips_when_min_lot_too_big():
    tr = pd.DataFrame({"t_fill": [1], "risk": [1000.0], "pnl_pts": [2000.0]})
    s = ib.dollar_sim(tr)
    assert s["skipped"] == 1 and s["final"] == 300.0

