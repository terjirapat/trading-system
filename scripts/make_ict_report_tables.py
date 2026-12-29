"""Turn results/ict_summary.csv into markdown tables (used by docs/ICT_BACKTEST_REPORT.md)."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
s = pd.read_csv(ROOT / "results" / "ict_summary.csv")
NM = {"all_days": "เทรดทุกวัน", "skip_news_day": "งดวันมีข่าวแรง", "skip_news_window": "งดเฉพาะข่าว 07-10 ET"}


def tab(bias):
    d = s[(s.bias == bias) & (s.n > 0)]
    out = ["| Setup | TF | ข่าว | ไม้ | Win% | avgR | sumR | PF | maxDD(R) | เงินสุดท้าย $ | CAGR | maxDD $ |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        out.append(f"| {r.setup} | {r.tf} | {NM[r.news]} | {int(r.n)} | {r.win*100:.0f}% | {r.avg_r:+.2f} | "
                   f"{r.sum_r:+.1f} | {r.pf:.2f} | {r.maxdd_r:.1f} | {r.usd_final:.0f} | "
                   f"{r.usd_cagr*100:+.1f}% | {r.usd_maxdd*100:.0f}% |")
    return "\n".join(out)


(ROOT / "results" / "_tab_spec.md").write_text(tab("daily_close"), encoding="utf-8")
(ROOT / "results" / "_tab_none.md").write_text(tab("none"), encoding="utf-8")
print("ok")
