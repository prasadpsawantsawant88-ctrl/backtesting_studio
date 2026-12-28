"""Currently Using Strategies: market calendar, the signal engine on hand-made prices, agreement with the backtest
engine, and the monitoring API (start, refresh, edit, partial and full exit, archive, alerts, preferences)."""
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from tests.test_service_api import client  # noqa: F401  (fixture: temporary database and output folder)
from backend import data_provider, database, market_calendar as mc, monitor_service
from backend.backtest_engine import run_window
from backend.monitor_engine import evaluate_monitor, walk_position
from backend.strategy_presets import build_preset
from backend.strategy_schema import validate_strategy

NEVER = {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "gt", "right": {"value": 1e9}}]}
EMPTY = {"logic": "OR", "conditions": []}


def C(left, op, right):
    return {"left": left if isinstance(left, dict) else {"ind": left}, "operator": op, "right": right if isinstance(right, dict) else {"value": right}}


def G(logic, *conds):
    return {"logic": logic, "conditions": list(conds)}


def S(entry=None, exit_=None, mode="long_only", short_entry=None, short_exit=None, **risk):
    s = build_preset("sma_crossover", {}, {})
    s.update(instrument="TEST.NS", costs={"commission_rate": 0.0, "slippage_rate": 0.0}, mode=mode, preset=None, risk={k: v for k, v in risk.items()})
    s["entry_rules"], s["exit_rules"] = entry or NEVER, exit_ or EMPTY
    if mode == "long_short":
        s["short_entry_rules"], s["short_exit_rules"] = short_entry or NEVER, short_exit or EMPTY
    v = validate_strategy(s)
    assert v["valid"], v["errors"]
    return v["strategy"]


def frame(closes, start="2024-01-01", opens=None, highs=None, lows=None):
    c = np.asarray(closes, float)
    o = np.r_[c[0], c[:-1]] if opens is None else np.asarray(opens, float)
    h = np.maximum(o, c) if highs is None else np.asarray(highs, float)
    lo = np.minimum(o, c) if lows is None else np.asarray(lows, float)
    return pd.DataFrame({"Open": o, "High": h, "Low": lo, "Close": c, "Volume": 1000.0}, index=pd.bdate_range(start, periods=len(c)))


def after(df, hours=17):
    return (df.index[-1] + pd.Timedelta(hours=hours)).to_pydatetime()


def cfg(strat, entry_i, df, price=None, kind="position", direction="long", **extra):
    return {"strategy": strat, "instrument": "TEST.NS", "kind": kind, "direction": direction, "entry_date": str(df.index[entry_i].date()) if entry_i is not None else None,
            "entry_price": price if price is not None else float(df["Close"].iloc[entry_i]) if entry_i is not None else None, "quantity": 10, "caution_pct": 0, **extra}


# ------------------------------------------------------------------ market calendar
def test_nse_hours_holidays_and_weekends():
    assert mc.market_for("RELIANCE.NS") == "IN" and mc.market_for("^NSEI") == "IN" and mc.market_for("AAPL") is None
    assert not mc.is_trading_day("IN", datetime(2026, 11, 24).date())           # Guru Nanak Jayanti
    assert not mc.is_trading_day("IN", datetime(2026, 11, 28).date())           # Saturday
    assert mc.is_trading_day("IN", datetime(2026, 11, 25).date())
    assert mc.session_state("TCS.NS", datetime(2026, 11, 25, 11, 0))["state"] == "open"
    assert mc.session_state("TCS.NS", datetime(2026, 11, 25, 9, 0))["state"] == "pre_open"
    assert mc.session_state("TCS.NS", datetime(2026, 11, 24, 11, 0))["state"] == "closed"
    assert "live" not in mc.session_state("TCS.NS", datetime(2026, 11, 25, 11, 0))["label"].replace("not live", "")
    assert mc.session_state("AAPL", datetime(2026, 11, 25, 11, 0))["state"] == "unknown"


