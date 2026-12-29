"""Run the 3 ICT NY-Killzone setups on US30 across entry timeframes, bias modes and news filters.

Usage: python scripts/run_ict_backtest.py
Output: results/ict_trades.csv, results/ict_summary.csv
"""
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "research"))
import ict_backtest as ib  # noqa: E402

TFS = [1, 5, 15]
BIAS = ["daily_close", "none"]
NEWS = ["all_days", "skip_news_day", "skip_news_window"]


def main():
    t0 = time.time()
    p = ib.Params()
    m1df = ib.load_m1()
    m1df = m1df[m1df.index >= ib.START - pd.Timedelta(days=20)]
    print("M1 bars", len(m1df), m1df.index.min(), m1df.index.max(), f"{time.time()-t0:.0f}s", flush=True)
    days = ib.build_days(m1df)
    print("days", len(days), "bias counts",
          pd.Series([d.bias for d in days]).value_counts().to_dict(), flush=True)
    tfs = {k: ib.TF(ib.resample(m1df, k), k, p) for k in sorted(set(TFS + [15]))}
    mm = ib.M1(m1df)
    nd = ib.news_days()
    years = (days[-1].date - days[0].date).days / 365.25
    all_tr, rows = [], []
    for setup in ib.SETUPS:
        for tf in TFS:
            for bm in BIAS:
                tr = ib.run_setup(setup, tf, bm, m1df, days, tfs, mm, p)
                all_tr.append(tr)
                for nm in NEWS:
                    sub = ib.apply_news(tr, nm, nd)
                    s = ib.stats(sub, years)
                    s.update(setup=setup, tf=f"M{tf}", bias=bm, news=nm)
                    rows.append(s)
                print(setup, tf, bm, len(tr), f"{time.time()-t0:.0f}s", flush=True)
    out = ROOT / "results"
    pd.concat([t for t in all_tr if not t.empty]).to_csv(out / "ict_trades.csv", index=False)
    res = pd.DataFrame(rows)
    cols = ["setup", "tf", "bias", "news", "n", "win", "avg_r", "sum_r", "pf", "maxdd_r",
            "med_risk_pts", "usd_final", "usd_cagr", "usd_maxdd", "skipped_minlot", "stopped30"]
    res = res[[c for c in cols if c in res.columns]]
    res.to_csv(out / "ict_summary.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 200)
    print(res.round(3).to_string())
    print("years", round(years, 2))


if __name__ == "__main__":
    main()
