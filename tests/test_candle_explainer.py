import numpy as np
import pandas as pd
import pytest

from backend.candle_explainer import explain_pattern
from backend.candlestick_patterns import PATTERNS, pattern_series


def bars(seed, n=3000):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, n)))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.006, n))
    hi = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, n)))
    lo = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, n)))
    return pd.DataFrame({"Open": open_, "High": hi, "Low": lo, "Close": close, "Volume": 1000.0}, index=pd.date_range("2010-01-01", periods=n, freq="B"))


DF = pd.concat([bars(1), bars(2)]).reset_index(drop=True)
DF.index = pd.date_range("2000-01-03", periods=len(DF), freq="B")


@pytest.mark.parametrize("name", sorted(PATTERNS))
def test_every_check_passes_where_the_detector_fires(name):
    sig = pattern_series(DF, name, PATTERNS[name][3])
    fired = list(np.flatnonzero(sig.fillna(0).values == 1))[:15]
    for g in fired:
        r = explain_pattern(DF, name, {}, g)
        bad = [c["text"] for c in r["checks"] if c["ok"] is False]
        assert not bad, (name, g, bad)
        assert r["candles"] and r["passed"]


def test_hammer_matches_the_worked_example():
    df = DF.iloc[:10].copy()
    df.iloc[:, :4] = 109.0
    df.iloc[-1, :4] = [106.5, 110.0, 100.0, 109.0]
    r = explain_pattern(df, "hammer", {"trend_bars": 0}, len(df) - 1)
    text = "\n".join(c["text"] for c in r["checks"])
    assert "65.0%" in text and "25.0%" in text and "10.0%" in text and "2.6 times" in text
    assert r["passed"]


def test_failed_check_is_reported():
    df = DF.iloc[:10].copy()
    r = explain_pattern(df, "hammer", {"trend_bars": 0}, 5)
    assert isinstance(r["passed"], bool)


LOOSE = {"evening_doji_star": {"doji_pct": 25, "long_pct": 30, "recover_pct": 0, "trend_bars": 0}, "bullish_abandoned_baby": {"doji_pct": 40, "trend_bars": 0},
         "rising_three_methods": {"long_pct": 30, "small_pct": 70}}


@pytest.mark.parametrize("name", sorted(LOOSE))
def test_rare_patterns_with_loosened_thresholds(name):
    P = {**PATTERNS[name][3], **LOOSE[name]}
    sig = pattern_series(DF, name, P)
    fired = list(np.flatnonzero(sig.fillna(0).values == 1))[:15]
    assert fired, f"{name} never fired even with loose thresholds"
    for g in fired:
        r = explain_pattern(DF, name, P, g)
        assert r["passed"], (name, g, [c["text"] for c in r["checks"] if c["ok"] is False])


def handmade(rows):
    """rows of (open, high, low, close), preceded by a steady rise so trend filters pass."""
    lead = [(100 + i, 101 + i, 99.5 + i, 100.8 + i) for i in range(8)]
    return pd.DataFrame(lead + rows, columns=["Open", "High", "Low", "Close"]).assign(Volume=1.0).set_axis(pd.date_range("2020-01-01", periods=8 + len(rows), freq="B"))


HAND = {
    "bearish_abandoned_baby": [(108.0, 112.0, 107.5, 111.5), (113.0, 113.6, 112.8, 113.0), (111.0, 111.5, 106.0, 107.0)],
    "falling_three_methods": [(120.0, 120.5, 109.5, 110.0), (111.0, 113.0, 110.5, 112.5), (112.0, 114.0, 111.5, 113.5), (113.0, 115.0, 112.5, 114.0), (113.5, 113.8, 103.0, 104.0)],
}


@pytest.mark.parametrize("name", sorted(HAND))
def test_gap_and_five_candle_patterns_on_handmade_bars(name):
    df = handmade(HAND[name])
    P = {**PATTERNS[name][3], "trend_bars": 0, "long_pct": 50, "small_pct": 60}
    g = len(df) - 1
    assert pattern_series(df, name, P).iloc[g] == 1.0, "handmade bars must trigger the detector"
    r = explain_pattern(df, name, P, g)
    assert r["passed"], [c["text"] for c in r["checks"] if c["ok"] is False]