def test_bar_completion_and_freshness():
    wed = pd.Timestamp("2026-11-25")
    assert not mc.bar_is_complete("TCS.NS", "1d", wed, datetime(2026, 11, 25, 15, 0))      # session still running
    assert mc.bar_is_complete("TCS.NS", "1d", wed, datetime(2026, 11, 25, 16, 30))
    assert mc.bar_is_complete("TCS.NS", "1d", pd.Timestamp("2026-11-23"), datetime(2026, 11, 25, 10, 0))
    # Monday 23 Nov bar seen on Wednesday morning: the 24th was a holiday, so it is up to date
    assert mc.freshness("TCS.NS", "1d", pd.Timestamp("2026-11-23"), datetime(2026, 11, 25, 10, 0))["state"] == "fresh"
    assert mc.freshness("TCS.NS", "1d", pd.Timestamp("2026-11-23"), datetime(2026, 11, 26, 10, 0))["state"] == "delayed"
    assert mc.freshness("TCS.NS", "1d", pd.Timestamp("2026-11-18"), datetime(2026, 11, 26, 10, 0))["state"] == "stale"


# ------------------------------------------------------------------ the signal engine on hand-made prices
def test_stop_loss_hit_and_gap_through_the_stop():
    closes = [100.0] * 20 + [99, 98, 97, 96, 94]
    df = frame(closes)
    s = S(stop_loss_pct=5)
    ev = evaluate_monitor(cfg(s, 10, df), df, now=after(df))
    assert ev["signal"] == "EXIT" and ev["confirmed"] and ev["exit_event"]["reason"] == "stop_loss"
    assert ev["exit_event"]["date"] == str(df.index[24].date()) and ev["exit_event"]["price"] == 95.0
    gap = frame(closes[:-1] + [90], opens=None)
    gap.iloc[-1, gap.columns.get_loc("Open")] = 91.0
    ev = evaluate_monitor(cfg(s, 10, gap), gap, now=after(gap))
    assert ev["exit_event"]["price"] == 91.0                       # opened through the stop: filled at the open


def test_target_and_stop_in_the_same_bar_assumes_the_stop_first():
    df = frame([100.0] * 15)
    df.iloc[-1, df.columns.get_loc("High")] = 111.0
    df.iloc[-1, df.columns.get_loc("Low")] = 94.0
    s = S(stop_loss_pct=5, take_profit_pct=10)
    ev = evaluate_monitor(cfg(s, 5, df), df, now=after(df))
    assert ev["exit_event"]["reason"] == "stop_loss"
    df.iloc[-1, df.columns.get_loc("Low")] = 99.0
    assert evaluate_monitor(cfg(s, 5, df), df, now=after(df))["exit_event"]["reason"] == "take_profit"


def test_trailing_stop_ratchets_up_and_exits():
    closes = list(np.linspace(100, 120, 21)) + [119, 118, 117, 113]
    df = frame(closes)
    s = S(trailing_stop_pct=5)
    ev = evaluate_monitor(cfg(s, 0, df), df, now=after(df))
    assert ev["exit_event"]["reason"] == "trailing_stop"
    assert ev["exit_event"]["price"] == pytest.approx(max(df["High"].iloc[:-1]) * 0.95, abs=0.01)
    hold = frame(closes[:-1])
    ev = evaluate_monitor(cfg(s, 0, hold), hold, now=after(hold))
    assert ev["signal"] == "HOLD" and ev["position"]["stop"] == pytest.approx(120 * 0.95, abs=0.01)


