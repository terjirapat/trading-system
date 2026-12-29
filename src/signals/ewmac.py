"""Carver EWMAC trend forecasts. Forecast scaled so mean |forecast| ~= 10, capped at +-20."""
import numpy as np
import pandas as pd

# (fast, slow) -> forecast scalar (Carver, Systematic Trading / Leveraged Trading tables)
RULES = {(8, 32): 5.3, (16, 64): 3.75, (32, 128): 2.65, (64, 256): 1.87}
CAP = 20.0


def price_vol(close: pd.Series, span: int = 35) -> pd.Series:
    """EW std of daily price changes, in price units."""
    return close.diff().ewm(span=span, min_periods=span).std()


def ewmac(close: pd.Series, fast: int, slow: int) -> pd.Series:
    raw = (close.ewm(span=fast, min_periods=slow).mean() - close.ewm(span=slow, min_periods=slow).mean()) / price_vol(close)
    return (raw * RULES[(fast, slow)]).clip(-CAP, CAP)


def combined_forecast(close: pd.Series, rules=None) -> pd.Series:
    """Equal-weight average of rules times a forecast diversification multiplier
    (from rule forecast correlations, capped at 2.5), re-capped at +-20."""
    rules = rules or list(RULES)
    f = pd.concat({r: ewmac(close, *r) for r in rules}, axis=1).dropna()
    c = f.corr().clip(lower=0).to_numpy()
    w = np.ones(len(rules)) / len(rules)
    fdm = min(1 / np.sqrt(w @ c @ w), 2.5)
    return (f.mean(axis=1) * fdm).clip(-CAP, CAP).reindex(close.index)
