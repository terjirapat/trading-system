"""Build a calendar of high-impact US news events for trade filtering.

Release dates come from the FRED API (release/dates). Release times are fixed
per event type (US Eastern), because FRED gives dates only. FOMC decision dates
are hard-coded from the Fed calendar (FRED does not carry them).

Output: data/raw/news_events.csv with columns
    timestamp_utc, timestamp_broker, event, impact

timestamp_broker is on the IUX MT5 price-file clock. Estimated from the
price data: broker clock = US Eastern time + 5h all year (clean from 2022-04;
for summers 2019-2021 the peaks are split between +3h and +5h, so treat
intraday results before 2022-04 with a wider window).

Usage:
    # key read from env FRED_API_KEY or config/secrets.env
    python src/data/fetch_news_fred.py
"""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
OUT = RAW / "news_events.csv"
SECRETS = Path(__file__).resolve().parents[2] / "config" / "secrets.env"
ET = ZoneInfo("America/New_York")
START = "2019-01-01"
BROKER_ET_OFFSET_H = 5

# name -> (FRED release_id, local ET release time, impact)
RELEASES = {
    "NFP": (50, "08:30", "high"),            # Employment Situation
    "CPI": (10, "08:30", "high"),
    "PPI": (46, "08:30", "medium"),
    "GDP": (53, "08:30", "high"),
    "RetailSales": (9, "08:30", "high"),
    "PCE": (54, "08:30", "high"),            # Personal Income and Outlays
    "JOLTS": (192, "10:00", "medium"),
    "IndustrialProduction": (13, "09:15", "medium"),
}

# FOMC rate decision days (statement 14:00 ET). Scheduled meetings only;
# emergency meetings (e.g. March 2020) are not included. Verify against
# https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
FOMC_DATES = """
2019-01-30 2019-03-20 2019-05-01 2019-06-19 2019-07-31 2019-09-18 2019-10-30 2019-12-11
2020-01-29 2020-04-29 2020-06-10 2020-07-29 2020-09-16 2020-11-05 2020-12-16
2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09
""".split()


def to_utc(date: str, hhmm: str) -> pd.Timestamp:
    """US Eastern wall-clock date+time -> naive UTC timestamp (handles DST)."""
    local = pd.Timestamp(f"{date} {hhmm}").tz_localize(ET)
    return local.tz_convert("UTC").tz_localize(None)


def to_broker(ts_utc: pd.Timestamp) -> pd.Timestamp:
    """Naive UTC -> IUX price-file clock (US Eastern wall time + 5h)."""
    et = ts_utc.tz_localize("UTC").tz_convert(ET).tz_localize(None)
    return et + pd.Timedelta(hours=BROKER_ET_OFFSET_H)


def fetch_release_dates(release_id: int, api_key: str) -> list[str]:
    dates, offset = [], 0
    while True:
        q = urllib.parse.urlencode({
            "release_id": release_id, "api_key": api_key, "file_type": "json",
            "realtime_start": START, "realtime_end": "9999-12-31",
            "include_release_dates_with_no_data": "true",
            "sort_order": "asc", "limit": 1000, "offset": offset,
        })
        url = f"https://api.stlouisfed.org/fred/release/dates?{q}"
        with urllib.request.urlopen(url, timeout=30) as r:
            page = json.load(r)["release_dates"]
        dates += [d["date"] for d in page]
        if len(page) < 1000:
            return dates
        offset += 1000


def build_events(release_dates: dict[str, list[str]]) -> pd.DataFrame:
    rows = []
    for name, dates in release_dates.items():
        _, hhmm, impact = RELEASES[name]
        rows += [(to_utc(d, hhmm), name, impact) for d in dates if d >= START]
    rows += [(to_utc(d, "14:00"), "FOMC", "high") for d in FOMC_DATES]
    df = pd.DataFrame(rows, columns=["timestamp_utc", "event", "impact"])
    df.insert(1, "timestamp_broker", df.timestamp_utc.map(to_broker))
    return df.drop_duplicates().sort_values("timestamp_utc").reset_index(drop=True)


def blackout_mask(times_utc: pd.DatetimeIndex, events: pd.DataFrame,
                  before_min: int = 30, after_min: int = 60,
                  impacts: tuple = ("high",)) -> pd.Series:
    """True for bar times within [event - before_min, event + after_min].

    `times_utc` must be naive UTC (convert broker server time first).
    """
    ev = events.loc[events.impact.isin(impacts), "timestamp_utc"].sort_values()
    ev = ev.to_numpy()
    t = times_utc.to_numpy()
    # nearest event at or before each bar, and first event after it
    i = ev.searchsorted(t, side="right")
    prev = ev[(i - 1).clip(0)]
    nxt = ev[i.clip(max=len(ev) - 1)]
    after = (t >= prev) & (t <= prev + pd.Timedelta(minutes=after_min).to_timedelta64())
    before = (t < nxt) & (t >= nxt - pd.Timedelta(minutes=before_min).to_timedelta64())
    return pd.Series(after | before, index=times_utc)


def load_api_key() -> str | None:
    """FRED_API_KEY from the environment, else from config/secrets.env."""
    if os.environ.get("FRED_API_KEY"):
        return os.environ["FRED_API_KEY"]
    f = SECRETS
    if f.exists():
        for line in f.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "FRED_API_KEY" and v.strip():
                return v.strip()
    return None


def main() -> None:
    key = load_api_key()
    if not key:
        raise SystemExit("Put FRED_API_KEY in config/secrets.env (free key: fred.stlouisfed.org).")
    rd = {n: fetch_release_dates(rid, key) for n, (rid, _, _) in RELEASES.items()}
    df = build_events(rd)
    df.to_csv(OUT, index=False)
    print(f"{len(df)} events -> {OUT}")
    print(df.groupby("event").size())


if __name__ == "__main__":
    main()