def test_and_or_logic_of_exit_rules_is_respected():
    closes = [100.0] * 30 + [104, 106, 108]
    df = frame(closes)
    both = G("AND", C("close", "gt", 105), C("close", "lt", 107))         # needs both: only 106 qualifies
    one = G("OR", C("close", "gt", 107), C("close", "lt", 90))
    ev = evaluate_monitor(cfg(S(exit_=both), 20, df.iloc[:31]), df.iloc[:31], now=after(df.iloc[:31]))
    assert ev["signal"] == "HOLD"
    assert [r["met"] for r in ev["rules"]["exit"]] == [False, True]          # one condition true is not enough under AND
    ev = evaluate_monitor(cfg(S(exit_=both), 20, df.iloc[:32]), df.iloc[:32], now=after(df.iloc[:32]))
    assert ev["signal"] == "EXIT" and ev["exit_event"]["reason"] == "exit_rule" and ev["exit_event"]["fill"] == "next_open"
    ev = evaluate_monitor(cfg(S(exit_=one), 20, df), df, now=after(df))
    assert ev["signal"] == "EXIT" and ev["exit_event"]["date"] == str(df.index[32].date())


def test_crossover_needs_a_new_cross_after_entry():
    closes = list(np.linspace(100, 120, 20)) + [110, 109, 108, 108, 107]          # crossed below SMA(5) before entry, stays below
    df = frame(closes)
    exit_ = G("OR", C("close", "crosses_below", {"ind": "sma", "params": {"period": 5}}))
    ev = evaluate_monitor(cfg(S(exit_=exit_), 22, df), df, now=after(df))
    assert ev["signal"] == "HOLD"
    tracker = ev["rules"]["exit"][0]["tracker"]
    assert tracker["kind"] == "cross" and tracker["previous_gap"] is not None
    up_down = frame(closes + [115, 120, 105])                                        # crosses back above, then below again
    ev = evaluate_monitor(cfg(S(exit_=exit_), 22, up_down), up_down, now=after(up_down))
    assert ev["signal"] == "EXIT" and ev["exit_event"]["date"] == str(up_down.index[-1].date())


def test_max_holding_period_and_entry_price_rule():
    df = frame([100.0] * 20)
    ev = evaluate_monitor(cfg(S(max_holding_bars=5), 10, df), df, now=after(df))
    assert ev["exit_event"]["reason"] == "max_holding_bars" and ev["exit_event"]["date"] == str(df.index[15].date())
    assert ev["exit_event"]["price"] == 100.0 and ev["exit_event"]["fill_date"] == str(df.index[16].date())
    drop = frame([100.0] * 12 + [99, 98, 96.5])
    rule = G("OR", {"left": {"ind": "close"}, "operator": "pct_change_lte", "right": {"value": -3}, "reference": {"type": "entry_price"}})
    ev = evaluate_monitor(cfg(S(exit_=rule), 10, drop), drop, now=after(drop))
    assert ev["signal"] == "EXIT" and ev["exit_event"]["date"] == str(drop.index[14].date())


def test_short_position_returns_and_stop():
    up = frame([100.0] * 15 + [101, 102, 103])
    s = S(mode="long_short", stop_loss_pct=5)
    ev = evaluate_monitor(cfg(s, 10, up, direction="short"), up, now=after(up))
    assert ev["signal"] == "HOLD" and ev["position"]["return_pct"] == pytest.approx(-3.0) and ev["position"]["stop"] == 105.0
    assert ev["position"]["pnl_gross"] == pytest.approx(-30.0)
    up2 = frame([100.0] * 15 + [101, 103, 106])
    ev = evaluate_monitor(cfg(s, 10, up2, direction="short"), up2, now=after(up2))
    assert ev["exit_event"]["reason"] == "stop_loss" and ev["exit_event"]["price"] == 105.0


def test_entry_dates_never_use_future_bars():
    from backend.strategy_compiler import Node, match_dates
    df = frame([100.] * 22)
    node = Node(np.array([True] * 18 + [False, True, True, False]), None)
    assert match_dates(node, df.index, 18)["limited_history"]
    assert match_dates(node, df.index, 19)["last_met"] == str(df.index[19])[:10]
    assert match_dates(node, df.index, 21)["active_since"] == str(df.index[19])[:10]
    assert match_dates(node, df.index, 21)["last_met"] == str(df.index[20])[:10]


