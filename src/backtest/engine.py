"""Vectorised daily backtest engine.

Convention (prevents look-ahead): a target position computed from data up to
close of day t is only held from close t to close t+1, i.e. it earns return
of day t+1. Positions are expressed as notional / equity (1.0 = 100% long).
"""
import numpy as np
import pandas as pd


def run_backtest(close: pd.DataFrame, target: pd.DataFrame, cost_bps: float = 1.0) -> pd.DataFrame:
    """close, target: DataFrames (date x instrument). cost_bps: one-way cost per unit of turnover.

    Returns DataFrame with columns: gross, cost, net (portfolio daily returns).
    """
    ret = close.pct_change()
    pos = target.reindex(close.index).shift(1).fillna(0.0)  # trade at the next bar
    gross = (pos * ret.fillna(0.0)).sum(axis=1)
    turnover = pos.diff().abs().fillna(pos.abs()).sum(axis=1)
    cost = turnover * cost_bps / 1e4
    return pd.DataFrame({"gross": gross, "cost": cost, "net": gross - cost})


def metrics(r: pd.Series, periods: int = 252) -> dict:
    r = r.dropna()
    eq = (1 + r).cumprod()
    dd = eq / eq.cummax() - 1
    ann_vol = r.std() * np.sqrt(periods)
    cagr = eq.iloc[-1] ** (periods / len(r)) - 1
    downside = r[r < 0].std() * np.sqrt(periods)
    return {
        "cagr": cagr,
        "vol": ann_vol,
        "sharpe": r.mean() * periods / ann_vol if ann_vol else np.nan,
        "sortino": r.mean() * periods / downside if downside else np.nan,
        "max_dd": dd.min(),
        "skew": r.skew(),
    }
