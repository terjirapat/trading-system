"""Same EWMAC rules as run_ewmac.py, but instruments enter when their data starts."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.backtest.engine import run_backtest, metrics  # noqa: E402
from src.signals.ewmac import combined_forecast  # noqa: E402
from src.sizing.vol_target import instrument_vol, idm  # noqa: E402

VOL_TARGET = 0.20
GROUPS = {
    "equity_us": ["US30", "NAS100", "SPX500"],
    "equity_intl": ["GER40", "JP225", "UK100"],
    "fx": ["EURUSD", "USDJPY", "AUDUSD", "USDCAD", "GBPUSD"],
    "metals": ["XAUUSD", "XAGUSD", "COPPER"],
    "energy": ["USOIL"],
    "bond": ["US10Y_FUT"],
}


def load(names):
    return pd.DataFrame({n: pd.read_parquet(ROOT / "data" / "raw" / f"{n}.parquet")["Close"] for n in names})


def run(names, cost_bps, start="2003-01-01"):
    px = load(names)
    px = px[px.index >= start].ffill(limit=5)
    fc = pd.DataFrame({n: combined_forecast(px[n].dropna()) for n in names}).reindex(px.index)
    vol = pd.DataFrame({n: instrument_vol(px[n].dropna()) for n in names}).reindex(px.index)
    n_av = fc.notna().sum(axis=1).replace(0, np.nan)
    m = idm(px.pct_change().dropna(how="all").fillna(0))
    pos = (fc / 10 * VOL_TARGET / vol * m).div(n_av, axis=0).clip(-3, 3).fillna(0)
    pos = pos[n_av.notna()]
    res = run_backtest(px.loc[pos.index], pos, cost_bps)
    res = res[n_av.reindex(res.index).notna()]
    return res, pos, m


def show(label, names, cost):
    res, pos, m = run(names, cost)
    r = res["net"]
    mt = metrics(r)
    print(f"{label:28s} n={len(names):2d} cost={cost}bp IDM={m:.2f} CAGR={mt['cagr']:.3f} vol={mt['vol']:.3f} "
          f"Sharpe={mt['sharpe']:.2f} maxDD={mt['max_dd']:.2f} skew={mt['skew']:.2f}")
    return r


if __name__ == "__main__":
    allnames = [n for g in GROUPS.values() for n in g]
    for c in (3, 5):
        show("ALL", allnames, c)
    show("US equities only", GROUPS["equity_us"], 3)
    for g, ns in GROUPS.items():
        show(f"only {g}", ns, 3)
    show("ALL minus bond", [n for n in allnames if n != "US10Y_FUT"], 3)
    show("fx+metals+energy+intl", GROUPS["fx"] + GROUPS["metals"] + GROUPS["energy"] + GROUPS["equity_intl"], 3)
    r = run(allnames, 3)[0]["net"]
    print("\nBy year ALL 3bp (%):")
    print((r.groupby(r.index.year).apply(lambda x: (1 + x).prod() - 1) * 100).round(1).to_string())
    h = len(r) // 2
    print("H1", {k: round(v, 2) for k, v in metrics(r.iloc[:h]).items()})
    print("H2", {k: round(v, 2) for k, v in metrics(r.iloc[h:]).items()})
