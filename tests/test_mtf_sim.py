import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.research import mtf_sim  # noqa: E402


def test_htf_trend_uses_only_completed_bars():
    base = mtf_sim.load("M15")
    t = mtf_sim.htf_trend(base.index, "D1", 20)
    h = mtf_sim.load("D1")
    raw = np.sign(h["c"] - h["c"].ewm(span=20, min_periods=20).mean())
    day = pd.Timestamp("2022-03-10")
    prev_day = h.index[h.index < day][-1]
    inside = base.index[(base.index >= day) & (base.index < day + pd.Timedelta(days=1))]
    assert (t[base.index.get_indexer(inside)] == raw[prev_day]).all()


def test_sim_stop_and_cost():
    o = np.array([100, 100, 100, 100.0]); h = np.array([101, 101, 101, 101.0])
    l = np.array([99, 99, 90, 99.0]); c = np.array([100, 100, 95, 100.0])
    spr = np.zeros(4); a = np.full(4, 2.0); sig = np.array([1, 0, 0, 0], np.int8)
    ent, ex, r = mtf_sim._sim(o, h, l, c, spr, a, sig, np.ones(4, bool), 1.0, 0.0, 10, 0.0)
    # entry bar 1 at 100, stop 98, hit on bar 2 -> -1R minus floor spread 2.0/2.0 = -2R
    assert len(r) == 1 and abs(r[0] - (-(2 + mtf_sim.SPREAD_FLOOR) / 2)) < 1e-9
