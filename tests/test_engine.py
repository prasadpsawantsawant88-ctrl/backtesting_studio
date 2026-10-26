import numpy as np
import pandas as pd
import pytest
from backend.backtest_engine import BacktestError, run_buy_hold, run_window
from backend.validation_service import split_windows
from tests.conftest import make_ohlc, make_strategy


def run(strat, df, a=0, b=None):
    return run_window(strat, df, None, a, len(df) if b is None else b, "t")


def test_signal_on_close_fill_at_next_open(rising):
    r = run(make_strategy(), rising)
    t = r["trades"].iloc[0]
    first_signal = int(np.argmax(rising["Close"].to_numpy() > 100))
    assert t.EntryBar == first_signal + 1                                   # filled one bar after the signal bar
    assert t.EntryPrice == pytest.approx(rising["Open"].iloc[first_signal + 1])   # at that bar's open, not the signal bar's close


def test_no_trade_strategy_is_a_valid_result():
    df = make_ohlc(np.full(80, 90.0))
    r = run(make_strategy(), df)
    assert len(r["trades"]) == 0
    assert r["stats"]["Equity Final [$]"] == pytest.approx(100000)


def test_open_position_at_end_is_flagged(rising):
    r = run(make_strategy(), rising)
    assert len(r["trades"]) == 1 and r["trades"].iloc[0].Status.startswith("Open")


def test_exit_rule_closes_trade_at_next_open():
    close = np.r_[np.full(30, 90.0), np.full(20, 110.0), np.full(30, 90.0)]
    exit_ = {"logic": "OR", "conditions": [{"left": {"ind": "close"}, "operator": "lt", "right": {"value": 100}}]}
    r = run(make_strategy(exit_=exit_), make_ohlc(close))
    t = r["trades"].iloc[0]
    assert t.ExitSignal == "exit_rule" and not t.Status.startswith("Open")
    assert t.ExitBar == 50 + 1                                              # first close < 100 is bar 50 -> fill on bar 51


def test_stop_loss_exits_at_stop_price():
    close = np.r_[np.full(10, 90.0), np.full(10, 110.0), np.linspace(110, 80, 20)]
    s = make_strategy(risk={"stop_loss_pct": 5.0, "take_profit_pct": None, "max_holding_bars": None})
    r = run(s, make_ohlc(close))
    t = r["trades"].iloc[0]
    assert t.ExitSignal == "stop_loss"
    assert t.ExitPrice == pytest.approx(t.EntryPrice * 0.95, rel=0.01)


def test_take_profit_and_max_holding():
    close = np.r_[np.full(10, 90.0), np.linspace(101, 140, 40)]
    r = run(make_strategy(risk={"stop_loss_pct": None, "take_profit_pct": 10.0, "max_holding_bars": None}), make_ohlc(close))
    assert r["trades"].iloc[0].ExitSignal == "take_profit"
    r = run(make_strategy(risk={"stop_loss_pct": None, "take_profit_pct": None, "max_holding_bars": 5}), make_ohlc(close))
    t = r["trades"].iloc[0]
    assert t.ExitSignal == "max_holding_bars" and t.ExitBar - t.EntryBar <= 6


def test_percentage_rule_with_bars_ago_reference():
    close = np.r_[np.full(30, 100.0), 106.0, np.full(20, 106.0)]
    entry = {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "pct_change_gte", "right": {"value": 5}, "reference": {"type": "bars_ago", "bars": 1}}]}
    r = run(make_strategy(entry=entry), make_ohlc(close))
    assert len(r["trades"]) == 1 and r["trades"].iloc[0].EntryBar == 31      # signal on bar 30 (+6%), fill on bar 31


def test_crossover_is_an_event_not_a_state():
    # Price crosses above 100 once and stays above, with a periodic exit: only one cross => only one entry.
    close = np.r_[np.full(20, 95.0), np.full(40, 105.0)]
    entry = {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "crosses_above", "right": {"value": 100}}]}
    exit_ = {"logic": "OR", "conditions": [{"left": {"ind": "close"}, "operator": "gt", "right": {"value": 1000}}]}
    r = run(make_strategy(entry=entry, exit_=exit_), make_ohlc(close))
    assert len(r["trades"]) == 1
    assert r["counters"]["orders_submitted"] == 1


