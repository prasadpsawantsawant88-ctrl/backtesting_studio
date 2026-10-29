import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.backtest_engine import run_window
from backend.backtest_service import execute_backtest, preview_backtest
from backend.indicators import CATALOG, compute_indicator
from backend.strategy_presets import build_preset
from backend.strategy_schema import validate_strategy
from tests.conftest import make_ohlc, make_strategy


def test_daily_vwap_is_rolling_volume_weighted_typical_price():
    df = make_ohlc(np.linspace(100, 130, 40))
    df["Volume"] = np.arange(1, 41) * 100.0
    got = compute_indicator(df, "vwap", {"period": 5})
    tp = (df.High + df.Low + df.Close) / 3
    want = (tp * df.Volume).rolling(5).sum() / df.Volume.rolling(5).sum()
    assert np.allclose(got.dropna(), want.dropna())


def test_intraday_vwap_restarts_each_session():
    idx = pd.DatetimeIndex([f"2024-01-0{d} {h}:00" for d in (2, 3) for h in (9, 10, 11)])
    df = pd.DataFrame({"Open": 100.0, "High": [101, 102, 103, 201, 202, 203], "Low": [99, 98, 97, 199, 198, 197], "Close": [100, 100, 100, 200, 200, 200], "Volume": 1000.0}, index=idx)
    v = compute_indicator(df, "vwap", {"period": 20})
    assert v.iloc[0] == pytest.approx(100.0) and v.iloc[3] == pytest.approx(200.0)    # day two does not remember day one


def test_new_indicator_values_are_in_range():
    from backend.data_provider import _synthetic
    from backend.backtest_engine import clean_bt_ohlc
    df = clean_bt_ohlc(_synthetic("RNG", "2019-01-01", "2021-12-31", "1d"))
    for name, lo, hi in [("adx", 0, 100), ("plus_di", 0, 100), ("mfi", 0, 100), ("aroon_up", 0, 100), ("williams_r", -100, 0), ("stoch_rsi", 0, 100), ("cmf", -1, 1)]:
        s = compute_indicator(df, name, dict(CATALOG[name]["params"])).dropna()
        assert len(s) > 100 and s.between(lo - 1e-9, hi + 1e-9).all(), name
    st = compute_indicator(df, "supertrend", {"period": 10, "mult": 3.0}).dropna()
    assert len(st) > 100


def test_rising_for_and_validation():
    e = {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "rising_for", "right": {"value": 3}}]}
    r = run_window(make_strategy(entry=e), make_ohlc(np.r_[np.full(5, 90.0), 90, 91, 92, 93, 94, 80, 79]), None, 0, 12, "t")
    assert r["trades"].iloc[0].EntryBar == 9
    s = build_preset("sma_crossover", {}, {}); s["instrument"] = "X"
    s["entry_rules"]["conditions"] = [{"left": {"ind": "close"}, "operator": "rising_for", "right": {"value": 0}}]
    assert any("whole number of bars" in x for x in validate_strategy(s)["errors"])
    s["entry_rules"]["conditions"] = [{"left": {"ind": "close"}, "operator": "rising_for", "right": {"value": 3}}]
    assert validate_strategy(s)["valid"] and "3 bars in a row" in validate_strategy(s)["description"]


def test_trailing_stop_follows_the_peak_and_never_loosens():
    close = np.r_[np.full(10, 90.0), np.linspace(101, 140, 30), np.linspace(140, 110, 30)]
    s = make_strategy(risk={"stop_loss_pct": None, "take_profit_pct": None, "max_holding_bars": None, "trailing_stop_pct": 5.0, "cooldown_bars": None})
    t = run_window(s, make_ohlc(close), None, 0, len(close), "t")["trades"].iloc[0]
    assert t.ExitSignal == "trailing_stop" and t.ExitPrice == pytest.approx(140 * 0.95, rel=1e-6)


def test_cooldown_delays_reentry():
    close = np.tile(np.r_[np.full(5, 90.0), np.full(5, 110.0)], 8)
    exit_ = {"logic": "OR", "conditions": [{"left": {"ind": "close"}, "operator": "lt", "right": {"value": 100}}]}
    base = {"stop_loss_pct": None, "take_profit_pct": None, "max_holding_bars": None, "trailing_stop_pct": None}
    free = run_window(make_strategy(exit_=exit_, risk={**base, "cooldown_bars": None}), make_ohlc(close), None, 0, len(close), "t")["trades"]
    cool = run_window(make_strategy(exit_=exit_, risk={**base, "cooldown_bars": 6}), make_ohlc(close), None, 0, len(close), "t")["trades"]
    free_gaps = free["EntryBar"].iloc[1:].to_numpy() - free["ExitBar"].iloc[:-1].to_numpy()
    assert (free_gaps < 6).any()                       # without a cooldown the strategy re-enters quickly
    gaps = (cool["EntryBar"].iloc[1:].to_numpy() - cool["ExitBar"].iloc[:-1].to_numpy())
    assert (gaps >= 6).all()


def request():
    s = build_preset("sma_crossover", {}, {}); s["instrument"] = "VW.NS"
    s["entry_rules"] = {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "crosses_above", "right": {"ind": "vwap", "params": {"period": 20}}}, {"left": {"ind": "rsi"}, "operator": "lt", "right": {"value": 70}}]}
    s["exit_rules"] = {"logic": "OR", "conditions": [{"left": {"ind": "close"}, "operator": "crosses_below", "right": {"ind": "vwap", "params": {"period": 20}}}]}
    return {"strategy": s, "data": {"provider": "synthetic_demo", "start": "2021-01-01", "end": "2022-12-31"}, "evaluation": {"mode": "single"}}


