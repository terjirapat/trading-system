"""Intraday multi-timeframe setup simulator for US30 (MT5 exports).

Conventions (no look-ahead):
- Signal is computed on the close of base bar i, entry is at the open of bar i+1.
- Higher-timeframe (HTF) values are taken from the last *completed* HTF bar.
- If stop and target are both inside one bar, the stop is assumed hit first.
- Cost per trade = max(bar spread, SPREAD_FLOOR) + slippage, in price units, charged as R.
- Timestamps are broker server time (NY close, GMT+2/+3): US cash open = 16:30.
"""
from __future__ import annotations

import glob
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
TF_MIN = {"M15": 15, "M30": 30, "H1": 60, "H4": 240, "D1": 1440}
FILE_NAME = {"M15": "M15", "M30": "M30", "H1": "H1", "H4": "H4", "D1": "Daily"}
SPREAD_FLOOR = 2.0  # price units (points); many old bars report spread 0
POINT = 0.1


@lru_cache(maxsize=None)
def load(tf: str) -> pd.DataFrame:
    f = glob.glob(str(RAW / f"US30.iux_{FILE_NAME[tf]}_*.csv"))[0]
    d = pd.read_csv(f, sep="\t")
    idx = pd.to_datetime(d["<DATE>"] + " " + (d["<TIME>"] if "<TIME>" in d else "00:00:00"),
                         format="%Y.%m.%d %H:%M:%S")
    out = pd.DataFrame({"o": d["<OPEN>"].values, "h": d["<HIGH>"].values, "l": d["<LOW>"].values,
                        "c": d["<CLOSE>"].values, "spr": d["<SPREAD>"].values * POINT}, index=idx)
    return out[~out.index.duplicated()].sort_index()


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df["c"].shift(1)
    tr = pd.concat([df["h"] - df["l"], (df["h"] - pc).abs(), (df["l"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, min_periods=n).mean()


def htf_trend(base_index: pd.DatetimeIndex, htf: str, ema_len: int) -> np.ndarray:
    """+1/-1/0 trend of close vs EMA on the last completed HTF bar, aligned to base bars."""
    h = load(htf)
    tr = np.sign(h["c"] - h["c"].ewm(span=ema_len, min_periods=ema_len).mean()).shift(1)
    return tr.reindex(base_index, method="ffill").fillna(0).to_numpy(np.int8)


# ---------- entry signals (evaluated at bar close) ----------
def _rsi(c: pd.Series, p: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / p, min_periods=p).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / p, min_periods=p).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def raw_signal(df: pd.DataFrame, fam: str, p: dict) -> np.ndarray:
    """Return +1 (long setup), -1 (short setup) or 0 per bar."""
    c = df["c"]
    if fam == "ema_cross":
        f, s = c.ewm(span=p["fast"]).mean(), c.ewm(span=p["slow"]).mean()
        up, dn = (f > s) & (f.shift(1) <= s.shift(1)), (f < s) & (f.shift(1) >= s.shift(1))
    elif fam == "donchian":
        hh, ll = df["h"].rolling(p["n"]).max().shift(1), df["l"].rolling(p["n"]).min().shift(1)
        up, dn = c > hh, c < ll
    elif fam == "rsi_pullback":
        r = _rsi(c, p["rsi_p"])
        up, dn = r < p["th"], r > 100 - p["th"]
    elif fam == "ema_pullback":  # trend by slow EMA, enter when price closes back through fast EMA
        f, s = c.ewm(span=p["fast"]).mean(), c.ewm(span=p["slow"]).mean()
        up = (f > s) & (c > f) & (c.shift(1) <= f.shift(1))
        dn = (f < s) & (c < f) & (c.shift(1) >= f.shift(1))
    else:
        raise ValueError(fam)
    return (up.astype(np.int8) - dn.astype(np.int8)).to_numpy()


def window_mask(index: pd.DatetimeIndex, name: str) -> np.ndarray:
    hr = index.hour + index.minute / 60
    if name == "all":
        return np.ones(len(index), bool)
    if name == "cash":  # US cash session, server time
        return np.asarray((hr >= 16.5) & (hr < 23))
    if name == "thai":  # entry bar opens within 20:00-22:00 Thai time (UTC+7), DST-aware
        ny = (index - pd.Timedelta(hours=7)).tz_localize("America/New_York", ambiguous=True, nonexistent="shift_forward")
        th = ny.tz_convert("Asia/Bangkok")
        h = th.hour + th.minute / 60
        return np.asarray((h >= 20) & (h < 22))
    if name == "operator":  # first 90 min after cash open, reachable in the 20:00-22:00 Thai window
        return np.asarray((hr >= 16.5) & (hr < 18))
    raise ValueError(name)


@njit(cache=True)
def _sim(o, h, l, c, spr, atrv, sig, ok, sl_mult, rr, max_hold, slip):
    n = len(c)
    ent = np.empty(n, np.int64)
    ex = np.empty(n, np.int64)
    rs = np.empty(n)
    k = 0
    pos = 0
    entry = stop = tgt = d = 0.0
    ei = 0
    for j in range(1, n):
        if pos == 0:
            s = sig[j - 1]
            if s != 0 and ok[j] and atrv[j - 1] > 0:
                pos = s
                entry = o[j]
                d = sl_mult * atrv[j - 1]
                stop = entry - pos * d
                tgt = entry + pos * rr * d if rr > 0 else np.nan
                ei = j
            else:
                continue
        # manage the open position on bar j
        px = np.nan
        if pos == 1:
            if l[j] <= stop:
                px = min(stop, o[j]) if j > ei else stop
            elif rr > 0 and h[j] >= tgt:
                px = tgt
        else:
            if h[j] >= stop:
                px = max(stop, o[j]) if j > ei else stop
            elif rr > 0 and l[j] <= tgt:
                px = tgt
        if np.isnan(px) and (j - ei + 1 >= max_hold or j == n - 1):
            px = c[j]
        if not np.isnan(px):
            cost = max(spr[ei], SPREAD_FLOOR) + slip
            ent[k] = ei
            ex[k] = j
            rs[k] = (pos * (px - entry) - cost) / d
            k += 1
            pos = 0
    return ent[:k], ex[:k], rs[:k]


def simulate(cfg: dict):
    """Run one setup. Returns (entry_times, R-multiples net of cost)."""
    df = load(cfg["base"])
    sig = raw_signal(df, cfg["fam"], cfg["p"]).astype(np.int8)
    for htf, ln in cfg["htf"]:
        t = htf_trend(df.index, htf, ln)
        sig = np.where(sig == t, sig, 0).astype(np.int8)  # long needs trend +1, short needs -1
    if cfg["dir"] == "long":
        sig = np.where(sig > 0, sig, 0).astype(np.int8)
    elif cfg["dir"] == "short":
        sig = np.where(sig < 0, sig, 0).astype(np.int8)
    ok = window_mask(df.index, cfg["window"])
    a = atr(df).to_numpy()
    ent, ex, r = _sim(df["o"].to_numpy(), df["h"].to_numpy(), df["l"].to_numpy(), df["c"].to_numpy(),
                      df["spr"].to_numpy(), a, sig, ok, float(cfg["sl"]), float(cfg["rr"]),
                      int(cfg["hold"]), float(cfg.get("slip", 0.5)))
    return df.index[ent], r


def stats(times: pd.DatetimeIndex, r: np.ndarray, start: str, end: str, risk: float = 0.01) -> dict:
    m = (times >= start) & (times < end)
    x = r[m]
    n = len(x)
    if n < 2:
        return dict(n=n, exp=np.nan, pf=np.nan, win=np.nan, t=np.nan, cagr=np.nan, mdd=np.nan)
    gp, gl = x[x > 0].sum(), -x[x < 0].sum()
    eq = np.cumprod(1 + risk * x)
    mdd = (eq / np.maximum.accumulate(np.r_[1.0, eq])[1:] - 1).min()
    yrs = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    return dict(n=n, exp=x.mean(), pf=gp / gl if gl > 0 else np.inf, win=(x > 0).mean(),
                t=x.mean() / (x.std(ddof=1) / np.sqrt(n)) if x.std() > 0 else 0.0,
                cagr=eq[-1] ** (1 / yrs) - 1 if eq[-1] > 0 else -1.0, mdd=mdd)

