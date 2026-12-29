import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.backtest.engine import run_backtest, metrics  # noqa: E402
from src.signals.ewmac import combined_forecast  # noqa: E402
from src.sizing.vol_target import instrument_vol, idm, target_positions  # noqa: E402

NAMES = ["US30", "NAS100", "SPX500", "XAUUSD"]
VOL_TARGET = 0.20


def load(names):
    return pd.DataFrame({n: pd.read_parquet(ROOT / "data" / "raw" / f"{n}.parquet")["Close"] for n in names})


def run(names, cost_bps, start=None):
    px = load(names)
    if start:
        px = px[px.index >= start]
    px = px.ffill()
    fc = pd.DataFrame({n: combined_forecast(px[n].dropna()) for n in names}).reindex(px.index)
    vol = pd.DataFrame({n: instrument_vol(px[n].dropna()) for n in names}).reindex(px.index)
    # use only dates where all instruments have signals so IDM/N is consistent
    ok = fc.notna().all(axis=1) & vol.notna().all(axis=1)
    px, fc, vol = px[ok], fc[ok], vol[ok]
    m = idm(px.pct_change().dropna())
    tgt = target_positions(fc, vol, VOL_TARGET, m)
    res = run_backtest(px, tgt, cost_bps)
    return res, tgt, m, px


def fmt(d):
    return {k: round(v, 3) for k, v in d.items()}


if __name__ == "__main__":
    for names in (NAMES, ["US30"], ["US30", "NAS100", "SPX500"]):
        for c in (1, 3):
            res, tgt, m, px = run(names, c)
            r = res["net"]
            print(names, f"cost={c}bp IDM={m:.2f} {r.index[0].date()}->{r.index[-1].date()}")
            print("  ", fmt(metrics(r)), "turnover/yr", round(tgt.diff().abs().sum(axis=1).mean() * 252, 1),
                  "avg gross", round(tgt.abs().sum(axis=1).mean(), 2))
    res, *_ = run(NAMES, 3)
    r = res["net"]
    print("\nBy year (4 instruments, 3bp):")
    print((r.groupby(r.index.year).apply(lambda x: (1 + x).prod() - 1) * 100).round(1).to_string())
    print("\nFirst half vs second half:")
    h = len(r) // 2
    print("H1", fmt(metrics(r.iloc[:h])), "\nH2", fmt(metrics(r.iloc[h:])))