def test_monitor_individual_rule_dates():
    df = frame([100.] * 25 + [110., 115., 104.])
    rules = G("AND", C("close", "gt", 108), C("close", "gt", 200))
    ev = evaluate_monitor(cfg(S(entry=rules), None, df, kind="watch"), df, now=after(df))
    first, second = ev["rules"]["entry"]
    assert first["last_met"] == str(df.index[-2])[:10]
    assert second["last_met"] is None


def test_watch_mode_entry_wait_and_exit_wins_a_tie():
    df = frame(list(np.linspace(100, 110, 30)))
    ev = evaluate_monitor(cfg(S(entry=G("AND", C("close", "gt", 109))), None, df, kind="watch"), df, now=after(df))
    assert ev["signal"] == "ENTRY" and ev["side"] == "long"
    ev = evaluate_monitor(cfg(S(entry=G("AND", C("close", "gt", 200))), None, df, kind="watch"), df, now=after(df))
    assert ev["signal"] == "WAIT"
    tie = S(entry=G("AND", C("close", "gt", 109)), exit_=G("OR", C("close", "gt", 108)))
    assert evaluate_monitor(cfg(tie, None, df, kind="watch"), df, now=after(df))["signal"] == "WAIT"


def test_forming_bar_gives_only_a_provisional_exit():
    df = frame([100.0] * 20 + [99, 94])                        # the last bar (today) is still forming and is below the stop
    now = (df.index[-1] + pd.Timedelta(hours=11)).to_pydatetime()
    ev = evaluate_monitor(cfg(S(stop_loss_pct=5), 10, df), df, now=now)
    assert ev["signal"] == "EXIT" and not ev["confirmed"] and ev["provisional"]["reason"] == "stop_loss"
    assert ev["as_of"] == str(df.index[-2].date()) and not ev["latest_is_complete"]


def test_stale_or_short_history_never_gives_hold_or_exit():
    df = frame([100.0] * 30)
    ev = evaluate_monitor(cfg(S(stop_loss_pct=5), 10, df), df, now=(df.index[-1] + pd.Timedelta(days=9, hours=12)).to_pydatetime())
    assert ev["signal"] == "DATA_UNAVAILABLE" and "stale" in ev["headline"].lower()
    long_sma = G("OR", C("close", "lt", {"ind": "sma", "params": {"period": 200}}))
    ev = evaluate_monitor(cfg(S(exit_=long_sma), 10, df), df, now=after(df))
    assert ev["signal"] == "DATA_UNAVAILABLE" and "warm up" in ev["headline"]


def test_caution_band_near_the_stop():
    df = frame([100.0] * 20 + [96.5])
    ev = evaluate_monitor(cfg(S(stop_loss_pct=5), 10, df, caution_pct=2), df, now=after(df))
    assert ev["signal"] == "CAUTION" and ev["levels"][0]["caution"] and ev["levels"][0]["distance"] == pytest.approx(1.5)
    assert evaluate_monitor(cfg(S(stop_loss_pct=5), 10, df, caution_pct=1), df, now=after(df))["signal"] == "HOLD"


def test_indicators_and_entry_snapshot_are_only_the_strategys_own():
    df = frame(list(np.linspace(100, 130, 60)))
    s = S(entry=G("AND", C({"ind": "rsi", "params": {"period": 14}}, "gt", 50)), exit_=G("OR", C("close", "lt", {"ind": "ema", "params": {"period": 20}})))
    ev = evaluate_monitor(cfg(s, 40, df), df, now=after(df))
    labels = {i["label"] for i in ev["indicators"]}
    assert labels == {"RSI(14)", "EMA(20)"}
    assert all(i["at_entry"] is not None and i["now"] is not None for i in ev["indicators"])


