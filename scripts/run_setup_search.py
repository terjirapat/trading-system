"""Random search of US30 intraday multi-timeframe setups with train/validation/test split.

Selection uses TRAIN then VALIDATION only. TEST is evaluated once, for finalists, at the end.
Usage: python scripts/run_setup_search.py [n_configs] [seed]
"""
import copy
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.research import mtf_sim as ms  # noqa: E402

TRAIN = ("2019-07-01", "2023-01-01")
VAL = ("2023-01-01", "2025-01-01")
TEST = ("2025-01-01", "2027-01-01")
MIN_TRAIN_N, MIN_VAL_N = 100, 40

BASES = ["M15", "M30", "H1"]
HTF_CHOICES = ["H1", "H4", "D1"]


WINDOWS = None  # set from argv: restrict entry window


def sample(rng) -> dict:
    base = rng.choice(BASES)
    fam = rng.choice(["ema_cross", "donchian", "rsi_pullback", "ema_pullback"])
    if fam == "ema_cross":
        f = int(rng.choice([5, 8, 12, 20, 30])); p = dict(fast=f, slow=int(f * rng.choice([2, 3, 4, 6])))
    elif fam == "ema_pullback":
        f = int(rng.choice([10, 20, 34])); p = dict(fast=f, slow=int(f * rng.choice([2, 3, 5])))
    elif fam == "donchian":
        p = dict(n=int(rng.choice([10, 20, 30, 50, 80, 120])))
    else:
        p = dict(rsi_p=int(rng.choice([2, 3, 5, 7, 14])), th=int(rng.choice([10, 15, 20, 25, 30])))
    cands = [t for t in HTF_CHOICES if ms.TF_MIN[t] > ms.TF_MIN[base]]
    k = int(rng.choice([0, 1, 1, 2]))
    htf = []
    for t in rng.choice(cands, size=min(k, len(cands)), replace=False):
        htf.append((str(t), int(rng.choice([20, 50, 100, 200]))))
    return dict(base=str(base), fam=str(fam), p=p, htf=htf,
                dir=str(rng.choice(["both", "both", "long"])),
                window=str(rng.choice(WINDOWS)),
                sl=float(rng.choice([1.0, 1.5, 2.0, 3.0])), rr=float(rng.choice([0, 1.0, 1.5, 2.0, 3.0])),
                hold=int(rng.choice([8, 16, 32, 64, 128])))


def jitter(cfg: dict, rng) -> dict:
    c = copy.deepcopy(cfg)
    for k, v in c["p"].items():
        c["p"][k] = max(2, int(round(v * rng.uniform(0.8, 1.25))))
    if c["p"].get("fast") and c["p"]["slow"] <= c["p"]["fast"]:
        c["p"]["slow"] = c["p"]["fast"] + 2
    c["htf"] = [(t, max(5, int(round(n * rng.uniform(0.8, 1.25))))) for t, n in c["htf"]]
    c["sl"] = round(c["sl"] * rng.uniform(0.8, 1.25), 2)
    if c["rr"] > 0:
        c["rr"] = round(c["rr"] * rng.uniform(0.8, 1.25), 2)
    c["hold"] = max(2, int(round(c["hold"] * rng.uniform(0.8, 1.25))))
    return c


def flat(cfg, split_stats) -> dict:
    row = dict(base=cfg["base"], fam=cfg["fam"], p=json.dumps(cfg["p"]), htf=json.dumps(cfg["htf"]),
               dir=cfg["dir"], window=cfg["window"], sl=cfg["sl"], rr=cfg["rr"], hold=cfg["hold"])
    for name, s in split_stats.items():
        for k, v in s.items():
            row[f"{name}_{k}"] = v
    return row


def evaluate(cfg, splits):
    t, r = ms.simulate(cfg)
    return {name: ms.stats(t, r, *rng_) for name, rng_ in splits.items()}


def main():
    n_cfg = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    global WINDOWS
    WINDOWS = sys.argv[3].split(",") if len(sys.argv) > 3 else ["all", "cash", "operator"]
    rng = np.random.default_rng(seed)
    tag = "_".join(WINDOWS)
    out = ROOT / "results"; out.mkdir(exist_ok=True)

    # Stage 1: train only
    t0 = time.time(); rows, cfgs = [], []
    for i in range(n_cfg):
        cfg = sample(rng)
        s = evaluate(cfg, {"train": TRAIN})
        rows.append(flat(cfg, s)); cfgs.append(cfg)
        if (i + 1) % 500 == 0:
            print(f"  {i + 1}/{n_cfg} configs, {time.time() - t0:.0f}s", flush=True)
    df = pd.DataFrame(rows)
    ok = df[(df.train_n >= MIN_TRAIN_N) & (df.train_pf > 1.15) & (df.train_exp > 0)]
    print(f"train passers: {len(ok)} / {n_cfg}")
    top = ok.sort_values("train_t", ascending=False).head(300).index

    # Stage 2: validation for top-300 by train
    v = []
    for i in top:
        s = evaluate(cfgs[i], {"train": TRAIN, "val": VAL})
        v.append((i, flat(cfgs[i], s)))
    vdf = pd.DataFrame([r for _, r in v], index=[i for i, _ in v])
    keep = vdf[(vdf.val_n >= MIN_VAL_N) & (vdf.val_exp > 0) & (vdf.val_pf > 1.1)].copy()
    # yearly consistency on train+val (2020-2024): positive expectancy in >= 4 of 5 years
    yrs = []
    for i in keep.index:
        tt, rr = ms.simulate(cfgs[i])
        ye = [ms.stats(tt, rr, f"{y}-01-01", f"{y + 1}-01-01")["exp"] for y in range(2020, 2025)]
        yrs.append(int(np.nansum(np.array(ye) > 0)))
    keep["years_pos"] = yrs
    keep = keep[keep.years_pos >= 4].copy()
    keep["score"] = np.minimum(keep.train_t, keep.val_t)
    keep = keep.sort_values("score", ascending=False).head(10)
    print(f"validation survivors (top 10 kept): {len(keep)}")

    # Stage 3: jitter robustness (train+val) and one-shot test for finalists
    final = []
    jr = np.random.default_rng(seed + 100)
    for i, row in keep.iterrows():
        cfg = cfgs[i]
        ex = []
        for _ in range(30):
            s = evaluate(jitter(cfg, jr), {"tv": (TRAIN[0], VAL[1])})["tv"]
            ex.append(s["exp"])
        ex = np.array(ex, float)
        s = evaluate(cfg, {"train": TRAIN, "val": VAL, "test": TEST, "all": (TRAIN[0], TEST[1])})
        r = flat(cfg, s); r["years_pos"] = int(row.years_pos)
        r["jitter_pos_frac"] = float(np.nanmean(ex > 0)); r["jitter_med_exp"] = float(np.nanmedian(ex))
        final.append(r)
    fdf = pd.DataFrame(final)
    df.to_csv(out / f"search_all_{tag}_seed{seed}.csv", index=False)
    fdf.to_csv(out / f"search_finalists_{tag}_seed{seed}.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 50)
    cols = ["base", "fam", "p", "htf", "dir", "window", "sl", "rr", "hold",
            "years_pos", "train_n", "train_exp", "val_n", "val_exp", "test_n", "test_exp", "test_pf",
            "test_cagr", "test_mdd", "jitter_pos_frac"]
    print(fdf[cols].round(3).to_string())


if __name__ == "__main__":
    main()



