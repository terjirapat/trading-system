"""Fetch daily OHLCV from Yahoo Finance and save to data/raw/*.parquet.

Yahoo tickers are proxies for the IUX CFDs (CFD prices differ slightly,
e.g. broker session/close time). Replace with MT5 history export later.
"""
from pathlib import Path

import pandas as pd
import yfinance as yf

# CFD name -> Yahoo ticker
UNIVERSE = {
    "US30": "^DJI",
    "NAS100": "^NDX",
    "SPX500": "^GSPC",
    "XAUUSD": "GC=F",
    "XAGUSD": "SI=F",
    "COPPER": "HG=F",
    "USOIL": "CL=F",
    "EURUSD": "EURUSD=X",
    "USDJPY": "USDJPY=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X",
    "GBPUSD": "GBPUSD=X",
    "GER40": "^GDAXI",
    "JP225": "^N225",
    "UK100": "^FTSE",
    "US10Y_FUT": "ZN=F",
}
RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


def fetch(name: str, ticker: str) -> pd.DataFrame:
    df = yf.download(ticker, period="max", interval="1d", auto_adjust=False, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close", "Adj Close", "Volume"]].dropna(subset=["Close"])
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df.index.name = "date"
    return df


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, ticker in UNIVERSE.items():
        df = fetch(name, ticker)
        df.to_parquet(RAW / f"{name}.parquet")
        print(f"{name:7s} {ticker:6s} {len(df):6d} rows  {df.index[0].date()} -> {df.index[-1].date()}")


if __name__ == "__main__":
    main()

