import numpy as np
import pandas as pd
import pytest
from backend.data_provider import _synthetic
from backend.indicators import CATALOG, compute_indicator
from backend.backtest_engine import clean_bt_ohlc

DF = clean_bt_ohlc(_synthetic("IND", "2018-01-01", "2020-12-31", "1d"))
BENCH = clean_bt_ohlc(_synthetic("BENCH", "2018-01-01", "2020-12-31", "1d"))

def test_sma_matches_pandas():
    got = compute_indicator(DF, "sma", {"period": 10})
    assert np.allclose(got.dropna(), DF["Close"].rolling(10).mean().dropna())

def test_rsi_bounds():
    r = compute_indicator(DF, "rsi", {"period": 14}).dropna()
    assert r.between(0, 100).all()

@pytest.mark.parametrize("name", sorted(CATALOG))
def test_indicator_is_causal(name):
    """Value at bar T computed on a truncated history equals the value computed on the full history."""
    spec = CATALOG[name]; params = dict(spec["params"])
    bench = BENCH if spec.get("needs_benchmark") else None
    full = pd.Series(np.asarray(compute_indicator(DF, name, params, bench), dtype=float), index=DF.index)
    cut = 400
    part = pd.Series(np.asarray(compute_indicator(DF.iloc[:cut], name, params, bench.iloc[:cut] if bench is not None else None), dtype=float), index=DF.index[:cut])
    a, b = full.iloc[:cut].to_numpy(), part.to_numpy()
    ok = np.isnan(a) & np.isnan(b) | np.isclose(a, b, rtol=1e-9, atol=1e-9, equal_nan=False)
    assert ok.all(), f"{name} changed when future bars were removed"