# ------------------------------------------------------------------ the monitor agrees with the backtest engine
@pytest.mark.parametrize("risk", [{"stop_loss_pct": 4}, {"trailing_stop_pct": 6}, {"take_profit_pct": 8, "stop_loss_pct": 5}, {"max_holding_bars": 7}, {}])
def test_monitor_exits_match_the_engine_trade_by_trade(risk):
    raw = data_provider._synthetic("AGREE.NS", "2016-01-01", "2023-12-29", "1d")
    hist = raw[["Open", "High", "Low", "Close", "Volume"]]
    s = build_preset("sma_crossover", {"fast": 10, "slow": 30}, {})
    s.update(instrument="AGREE.NS", costs={"commission_rate": 0.0, "slippage_rate": 0.0}, risk=risk)
    s = validate_strategy(s)["strategy"]
    s_idx = 300
    run = run_window(s, hist, None, s_idx, len(hist))
    trades = run["trades"]
    closed = trades[(trades["Status"] == "Closed") & (trades["ExitBar"] > trades["EntryBar"])]
    assert len(closed) >= 5
    from backend.strategy_compiler import Compiler
    comp = Compiler(hist)
    exit_node = comp.group(s["exit_rules"]) if s["exit_rules"]["conditions"] else None
    checked = 0
    for _, t in closed.iterrows():
        e = s_idx + int(t["EntryBar"])
        ev = walk_position(hist, comp, exit_node, {"entry_price": float(t["EntryPrice"])}, s, 1, e, len(hist) - 1)
        assert ev is not None, t.to_dict()
        assert ev["reason"] == t["ExitSignal"], (ev, t["ExitSignal"])
        expected_bar = s_idx + int(t["ExitBar"]) - (1 if ev["fill"] == "next_open" else 0)
        assert ev["index"] == expected_bar, (ev, t.to_dict())
        assert ev["price"] == pytest.approx(float(t["ExitPrice"]), abs=0.006)        # shown to the paisa
        checked += 1
    assert checked == len(closed)


# ------------------------------------------------------------------ the API
def _start(client, **over):
    today = mc.now_ist().date()
    entry = (pd.Timestamp(today) - pd.offsets.BDay(40)).date().isoformat()
    body = {"source": {"type": "preset", "preset": "sma_crossover"}, "instrument": "DEMO.NS", "provider": "synthetic_demo", "kind": "position", "direction": "long",
            "entry_date": entry, "entry_price": 1000, "quantity": 10, "stop_loss_price": 900, "notes": "test", **over}
    return client.post("/api/monitors", json=body)


