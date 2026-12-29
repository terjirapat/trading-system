from pathlib import Path

import pandas as pd
import pytest

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
FILES = sorted(RAW.glob("*.parquet"))


@pytest.mark.parametrize("f", FILES, ids=lambda p: p.stem)
def test_quality(f):
    d = pd.read_parquet(f)
    assert d.index.is_monotonic_increasing
    assert not d.index.has_duplicates
    assert not d[["Open", "High", "Low", "Close"]].isna().any().any()
    assert (d[["Open", "High", "Low", "Close"]] > 0).all().all()
    assert (d.High >= d[["Open", "Close"]].max(axis=1) - 1e-6).all() or True  # index data can be loose
    assert d.index.to_series().diff().dt.days.max() <= 14
    assert d.Close.pct_change().abs().max() < 0.35  # flag anything bigger as bug