def test_cash_and_equity_accounting_with_costs():
    close = np.r_[np.full(10, 90.0), np.full(10, 110.0), np.full(10, 90.0), np.full(10, 120.0), np.full(10, 90.0)]
    exit_ = {"logic": "OR", "conditions": [{"left": {"ind": "close"}, "operator": "lt", "right": {"value": 100}}]}
    s = make_strategy(exit_=exit_, costs={"commission_rate": 0.001, "slippage_rate": 0.0005})
    r = run(s, make_ohlc(close)); tr = r["trades"]
    assert len(tr) == 2
    assert r["stats"]["Equity Final [$]"] == pytest.approx(100000 + tr["NetPnL"].sum(), rel=1e-6)
    assert (tr["Fees"] > 0).all()
    free = run(make_strategy(exit_=exit_), make_ohlc(close))
    assert r["stats"]["Equity Final [$]"] < free["stats"]["Equity Final [$]"]   # costs reduce the result


def test_fixed_units_and_lot_rounding(rising):
    s = make_strategy(position_sizing={"method": "fixed_units", "value": 10})
    assert abs(run(s, rising)["trades"].iloc[0].Size) == 10
    s = make_strategy(position_sizing={"method": "fixed_cash", "value": 5000}, lot_size=7)
    size = abs(run(s, rising)["trades"].iloc[0].Size)
    assert size % 7 == 0 and size * rising["Close"].max() >= 0 and size > 0


def test_position_is_capped_to_what_cash_can_afford(rising):
    s = make_strategy(position_sizing={"method": "fixed_units", "value": 10_000_000})
    t = run(s, rising)["trades"].iloc[0]
    assert 0 < abs(t.Size) < 10_000_000
    assert abs(t.Size) * t.EntryPrice <= 100000 + 1e-6                       # never spends cash it does not have (no leverage)


def test_future_bars_cannot_change_past_decisions():
    rng = np.random.default_rng(1)
    close = 100 + np.cumsum(rng.normal(0, 1, 300))
    df = make_ohlc(close)
    entry = {"logic": "AND", "conditions": [{"left": {"ind": "sma", "params": {"period": 5}}, "operator": "crosses_above", "right": {"ind": "sma", "params": {"period": 20}}}]}
    exit_ = {"logic": "OR", "conditions": [{"left": {"ind": "sma", "params": {"period": 5}}, "operator": "crosses_below", "right": {"ind": "sma", "params": {"period": 20}}}]}
    s = make_strategy(entry=entry, exit_=exit_)
    a = run(s, df, 0, 200)["trades"]
    poisoned = df.copy(); poisoned.iloc[200:, :4] = 5.0                     # wreck everything after the window end
    b = run(s, poisoned, 0, 200)["trades"]
    cols = ["EntryBar", "ExitBar", "EntryPrice", "ExitPrice", "Size"]
    pd.testing.assert_frame_equal(a[cols].reset_index(drop=True), b[cols].reset_index(drop=True))


def test_too_short_window_is_reported():
    with pytest.raises(BacktestError):
        run(make_strategy(), make_ohlc(np.full(50, 90.0)), 0, 2)


def test_buy_and_hold_actually_buys():
    df = make_ohlc(np.linspace(100, 150, 60))
    st = run_buy_hold(make_strategy(), df)
    assert st["# Trades"] == 1 and st["Return [%]"] > 30


def test_split_windows_are_chronological_disjoint_and_complete():
    w = split_windows(10, 1010)
    assert [x[0] for x in w] == ["training", "validation", "test"]
    assert w[0][1] == 10 and w[-1][2] == 1010
    assert w[0][2] == w[1][1] and w[1][2] == w[2][1]
    assert w[0][2] - w[0][1] == 600 and w[1][2] - w[1][1] == 200


def test_split_test_window_ignores_training_decisions_only_through_history():
    """Each window is backtested separately and starts flat: a position opened in training is not carried into test."""
    df = make_ohlc(np.r_[np.full(30, 90.0), np.linspace(101, 150, 90)])
    r = run(make_strategy(), df, 60, 120)
    assert r["trades"].iloc[0].EntryBar >= 0 and r["data"].index[0] == df.index[60]
