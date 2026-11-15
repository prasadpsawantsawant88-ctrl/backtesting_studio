import numpy as np
import pandas as pd
import pytest

from backend.candlestick_patterns import PATTERNS
from backend.indicators import CATALOG, compute_indicator

FILL = [(10, 10.3, 9.8, 10.1)] * 6          # neutral bars so every pattern has history


def frame(rows):
    rows = FILL + rows
    idx = pd.bdate_range("2021-01-01", periods=len(rows))
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx).assign(Volume=1000.0)


def hit(rows, name, **params):
    df = frame(rows)
    s = compute_indicator(df, f"cdl_{name}", {**CATALOG[f"cdl_{name}"]["params"], "trend_bars": 0, **params})
    return bool(s.iloc[-1] == 1) and not bool((s.iloc[len(FILL):-1] == 1).any())      # fires on the LAST bar only


CASES = {
    "bullish_engulfing": [(10, 10.2, 9.0, 9.2), (9.0, 10.5, 8.9, 10.4)],
    "bearish_engulfing": [(9.2, 10.1, 9.1, 10.0), (10.2, 10.3, 8.9, 9.0)],
    "hammer": [(10, 10.05, 9.0, 10.02)],
    "shooting_star": [(10, 11.0, 9.98, 10.02)],
    "doji": [(10, 10.5, 9.5, 10.02)],
    "bullish_marubozu": [(10, 11.0, 10.0, 11.0)],
    "morning_star": [(10, 10.1, 8.9, 9.0), (8.6, 8.8, 8.5, 8.65), (8.8, 10.0, 8.75, 9.9)],
    "three_white_soldiers": [(10, 10.55, 9.98, 10.5), (10.3, 11.05, 10.28, 11.0), (10.8, 11.55, 10.78, 11.5)],
    "bullish_abandoned_baby": [(10, 10.05, 9.0, 9.1), (8.5, 8.6, 8.4, 8.5), (8.9, 9.8, 8.85, 9.7)],
    "rising_three_methods": [(10, 11.05, 9.98, 11.0), (10.7, 10.9, 10.4, 10.6), (10.7, 10.9, 10.4, 10.6), (10.7, 10.9, 10.4, 10.6), (10.7, 11.5, 10.65, 11.4)],
    "inside_bar": [(10, 11, 9, 10.5), (10.2, 10.8, 9.5, 10.4)],
}


@pytest.mark.parametrize("name", CASES)
def test_pattern_fires_on_a_textbook_example(name):
    assert hit(CASES[name], name)


def test_pattern_does_not_fire_on_ordinary_bars():
    for name in ("bullish_engulfing", "hammer", "morning_star", "three_white_soldiers"):
        assert not hit(FILL[:1] * 3, name)


def test_percent_threshold_changes_the_answer():
    rows = [(10, 10.5, 9.5, 10.2)]                    # body is 20% of the range: a doji only if the threshold is loosened
    assert not hit(rows, "doji", doji_pct=5.0)
    assert hit(rows, "doji", doji_pct=25.0)


def test_trend_context_filter():
    down = [(12 - 0.5 * i, 12.1 - 0.5 * i, 11.4 - 0.5 * i, 11.6 - 0.5 * i) for i in range(6)]
    hammer = [(8.6, 8.65, 7.6, 8.62)]
    df = pd.DataFrame(down + hammer, columns=["Open", "High", "Low", "Close"], index=pd.bdate_range("2021-01-01", periods=7)).assign(Volume=1.0)
    base = CATALOG["cdl_hammer"]["params"]
    assert compute_indicator(df, "cdl_hammer", {**base, "trend_bars": 3, "trend_pct": 5.0}).iloc[-1] == 1
    assert compute_indicator(df, "cdl_hammer", {**base, "trend_bars": 3, "trend_pct": 90.0}).iloc[-1] == 0     # needs a 90% prior fall: not met


def test_every_pattern_is_in_the_catalog_with_a_bias():
    for k, (bias, n, desc, params) in PATTERNS.items():
        assert f"cdl_{k}" in CATALOG and bias in ("bullish", "bearish", "neutral") and n >= 1


def test_streak_and_measures():
    df = frame([(10, 11, 9.9, 10.9), (10.9, 12, 10.8, 11.9)])
    assert compute_indicator(df, "bull_candle_streak", {}).iloc[-1] == 2 + 6            # fill bars are up candles too
    assert compute_indicator(df, "candle_close_location_pct", {}).iloc[-1] == pytest.approx((11.9 - 10.8) / (12 - 10.8) * 100)


# ---------- end to end: presets, timeframes ----------
from backend.backtest_service import execute_backtest
from backend.strategy_presets import build_preset


def run_preset(tmp_path, preset, timeframe="1d", start="2019-01-01", end="2022-12-31", params=None):
    s = build_preset(preset, params or {}, {})
    s.update({"instrument": "TESTCO.NS", "timeframe": timeframe})
    req = {"strategy": s, "data": {"provider": "synthetic_demo", "start": start, "end": end, "adjusted": True}, "evaluation": {"mode": "single"}}
    return execute_backtest(req, "t", tmp_path)["runs"][0]


@pytest.mark.parametrize("preset", ["candle_reversal", "candle_engulfing_ls", "candle_strong_bar"])
def test_candlestick_presets_run_and_explain_every_trade(tmp_path, preset):
    run = run_preset(tmp_path, preset, params={"trend_bars": 0} if preset != "candle_strong_bar" else {"min_body_pct": 1.0})
    assert run["trades"], "expected trades on 4 years of synthetic data"
    for t in run["trades"]:
        why = run["explain"][str(t["TradeNo"])]["entry"]["summary"]
        assert "pattern" in why or "candle" in why or "close" in why
    # the pattern markers are offered to the chart
    assert any(o.get("marker") for o in run["overlays"])


@pytest.mark.parametrize("tf,start,end", [("1h", "2022-03-01", "2022-04-15"), ("15m", "2022-03-01", "2022-03-20"), ("1wk", "2012-01-01", "2022-12-31"), ("1mo", "2005-01-01", "2022-12-31")])
def test_other_bar_sizes_run(tmp_path, tf, start, end):
    run = run_preset(tmp_path, "candle_strong_bar", tf, start, end, {"min_body_pct": 0.3 if tf in ("1h", "15m") else 2.0})
    assert run["bars"] > 20
    if tf in ("1h", "15m"):
        assert any("NOT closed automatically" in n for n in run["notes"])
        assert run["risk"]["return_period"] == "day"
    if tf == "1wk":
        assert run["risk"]["return_period"] == "week"


def test_yahoo_intraday_limit_is_explained():
    from backend.data_provider import DataError, _yfinance
    with pytest.raises(DataError, match="only provides 5m bars"):
        _yfinance("TCS.NS", "2015-01-01", "2015-02-01", "5m", True)


def test_zero_trend_filter_is_accepted_by_validation():
    from backend.strategy_schema import validate_strategy
    s = build_preset("candle_reversal", {"trend_bars": 0, "trend_pct": 0}, {})
    s["instrument"] = "X"
    assert validate_strategy(s)["valid"]
