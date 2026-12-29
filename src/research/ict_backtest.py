"""ICT New York Killzone backtest for US30 (3 setups, multi-timeframe, news filter).

Spec: docs/ICT_EA_SPEC.md section 17. Data: IUX MT5 M1 export.

Clock: the broker file clock is Europe/London time from 2022-05 onward (verified: tick-volume
spike at 09:30 America/New_York only appears with this mapping). Earlier data uses another
clock, so the test starts at 2022-05-01. All logic runs on America/New_York (ET) naive time.

No-look-ahead conventions
- A signal is built from bars that are fully closed; the order exists from the close time.
- Limit entries fill when the bid/ask touches the level (short: bid=high>=E, long: ask=low+spread<=E).
- Stops are checked before targets inside the same M1 bar (worst case); on the fill bar only the stop.
- Cost = bar spread (floor 2 points) on the side that pays the ask, plus 1 point slippage on stops.
"""
from __future__ import annotations

import glob
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CACHE = ROOT / "data" / "cache"
START = pd.Timestamp("2022-05-02")
POINT = 0.1
SPREAD_FLOOR = 2.0
STOP_SLIP = 1.0
MIN_NS = 60 * 10**9
H_NS = 3600 * 10**9


@dataclass
class Params:
    body_atr: float = 1.5
    body_range: float = 0.7
    atr_n: int = 14
    buf_atr: float = 0.1
    fvg_min_atr: float = 0.1
    rr_min: float = 2.0
    win_start_h: float = 7.5
    win_end_h: float = 10.0
    force_close_h: float = 11.0
    expiry_min: int = 60
    confirm_min: int = 60
    asian_min: float = 0.15
    asian_max: float = 0.6
    sl_cap_pts: float = 0.0  # 0 = off