def test_start_refresh_edit_partial_exit_close_and_archive(client):
    r = _start(client)
    assert r.status_code == 200, r.text
    m = r.json()
    mid = m["id"]
    assert m["status"] == "active" and m["strategy"]["preset"] == "sma_crossover" and len(m["strategy_hash"]) == 12
    assert m["evaluation"]["signal"] in ("HOLD", "EXIT", "CAUTION") and m["transactions"][0]["kind"] == "entry"
    assert m["source"]["type"] == "preset" and m["entry_snapshot"]["indicators"]
    assert _start(client).status_code == 409                                  # already monitored
    assert _start(client, direction="short").status_code == 422               # long-only strategy
    assert _start(client, stop_loss_price=1100, allow_duplicate=True).status_code == 422     # a long stop above the entry
    rows = client.get("/api/monitors").json()
    assert [x["id"] for x in rows] == [mid] and rows[0]["entry_price"] == 1000
    s = client.get("/api/monitors/summary").json()
    assert s["active"] == 1 and s["open_positions"] == 1 and s["capital_deployed"] == 10000
    d = client.get(f"/api/monitors/{mid}").json()
    assert d["chart"]["price"] and d["chart"]["trades"][0]["EntryPrice"] == 1000 and any("Stop" in lv["label"] for lv in d["chart"]["levels"])
    assert client.patch(f"/api/monitors/{mid}", json={"target_price": 1500, "notes": "updated"}).json()["config"]["target_price"] == 1500
    assert client.patch(f"/api/monitors/{mid}", json={"target_price": 800}).status_code == 422
    today = mc.now_ist().date().isoformat()
    assert client.post(f"/api/monitors/{mid}/transactions", json={"kind": "add", "date": today, "price": 1100, "quantity": 10}).status_code == 200
    ps = client.get(f"/api/monitors/{mid}?chart=false").json()["position_state"]
    assert ps["open_quantity"] == 20 and ps["avg_entry_price"] == pytest.approx(1050)
    part = client.post(f"/api/monitors/{mid}/close", json={"exit_date": today, "exit_price": 1200, "quantity": 5, "reason": "Booked some profit", "costs": 10}).json()
    fee = 1000 * 10 * (0.001 + 0.0005)              # estimated entry cost of the first 10 shares (preset's default rates); the 'add' had none
    assert part["status"] == "active" and part["position_state"]["open_quantity"] == 15
    assert part["position_state"]["realized_pnl"] == pytest.approx(5 * 150 - 10 - fee * 5 / 20)       # entry costs are shared out per exited share
    assert client.post(f"/api/monitors/{mid}/close", json={"exit_date": today, "exit_price": 1200, "quantity": 50}).status_code == 422
    assert client.post(f"/api/monitors/{mid}/archive").status_code == 422               # still open
    done = client.post(f"/api/monitors/{mid}/close", json={"exit_date": today, "exit_price": 1210, "reason": "Exit signal", "followed_signal": True}).json()
    assert done["status"] == "closed" and done["closed"]["quantity"] == 20 and done["closed"]["followed_signal"] is True
    assert done["closed"]["realized_pnl"] == pytest.approx(5 * 150 - 10 + 15 * 160 - fee)
    j = client.get("/api/monitors/journal").json()
    assert j[0]["id"] == mid and j[0]["realized_return_pct"] is not None
    assert client.post(f"/api/monitors/{mid}/archive").json()["status"] == "archived"
    assert client.post(f"/api/monitors/{mid}/restore").json()["status"] == "closed"
    assert client.get("/api/monitors").json() == []
    database.init_db()                                                         # a restart keeps everything
    assert client.get(f"/api/monitors/{mid}?chart=false").json()["status"] == "closed"


def test_watch_mode_signal_history_alerts_and_preferences(client):
    r = _start(client, kind="watch", entry_date=None, entry_price=None, quantity=None, stop_loss_price=None)
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    assert r.json()["evaluation"]["signal"] in ("ENTRY", "WAIT")
    assert client.post("/api/monitors/refresh", json={}).json()["evaluated"] == 1
    hist = client.get("/api/monitors/signals").json()
    assert len(hist) == 1 and hist[0]["monitor_id"] == mid                     # same bar twice: one history row
    database.monitor_signal_add(mid, "2026-01-01", "EXIT", True, 100.0, "x", {})
    from backend import notifications
    assert notifications.notify(mid, "exit", "EXIT", "body", 100.0, "2026-01-01", f"{mid}|exit|2026-01-01") is not None
    assert notifications.notify(mid, "exit", "EXIT", "body", 100.0, "2026-01-01", f"{mid}|exit|2026-01-01") is None   # no duplicate alert
    n = client.get("/api/notifications").json()
    assert any(x["dedupe_key"] == f"{mid}|exit|2026-01-01" for x in n)
    unread = client.get("/api/notifications/count").json()["unread"]
    assert unread >= 1 and client.post("/api/notifications/read", json={}).json()["unread"] == 0
    assert client.post(f"/api/monitors/{mid}/close", json={"exit_date": "2026-01-02", "exit_price": 1}).status_code == 422   # nothing to close
    assert client.post(f"/api/monitors/{mid}/archive").json()["status"] == "archived"
    p = client.put("/api/preferences", json={"refresh_minutes": 5, "server_refresh": True, "caution_pct": 1.5}).json()
    assert p["refresh_minutes"] == 5 and p["server_refresh"] is True and p["caution_pct"] == 1.5
    assert client.put("/api/preferences", json={"refresh_minutes": 0}).status_code == 422
    assert client.get("/api/market/status?symbol=RELIANCE.NS").json()["timezone"].startswith("IST")


