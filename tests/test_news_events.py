import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "data"))
import fetch_news_fred as n  # noqa: E402


def test_to_utc_handles_dst():
    assert n.to_utc("2024-01-05", "08:30") == pd.Timestamp("2024-01-05 13:30")  # EST
    assert n.to_utc("2024-07-05", "08:30") == pd.Timestamp("2024-07-05 12:30")  # EDT


def test_build_events_sorted_and_includes_fomc():
    df = n.build_events({"NFP": ["2024-07-05", "2024-06-07"]})
    assert df.timestamp_utc.is_monotonic_increasing
    assert (df.event == "FOMC").sum() == len(n.FOMC_DATES)
    assert pd.Timestamp("2024-07-05 12:30") in set(df.timestamp_utc)


def test_blackout_window():
    ev = pd.DataFrame({"timestamp_utc": [pd.Timestamp("2024-07-05 12:30")],
                       "event": ["NFP"], "impact": ["high"]})
    t = pd.DatetimeIndex(["2024-07-05 11:59", "2024-07-05 12:00", "2024-07-05 12:30",
                          "2024-07-05 13:30", "2024-07-05 13:31"])
    m = n.blackout_mask(t, ev, before_min=30, after_min=60)
    assert m.tolist() == [False, True, True, True, False]


def test_to_broker_is_et_plus_5():
    assert n.to_broker(pd.Timestamp('2024-07-05 12:30')) == pd.Timestamp('2024-07-05 13:30')
    assert n.to_broker(pd.Timestamp('2024-01-05 13:30')) == pd.Timestamp('2024-01-05 13:30')

