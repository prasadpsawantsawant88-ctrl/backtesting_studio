"""Regression tests for the December 2026 audit: stale caches, split-distorted positions, missed entries, journal returns."""
from datetime import datetime

import re
import pandas as pd
import pytest

from backend import database, data_provider, monitor_service
from backend.monitor_engine import evaluate_monitor
from backend.strategy_schema import validate_strategy


def test_cache_is_refetched_once_a_new_session_has_closed():
    meta = {"retrieved_at": "2026-12-22T11:00:00+00:00"}                  # Tue 16:30 IST
    current = lambda now, end=None: data_provider.cache_is_current(meta, "TCS.NS", end, "1d", now)
    assert current(datetime(2026, 12, 23, 10, 0))                          # Wed morning: nothing new is final
    assert not current(datetime(2026, 12, 23, 17, 0))                      # Wed evening: today's bar is missing
    assert current(datetime(2026, 12, 30, 17, 0), end="2026-12-01")        # a finished historical range never changes
    meta = {"retrieved_at": "2026-12-22T06:00:00+00:00"}                  # 11:30 IST, bar still forming
    assert not data_provider.cache_is_current(meta, "TCS.NS", None, "1d", datetime(2026, 12, 22, 17, 0))


def _strategy(entry=1, exit=-1, **risk):
    rule = lambda v: {"conditions": [{"left": {"ind": "close"}, "operator": "eq", "right": {"value": v}}]}
    v = validate_strategy({"name": "t", "instrument": "TCS.NS", "entry_rules": rule(entry), "exit_rules": rule(exit), "risk": risk})
    assert v["valid"], v["errors"]
    return v["strategy"]


def _history(closes, start="2026-12-14"):
    idx = pd.bdate_range(start, periods=len(closes))
    return pd.DataFrame({"Open": closes, "High": closes, "Low": closes, "Close": closes, "Volume": 1000.0}, index=idx)


NOW = datetime(2026, 12, 18, 17, 0)      # Friday evening


def test_split_after_entry_is_not_reported_as_a_stop_loss():
    cfg = {"strategy": _strategy(stop_loss_pct=5), "instrument": "TCS.NS", "kind": "position", "entry_date": "2026-12-14",
           "entry_price": 200, "first_entry_price": 200, "quantity": 10}
    ev = evaluate_monitor(cfg, _history([100, 101, 100, 102, 101]), now=NOW)      # history restated after a 2:1 split
    assert ev["signal"] == "DATA_UNAVAILABLE" and "split" in ev["reasons"][0]


def test_missed_entry_that_already_exited_says_so():
    cfg = {"strategy": _strategy(entry=101, exit=103), "instrument": "TCS.NS", "kind": "watch", "since": "2026-12-14"}
    ev = evaluate_monitor(cfg, _history([100, 101, 102, 103, 102]), now=NOW)      # entry Tuesday, exit Thursday
    assert ev["signal"] == "WAIT"
    assert ev["missed"] == [{"bar_time": "2026-12-15", "side": "long", "price": 101.0, "exit_bar_time": "2026-12-17"}]


@pytest.fixture
def position(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(monitor_service, "refresh", lambda *a, **k: None)
    database.init_db()
    m = monitor_service.create({"source": {"type": "strategy", "strategy": _strategy()}, "instrument": "TCS.NS", "kind": "position",
                                "entry_date": "2026-01-05", "entry_price": 100, "quantity": 100, "entry_costs": 0})
    return m["id"]


def test_journal_return_uses_the_cost_of_the_shares_sold(position):
    # buy 100@100, sell 90@110, buy 90@200, sell all 100@200.  Cost sold = 9000 + 10*100 + 90*200 = 28000; proceeds 29900
    monitor_service.close(position, {"exit_date": "2026-02-02", "exit_price": 110, "quantity": 90})
    monitor_service.add_transaction(position, {"kind": "add", "date": "2026-03-02", "price": 200, "quantity": 90})
    done = monitor_service.close(position, {"exit_date": "2026-04-01", "exit_price": 200})
    closed = done["closed"]
    # average cost after re-buy = (10*100 + 90*200)/100 = 190
    assert closed["realized_pnl"] == pytest.approx(90 * 10 + 100 * 10)
    assert closed["realized_return_pct"] == pytest.approx(round(1900 / 28000 * 100, 2))


def test_backdated_sale_cannot_sell_shares_bought_later(position):
    monitor_service.add_transaction(position, {"kind": "add", "date": "2026-03-02", "price": 120, "quantity": 50})
    with pytest.raises(ValueError, match="more than was held"):
        monitor_service.close(position, {"exit_date": "2026-02-02", "exit_price": 130, "quantity": 120})


def test_native_chart_works_without_the_internet(tmp_path):
    from backend.backtest_service import execute_backtest
    from backend.strategy_presets import build_preset
    strat = build_preset("sma_crossover", overrides={"instrument": "DEMO"})
    req = {"strategy": strat, "data": {"provider": "synthetic_demo", "symbol": "DEMO", "start": "2020-01-01", "end": "2023-01-01"}}
    run = execute_backtest(req, "offline", tmp_path)["runs"][0]
    html = open(run["native_html_path"], encoding="utf-8").read()
    assert not re.search(r'<(script|link)[^>]+(src|href)="https?://', html) and 'Bokeh' in html

    skipped = execute_backtest({**req, "native_chart": False}, "nochart", tmp_path / "n")["runs"][0]
    assert skipped["native_html_path"] is None


def test_closed_position_keeps_the_average_cost_of_shares_sold(monkeypatch):
    txs = [{"kind": k, "quantity": q, "price": p, "costs": c} for k, q, p, c in
           [("entry", 10, 960, 10), ("add", 5, 1000, 5), ("exit", 6, 1040, 6), ("exit", 9, 940, 4)]]
    pos = monitor_service.position_state({"id": "x", "direction": "long", "entry_price": 960}, txs)
    assert pos["open_quantity"] == 0
    assert pos["avg_entry_price"] == pytest.approx(14600 / 15, abs=1e-4)
    assert pos["realized_pnl"] == 75.0          # (400 - 6 - 6) + (-300 - 9 - 4)


def test_a_missed_exit_is_recorded_at_its_own_price(monkeypatch):
    seen = {}
    monkeypatch.setattr(database, "monitor_update", lambda *a, **k: None)
    monkeypatch.setattr(database, "monitor_signal_add", lambda mid, bar, sig, conf, price, head, detail: seen.update(bar=bar, price=price))
    monkeypatch.setattr(monitor_service, "_alert", lambda m, ev, bar: seen.update(alert=ev["price"]))
    ev = {"signal": "EXIT", "confirmed": True, "as_of": "2026-12-24", "price": 1200.0, "headline": "x",
          "exit_event": {"date": "2026-12-17", "price": 1096.69, "reason": "exit_rule"}}
    monitor_service._save_eval({"id": "m", "kind": "position", "name": "n", "instrument": "i"}, ev)
    assert seen == {"bar": "2026-12-17", "price": 1096.69, "alert": 1096.69}