def test_prefill_from_a_backtest_and_the_scheduler_timing(client):
    from tests.test_service_api import request, wait
    bid = client.post("/api/backtests", json=request()).json()["id"]
    assert wait(client, bid)["status"] == "done"
    p = client.post("/api/monitors/prefill", json={"type": "backtest", "backtest_id": bid, "quote": False}).json()
    assert p["instrument"] == "TESTCO.NS" and p["source"]["headline"]["n_trades"] is not None and p["provider"] == "synthetic_demo"
    assert p["directions"] == ["long"] and p["strategy"]["entry_rules"]
    prefs = {"refresh_minutes": 15, "last_refresh_at": None}
    assert monitor_service._due(prefs, datetime(2026, 11, 25, 11, 0))                         # open
    assert not monitor_service._due({**prefs, "last_refresh_at": "2026-11-25T10:55:00"}, datetime(2026, 11, 25, 11, 0))
    assert monitor_service._due({**prefs, "last_refresh_at": "2026-11-25T15:20:00"}, datetime(2026, 11, 25, 16, 5))      # once after the close
    assert not monitor_service._due({**prefs, "last_refresh_at": "2026-11-25T16:05:00"}, datetime(2026, 11, 25, 19, 0))
    assert not monitor_service._due({**prefs, "last_refresh_at": "2026-11-27T16:05:00"}, datetime(2026, 11, 28, 11, 0))  # Saturday


def test_entries_passed_while_the_app_was_closed_are_reconstructed_once(client):
    mid = _start(client, kind="watch", entry_date=None, entry_price=None, quantity=None, stop_loss_price=None).json()["id"]
    m = database.monitor_get(mid)
    closes = [100.0] * 30
    closes[25] = closes[27] = 120.0                      # the rule is true on two bars, neither of them the latest
    df = frame(closes)
    strat = S(entry=G("AND", C("close", "gt", 110)))
    watch = cfg(strat, None, df, kind="watch", since=str(df.index[22].date()))
    ev = evaluate_monitor(watch, df, now=after(df))
    assert ev["signal"] == "WAIT" and [x["bar_time"][:10] for x in ev["missed"]] == [str(df.index[i].date()) for i in (25, 27)]
    assert evaluate_monitor({**watch, "since": str(df.index[26].date())}, df, now=after(df))["missed"] == ev["missed"][1:]
    assert evaluate_monitor({**watch, "since": None}, df, now=after(df))["missed"] == []           # a new monitor has no gap
    before = len(database.monitor_signals(mid))
    monitor_service._save_missed(m, ev["missed"])
    monitor_service._save_missed(m, ev["missed"])
    rows = [r for r in database.monitor_signals(mid) if (r["detail"] or {}).get("reconstructed")]
    assert len(rows) == 2 and len(database.monitor_signals(mid)) == before + 2


def test_average_cost_accounting_and_each_buy_fee_is_charged_once():
    m = {"id": "x", "direction": "long", "entry_price": 100.0}
    tx = lambda kind, q, p, c=0.0: {"kind": kind, "quantity": q, "price": p, "costs": c}
    pos = monitor_service.position_state(m, [tx("entry", 10, 100), tx("add", 10, 120), tx("exit", 5, 130)])
    assert pos["realized_pnl"] == 100 and pos["open_quantity"] == 15 and pos["avg_entry_price"] == 110      # 1,650 of cost left
    # sell part, buy more, sell the rest: the 10 paid on the first buy must not be charged as 12.50
    pos = monitor_service.position_state(m, [tx("entry", 10, 100, 10), tx("exit", 5, 100), tx("add", 10, 100), tx("exit", 15, 100)])
    assert pos["realized_pnl"] == -10 and pos["open_quantity"] == 0