def test_results_carry_overlays_panels_and_exact_markers(tmp_path):
    run = execute_backtest(request(), "o", tmp_path)["runs"][0]
    assert [o["label"] for o in run["overlays"]] == ["VWAP(20)"] and run["panels"][0]["title"] == "RSI"
    assert len(run["overlays"][0]["y"]) == len(run["price"])
    # every marker coordinate is a real bar, and the entry price is that bar's open (plus slippage), not its close
    by_date = {p["date"]: p for p in run["price"]}
    for t in run["trades"]:
        bar = by_date[t["EntryTime"][:10] + " 00:00:00"]
        assert t["EntryPrice"] == pytest.approx(bar["open"] * (1 + 0.0005), rel=1e-6) and t["EntryPrice"] != pytest.approx(bar["close"])


def test_preview_returns_trades_without_saving():
    out = preview_backtest(request())
    assert out["trades"] and out["overlays"] and out["price"] and out["synthetic"] is True
    assert "native_stats" not in out and "cost_sensitivity" not in out


def test_preview_endpoint_rejects_bad_strategy(tmp_path, monkeypatch):
    from backend import database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "t.db"); database.init_db()
    from backend.main import app
    c = TestClient(app)
    ok = c.post("/api/strategies/preview", json=request())
    assert ok.status_code == 200 and ok.json()["trades"]
    bad = request(); bad["strategy"]["entry_rules"]["conditions"] = []
    assert c.post("/api/strategies/preview", json=bad).status_code == 422


def test_indicator_series_endpoint_matches_direct_calculation(tmp_path, monkeypatch):
    from backend import database
    from backend.backtest_engine import clean_bt_ohlc
    from backend.data_provider import load_history
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "t.db"); database.init_db()
    from backend.main import app
    c = TestClient(app)
    body = {"instrument": "ZZ.NS", "timeframe": "1d", "data": {"provider": "synthetic_demo", "start": "2022-01-03", "end": "2022-12-30"}, "start": "2022-01-03", "end": "2022-12-30", "indicator": {"name": "wma", "params": {"period": 10}}}
    r = c.post("/api/indicators/series", json=body).json()
    raw, _ = load_history("ZZ.NS", "2020-01-04", "2022-12-31", "1d", "synthetic_demo", True, False)
    want = compute_indicator(clean_bt_ohlc(raw), "wma", {"period": 10})
    first = pd.Timestamp(r["x"][0]); assert r["overlay"] is True and r["label"] == "wma(10)"
    assert r["y"][0] == pytest.approx(want.loc[first], rel=1e-9)      # warm-up history is used, so the first bar already has a value
    assert c.post("/api/indicators/series", json={**body, "indicator": {"name": "nope"}}).status_code == 422
    assert c.post("/api/indicators/series", json={**body, "indicator": {"name": "sma", "params": {"period": -3}}}).status_code == 422
    assert c.post("/api/indicators/series", json={**body, "indicator": {"name": "beta", "params": {}}}).status_code == 422   # needs a benchmark


def test_every_trade_gets_a_reason_with_real_numbers(tmp_path):
    run = execute_backtest(request_sma(), "e", tmp_path)["runs"][0]
    assert run["trades"] and set(run["explain"]) == {str(t["TradeNo"]) for t in run["trades"]}
    df = pd.DataFrame(run["price"]).assign(date=lambda d: d.date.str[:10]).set_index("date")
    for t in run["trades"]:
        e = run["explain"][str(t["TradeNo"])]["entry"]
        assert t["EntryWhy"] == e["summary"] and "crosses above" in e["summary"]
        assert e["signal_date"] < e["fill_date"]                              # decided on one close, filled at a later open
        assert e["fill_price"] == pytest.approx(t["EntryPrice"])
        assert all(i["met"] for i in e["items"]) and e["items"][0]["values"]
        assert df.loc[e["fill_date"][:10], "open"] * 1.0005 == pytest.approx(t["EntryPrice"], rel=1e-6)


def test_cross_reason_numbers_really_cross(tmp_path):
    """The previous-bar and current-bar values quoted in the reason must straddle each other."""
    import re
    run = execute_backtest(request_sma(), "c", tmp_path)["runs"][0]
    for ex in run["explain"].values():
        v = ex["entry"]["items"][0]["values"].replace(",", "")
        a, b, pa, pb = map(float, re.findall(r"-?\d+\.\d+", v))
        assert a > b and pa <= pb


def test_stop_and_trailing_reasons_name_the_level(tmp_path):
    r = request_sma()
    r["strategy"]["risk"] = {"stop_loss_pct": 4.0, "take_profit_pct": None, "max_holding_bars": None, "trailing_stop_pct": None, "cooldown_bars": None}
    run = execute_backtest(r, "s", tmp_path)["runs"][0]
    stops = [t for t in run["trades"] if t["ExitSignal"] == "stop_loss"]
    assert stops and all("Stop-loss hit" in run["explain"][str(t["TradeNo"])]["exit"]["summary"] for t in stops)
    assert all(t["ExitWhy"] for t in run["trades"])


def request_sma():
    s = build_preset("sma_crossover", {}, {}); s["instrument"] = "EXP.NS"
    return {"strategy": s, "data": {"provider": "synthetic_demo", "start": "2020-01-01", "end": "2023-12-31"}, "evaluation": {"mode": "single"}}
