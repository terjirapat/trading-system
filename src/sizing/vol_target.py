"""Carver volatility-targeted position sizing. Positions are notional / equity."""
import numpy as np
import pandas as pd


def instrument_vol(close: pd.Series, span: int = 35) -> pd.Series:
    """Annualised vol of returns: 70% EW + 30% 10y average of the EW vol (Carver)."""
    ew = close.pct_change().ewm(span=span, min_periods=span).std() * np.sqrt(252)
    return 0.7 * ew + 0.3 * ew.rolling(2520, min_periods=252).mean()


def idm(returns: pd.DataFrame, cap: float = 2.5) -> float:
    c = returns.corr().clip(lower=0).to_numpy()
    w = np.ones(len(c)) / len(c)
    return min(1 / np.sqrt(w @ c @ w), cap)


def target_positions(forecasts: pd.DataFrame, vols: pd.DataFrame, vol_target: float,
                     idm_value: float, max_notional: float = 3.0) -> pd.DataFrame:
    n = forecasts.shape[1]
    pos = forecasts / 10.0 * vol_target / vols * idm_value / n
    return pos.clip(-max_notional, max_notional)