# --------------------------------------------------------------------------- data
def load_m1() -> pd.DataFrame:
    """M1 bars on ET naive time with columns o,h,l,c,spr (price units)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    pk = CACHE / "us30_m1_et.pkl"
    if pk.exists():
        return pd.read_pickle(pk)
    f = glob.glob(str(RAW / "US30.iux_M1_*.csv"))[0]
    d = pd.read_csv(f, sep="\t", usecols=[0, 1, 2, 3, 4, 5, 8])
    d.columns = ["d", "t", "o", "h", "l", "c", "spr"]
    d = d[d["d"] >= "2022.04.01"]
    ts = pd.to_datetime(d["d"] + " " + d["t"], format="%Y.%m.%d %H:%M:%S")
    idx = pd.DatetimeIndex(ts).tz_localize("Europe/London", ambiguous="NaT", nonexistent="NaT")
    ok = ~pd.isna(idx)
    et = idx[ok].tz_convert("America/New_York").tz_localize(None)
    out = pd.DataFrame({"o": d["o"].values[ok], "h": d["h"].values[ok], "l": d["l"].values[ok],
                        "c": d["c"].values[ok], "spr": d["spr"].values[ok] * POINT}, index=et)
    out = out[~out.index.duplicated()].sort_index()
    out.to_pickle(pk)
    return out


def resample(m1: pd.DataFrame, tf: int) -> pd.DataFrame:
    if tf == 1:
        return m1
    r = m1.resample(f"{tf}min", label="left", closed="left").agg(
        {"o": "first", "h": "max", "l": "min", "c": "last", "spr": "max"})
    return r.dropna()


def atr_arr(h, l, c, n):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    return pd.Series(tr).ewm(alpha=1 / n, min_periods=n).mean().to_numpy()


class OT:
    """Oriented bar arrays. d=-1: short space (as is). d=+1: flipped so that the same
    short-space logic describes a long trade. Prices are mapped back by negation."""

    def __init__(self, o, h, l, c, t, atr, minutes):
        self.o, self.h, self.l, self.c = o, h, l, c
        self.t, self.atr, self.m = t, atr, minutes
        n = len(o)
        pl = np.full(n, np.nan)
        j = np.arange(1, n - 1)
        piv = (l[j] < l[j - 1]) & (l[j] < l[j + 1])
        pl[j[piv] + 1] = l[j[piv]]  # confirmed one bar later
        self.last_pl = pd.Series(pl).ffill().to_numpy()


class TF:
    def __init__(self, df: pd.DataFrame, minutes: int, p: Params):
        self.m = minutes
        self.t = df.index.values.astype("datetime64[ns]").astype(np.int64)
        o, h, l, c = (df[k].to_numpy(float) for k in "ohlc")
        atr = atr_arr(h, l, c, p.atr_n)
        self.short = OT(o, h, l, c, self.t, atr, minutes)
        self.long = OT(-o, -l, -h, -c, self.t, atr, minutes)

    def ori(self, d):
        return self.long if d == 1 else self.short


# --------------------------------------------------------------------------- daily context
@dataclass
class Day:
    date: pd.Timestamp
    t0: int
    bias: int
    pdh: float
    pdl: float
    pwh: float
    pwl: float
    otd: float
    ah: float
    al: float
    lh: float
    ll: float
    datr: float


def build_days(m1: pd.DataFrame) -> list[Day]:
    day = m1.index.normalize()
    g = m1.groupby(day)
    dd = pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(),
                       "c": g["c"].last(), "n": g["c"].size()})
    valid = dd[dd["n"] >= 600].copy()
    pc = valid["c"].shift(1)
    tr = np.maximum.reduce([valid["h"] - valid["l"], (valid["h"] - pc).abs(), (valid["l"] - pc).abs()])
    valid["atr"] = pd.Series(tr, index=valid.index).ewm(alpha=1 / 14, min_periods=14).mean()
    wk = dd.index - pd.to_timedelta(dd.index.weekday, unit="D")
    w = pd.DataFrame({"h": dd["h"].groupby(wk).max(), "l": dd["l"].groupby(wk).min()})
    t_ns = m1.index.values.astype("datetime64[ns]").astype(np.int64)
    hh, ll, oo = m1["h"].to_numpy(), m1["l"].to_numpy(), m1["o"].to_numpy()
    vdates = list(valid.index)
    out = []
    for k in range(2, len(vdates)):
        D = vdates[k]
        if D < START:
            continue
        P, PP = vdates[k - 1], vdates[k - 2]
        t0 = D.value
        bias = 0
        if valid.at[P, "c"] > valid.at[PP, "h"]:
            bias = 1
        elif valid.at[P, "c"] < valid.at[PP, "l"]:
            bias = -1
        mon = D - pd.Timedelta(days=D.weekday())
        pw = mon - pd.Timedelta(days=7)
        if pw not in w.index:
            continue

        def rng(a, b):
            i, j = np.searchsorted(t_ns, a), np.searchsorted(t_ns, b)
            if j - i < 5:
                return np.nan, np.nan
            return hh[i:j].max(), ll[i:j].min()

        ah, al = rng(t0 - 4 * H_NS, t0)
        lh, ll_ = rng(t0 + 2 * H_NS, t0 + 5 * H_NS)
        i = np.searchsorted(t_ns, t0)
        if i >= len(t_ns) or t_ns[i] - t0 > 10 * MIN_NS:
            continue
        datr = valid.at[P, "atr"]
        vals = [ah, al, lh, ll_, datr]
        if any(pd.isna(v) for v in vals):
            continue
        out.append(Day(D, t0, bias, valid.at[P, "h"], valid.at[P, "l"], w.at[pw, "h"], w.at[pw, "l"],
                       oo[i], ah, al, lh, ll_, datr))
    return out


@dataclass
class Ctx:
    """Day levels in oriented space."""
    bsl: list  # (value, available_from_ns)
    tgts: list
    otd: float
    ah: float
    al: float
    lh: float
    ll: float
    sweep_lv: list  # BSL levels for the pre-NY trend test


def make_ctx(day: Day, d: int) -> Ctx:
    s = -1.0 if d == 1 else 1.0
    if d == -1:
        pdx, pdn, pwx, pwn = day.pdh, day.pdl, day.pwh, day.pwl
        ah, al, lh, ll = day.ah, day.al, day.lh, day.ll
        otd = day.otd
    else:
        pdx, pdn, pwx, pwn = -day.pdl, -day.pdh, -day.pwl, -day.pwh
        ah, al, lh, ll = -day.al, -day.ah, -day.ll, -day.lh
        otd = -day.otd
    bsl = [(ah, day.t0), (pdx, day.t0), (pwx, day.t0), (lh, day.t0 + 5 * H_NS)]
    tgts = [al, ll, pdn, pwn]
    return Ctx(bsl, tgts, otd, ah, al, lh, ll, [ah, pdx, pwx])


# --------------------------------------------------------------------------- structure helpers
def is_disp(ot: OT, k: int, p: Params) -> bool:
    """Bearish displacement (short space)."""
    body = ot.o[k] - ot.c[k]
    rng = ot.h[k] - ot.l[k]
    a = ot.atr[k]
    return bool(rng > 0 and a == a and body >= p.body_atr * a and body / rng >= p.body_range)


def fvg_down(ot: OT, k: int, p: Params):
    """Bearish FVG with middle bar k. Needs bar k+1 closed. Returns (bottom, top) or None."""
    top, bot = ot.l[k - 1], ot.h[k + 1]
    if top - bot >= p.fvg_min_atr * ot.atr[k] and top > bot:
        return bot, top
    return None


def pick_tp(entry, sl, tgts, rr_min):
    risk = sl - entry
    if risk <= 0:
        return None
    c = [v for v in tgts if v == v and v <= entry - rr_min * risk]
    return max(c) if c else None


def win_idx(ot: OT, day_t0: int, p: Params):
    """(i0, i_first_in_window, i_last_in_window) for signal bars (closing inside the window)."""
    tf = ot.m * MIN_NS
    w0 = day_t0 + int(p.win_start_h * H_NS)
    w1 = day_t0 + int(p.win_end_h * H_NS)
    i0 = int(np.searchsorted(ot.t, day_t0))
    iw0 = int(np.searchsorted(ot.t + tf, w0))
    iw1 = int(np.searchsorted(ot.t + tf, w1, side="right")) - 1
    return i0, iw0, iw1


# --------------------------------------------------------------------------- setups (short space)
def scan_reversal(ot: OT, cx: Ctx, day: Day, p: Params):
    i0, iw0, iw1 = win_idx(ot, day.t0, p)
    out, state, lvl, swept = [], 0, None, None
    for i in range(max(i0, 2), iw1 + 1):
        if state == 0:
            for v, av in cx.bsl:
                if v == v and ot.t[i] >= av and ot.h[i] > v > ot.c[i]:
                    state, lvl, swept = 1, v, ot.h[i]
                    break
            continue
        if ot.c[i] > lvl:
            state = 0
            continue
        k = i - 1
        if k >= 1 and is_disp(ot, k, p):
            z = fvg_down(ot, k, p)
            pl = ot.last_pl[k - 1] if k >= 1 else np.nan
            if z is not None and pl == pl and ot.c[k] < pl:
                leg_low = min(ot.l[k], ot.l[i])
                eq = (swept + leg_low) / 2
                entry = z[0]
                sl = swept + p.buf_atr * ot.atr[k]
                tp = pick_tp(entry, sl, cx.tgts, p.rr_min)
                if entry >= eq and tp is not None and ot.t[i] + ot.m * MIN_NS >= day.t0:
                    out.append(dict(t_sig=ot.t[i] + ot.m * MIN_NS, entry=entry, sl=sl, tp=tp, kind="limit"))
                state = 0
                continue
        if ot.h[i] > swept and ot.c[i] < lvl:
            swept = ot.h[i]
    return out


def htf_pois(h15: OT, cx: Ctx, day: Day, p: Params):
    """POIs from M15 formed 02:00-07:30 ET, in short space, bottom >= EQ of the London range."""
    R = cx.lh - cx.ll
    if not R > 0:
        return [], None
    eq = cx.ll + 0.5 * R
    lo = int(np.searchsorted(h15.t, day.t0 + 2 * H_NS))
    hi = int(np.searchsorted(h15.t + 15 * MIN_NS, day.t0 + int(p.win_start_h * H_NS), side="right"))  # exclusive
    pois = []
    for k in range(max(lo, 1), hi - 1):
        z = fvg_down(h15, k, p)
        if z is None:
            continue
        if h15.o[k] < h15.c[k]:
            continue  # middle bar must be bearish
        later = h15.h[k + 2:hi]
        if z[0] >= eq and (len(later) == 0 or later.max() < z[1]):
            pois.append((z[0], z[1], "FVG"))
        if is_disp(h15, k, p):
            for j in range(k - 1, max(k - 6, 0), -1):
                if h15.c[j] > h15.o[j]:
                    b, tp_ = h15.o[j], h15.c[j]
                    after = h15.h[k + 1:hi]
                    if b >= eq and (len(after) == 0 or after.max() < b):
                        pois.append((b, tp_, "OB"))
                    break
    ote = (cx.ll + 0.62 * R, cx.ll + 0.79 * R, "OTE")
    pois.append(ote)
    if cx.otd >= eq:
        pois.append((cx.otd, cx.otd, "OTD"))
    pois.sort(key=lambda z: z[0])
    return pois, eq


def trend_ok(h15: OT, cx: Ctx, day: Day):
    i0 = int(np.searchsorted(h15.t, day.t0))
    i1 = int(np.searchsorted(h15.t + 15 * MIN_NS, day.t0 + 7 * H_NS, side="right"))
    if i1 - i0 < 8:
        return False
    sweep = False
    for v in cx.sweep_lv:
        if v == v and np.any((h15.h[i0:i1] > v) & (h15.c[i0:i1] < v)):
            sweep = True
    return bool(sweep and h15.c[i1 - 1] < cx.otd)


def scan_continuation(ot: OT, h15: OT, cx: Ctx, day: Day, p: Params):
    if not trend_ok(h15, cx, day):
        return []
    pois, eq = htf_pois(h15, cx, day, p)
    if not pois:
        return []
    _, iw0, iw1 = win_idx(ot, day.t0, p)
    out, state, cur, poi_i = [], 0, None, 0
    dead = set()
    for i in range(max(iw0, 2), iw1 + 1):
        if state == 0:
            for n, z in enumerate(pois):
                if n in dead:
                    continue
                if ot.c[i] > z[1]:
                    dead.add(n)
                elif ot.h[i] >= z[0]:
                    state, cur, poi_i = 1, n, i
                    break
            if state == 0:
                continue
        z = pois[cur]
        if ot.t[i] + ot.m * MIN_NS - ot.t[poi_i] > p.confirm_min * MIN_NS or ot.c[i] > z[1]:
            dead.add(cur)
            state = 0
            continue
        k = i - 1
        if k >= poi_i and is_disp(ot, k, p):
            zz = fvg_down(ot, k, p)
            pl = ot.last_pl[k - 1]
            if zz is not None and pl == pl and ot.c[k] < pl:
                entry = zz[0]
                sl = ot.h[poi_i:i + 1].max() + p.buf_atr * ot.atr[k]
                tp = pick_tp(entry, sl, cx.tgts, p.rr_min)
                if entry >= eq and tp is not None:
                    out.append(dict(t_sig=ot.t[i] + ot.m * MIN_NS, entry=entry, sl=sl, tp=tp, kind="limit"))
                dead.add(cur)
                state = 0
    return out


def scan_asian(ot: OT, cx: Ctx, day: Day, p: Params):
    w = cx.ah - cx.al
    if not (p.asian_min * day.datr <= w <= p.asian_max * day.datr):
        return []
    i0, iw0, iw1 = win_idx(ot, day.t0, p)
    out, state, b = [], 0, -1
    for i in range(max(i0, 2), iw1 + 1):
        if state == 0:
            if is_disp(ot, i, p) and ot.c[i] < cx.al:
                state, b = 1, i
            continue
        if ot.c[i] >= cx.al:
            state = 0
            if ot.c[i] > cx.ah:
                continue
        if state == 1 and i > b and ot.h[i] >= cx.al > ot.c[i] and ot.t[i] + ot.m * MIN_NS >= day.t0 + int(p.win_start_h * H_NS):
            entry_est = ot.c[i]
            sl = ot.h[i] + p.buf_atr * ot.atr[i]
            tp = pick_tp(entry_est, sl, cx.tgts, p.rr_min)
            if tp is not None:
                out.append(dict(t_sig=ot.t[i] + ot.m * MIN_NS, entry=entry_est, sl=sl, tp=tp, kind="market"))
            state = 0
    return out


# --------------------------------------------------------------------------- execution (real space)
class M1:
    def __init__(self, df):
        self.t = df.index.values.astype("datetime64[ns]").astype(np.int64)
        self.o, self.h, self.l, self.c = (df[k].to_numpy(float) for k in "ohlc")
        self.spr = np.maximum(df["spr"].to_numpy(float), SPREAD_FLOOR)


def simulate(m: M1, sg: dict, d: int, tfm: int, day_t0: int, p: Params):
    """Run one order. Returns (trade_dict | None, resolved_time_ns)."""
    w0 = day_t0 + int(p.win_start_h * H_NS)
    w1 = day_t0 + int(p.win_end_h * H_NS)
    fc = day_t0 + int(p.force_close_h * H_NS)
    act = max(sg["t_sig"], w0)
    expire = min(act + p.expiry_min * MIN_NS, w1)
    E, SL, TP2 = sg["entry"], sg["sl"], sg["tp"]
    j = int(np.searchsorted(m.t, sg["t_sig"]))
    n = len(m.t)
    fill = -1
    entry = E
    # --- wait for fill
    while j < n and m.t[j] < expire:
        tj, sp = m.t[j], m.spr[j]
        boundary = ((tj // MIN_NS) + 1) % tfm == 0
        if sg["kind"] == "market":
            if tj >= act:
                entry = m.o[j] + sp if d == 1 else m.o[j]
                fill = j
                break
        else:
            touched = (m.l[j] + sp <= E) if d == 1 else (m.h[j] >= E)
            if touched:
                if tj < act:
                    return None, tj  # setup already played out before the window opened
                fill = j
                entry = E
                break
            if boundary and ((m.c[j] <= SL) if d == 1 else (m.c[j] >= SL)):
                return None, tj
        j += 1
    if fill < 0:
        return None, expire
    risk = (entry - SL) if d == 1 else (SL - entry)
    if risk <= 0:
        return None, m.t[fill]
    if p.sl_cap_pts and risk > p.sl_cap_pts:
        return None, m.t[fill]
    tp1 = entry + d * risk
    tp2 = TP2
    sl = SL
    open1 = open2 = True
    ex1 = ex2 = np.nan
    t_exit = m.t[fill]
    first = True
    j = fill
    while j < n:
        tj, sp = m.t[j], m.spr[j]
        if tj >= fc:
            px = m.o[j] if d == 1 else m.o[j] + sp
            if open1:
                ex1, open1 = px, False
            if open2:
                ex2, open2 = px, False
            t_exit = tj
            break
        stopped = (m.l[j] <= sl) if d == 1 else (m.h[j] + sp >= sl)
        if stopped:
            px = sl - STOP_SLIP if d == 1 else sl + STOP_SLIP
            if open1:
                ex1, open1 = px, False
            if open2:
                ex2, open2 = px, False
            t_exit = tj
            break
        if not first:
            hit = lambda lv: (m.h[j] >= lv) if d == 1 else (m.l[j] + sp <= lv)
            if open1 and hit(tp1):
                ex1, open1 = tp1, False
                sl = entry
            if open2 and hit(tp2):
                ex2, open2 = tp2, False
                if open1:
                    ex1, open1 = tp2 if (d == 1 and tp2 >= tp1) or (d == -1 and tp2 <= tp1) else tp1, False
            if not open1 and not open2:
                t_exit = tj
                break
        first = False
        j += 1
    if open1 or open2:  # data ended
        px = m.c[min(j, n - 1)]
        if open1:
            ex1 = px
        if open2:
            ex2 = px
        t_exit = m.t[min(j, n - 1)]
    pnl = 0.5 * d * (ex1 - entry) + 0.5 * d * (ex2 - entry)
    return dict(t_fill=int(m.t[fill]), t_exit=int(t_exit), entry=entry, sl=SL, tp=TP2, risk=risk,
                pnl_pts=pnl, r=pnl / risk), t_exit


# --------------------------------------------------------------------------- driver
SETUPS = ("reversal", "continuation", "asian")


def run_setup(setup: str, tfm: int, bias_mode: str, m1df: pd.DataFrame, days: list[Day],
              tfs: dict[int, TF], mm: M1, p: Params) -> pd.DataFrame:
    tf = tfs[tfm]
    h15 = tfs[15]
    rows = []
    for day in days:
        if bias_mode == "daily_close":
            if day.bias == 0:
                continue
            dirs = [day.bias]
        else:
            dirs = [-1, 1]
        sigs = []
        for d in dirs:
            cx = make_ctx(day, d)
            ot = tf.ori(d)
            if setup == "reversal":
                s = scan_reversal(ot, cx, day, p)
            elif setup == "continuation":
                s = scan_continuation(ot, h15.ori(d), cx, day, p)
            else:
                s = scan_asian(ot, cx, day, p)
            for x in s:
                sg = dict(x)
                for key in ("entry", "sl", "tp"):
                    sg[key] = -sg[key] if d == 1 else sg[key]
                sg["d"] = d
                sigs.append(sg)
        sigs.sort(key=lambda z: z["t_sig"])
        last = 0
        for sg in sigs:
            if sg["t_sig"] < last:
                continue
            tr, last = simulate(mm, sg, sg["d"], tfm, day.t0, p)
            if tr is not None:
                tr.update(date=day.date, d=sg["d"], setup=setup, tf=tfm, bias=bias_mode)
                rows.append(tr)
                break
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- news and statistics
def news_days(path=RAW / "news_events.csv"):
    n = pd.read_csv(path)
    et = pd.to_datetime(n["timestamp_utc"]).dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    n["date"] = et.dt.tz_localize(None).dt.normalize()
    n["hour"] = et.dt.hour + et.dt.minute / 60
    hi = n[n["impact"] == "high"]
    all_days = set(hi["date"])
    win_days = set(hi[(hi["hour"] >= 7) & (hi["hour"] <= 10)]["date"])
    return all_days, win_days


def apply_news(tr: pd.DataFrame, mode: str, nd) -> pd.DataFrame:
    if mode == "all_days" or tr.empty:
        return tr
    all_days, win_days = nd
    bad = all_days if mode == "skip_news_day" else win_days
    return tr[~tr["date"].isin(bad)]


def dollar_sim(tr: pd.DataFrame, capital=300.0, risk=0.01, lot_step=0.01, min_lot=0.01, usd_per_pt_lot=1.0):
    """Compounding equity with lot rounding, DD>=15% half risk, DD>=30% stop."""
    eq, peak, stopped = capital, capital, False
    curve, skipped = [], 0
    for _, r in tr.sort_values("t_fill").iterrows():
        dd = 1 - eq / peak
        if dd >= 0.30:
            stopped = True
        if stopped:
            curve.append(eq)
            continue
        rk = risk * (0.5 if dd >= 0.15 else 1.0)
        lots = np.floor((eq * rk) / (r["risk"] * usd_per_pt_lot) / lot_step) * lot_step
        if lots < min_lot - 1e-12:
            skipped += 1
            curve.append(eq)
            continue
        eq += r["pnl_pts"] * lots * usd_per_pt_lot
        peak = max(peak, eq)
        curve.append(eq)
    c = np.array(curve) if curve else np.array([capital])
    pk = np.maximum.accumulate(np.r_[capital, c])
    mdd = float(((np.r_[capital, c] / pk) - 1).min())
    return dict(final=float(c[-1]), maxdd=mdd, skipped=skipped, stopped=stopped)


def stats(tr: pd.DataFrame, years: float) -> dict:
    if tr.empty:
        return dict(n=0)
    r = tr["r"].to_numpy()
    cum = np.cumsum(r)
    dd = (cum - np.maximum.accumulate(np.r_[0, cum])[1:]).min()
    gp, gl = r[r > 0].sum(), -r[r < 0].sum()
    ds = dollar_sim(tr)
    cagr = (ds["final"] / 300.0) ** (1 / years) - 1 if ds["final"] > 0 else -1.0
    return dict(n=len(r), win=float((r > 0).mean()), avg_r=float(r.mean()), sum_r=float(r.sum()),
                pf=float(gp / gl) if gl > 0 else np.inf, maxdd_r=float(dd),
                med_risk_pts=float(tr["risk"].median()), usd_final=ds["final"], usd_cagr=float(cagr),
                usd_maxdd=ds["maxdd"], skipped_minlot=ds["skipped"], stopped30=ds["stopped"])
