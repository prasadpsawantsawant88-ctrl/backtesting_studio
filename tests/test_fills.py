"""Hand-calculated fills. Each expected number is worked out in the comment, not taken from the engine."""
import pandas as pd
import pytest

from backend.backtest_engine import run_buy_hold, run_window
from backend.indicators import compute_indicator
from backend.strategy_schema import validate_strategy


def _frame(rows):
    idx = pd.bdate_range("2024-01-01", periods=len(rows))
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx).assign(Volume=1000)


def _flat(p):
    return [p, p, p, p]


def _strategy(comm=0.0, slip=0.0, mode="long_only", **risk):
    rule = lambda v: {"conditions": [{"left": {"ind": "close"}, "operator": "eq", "right": {"value": v}}]}
    body = {"name": "t", "instrument": "X", "entry_rules": rule(101), "exit_rules": rule(-1), "risk": risk,
            "costs": {"commission_rate": comm, "slippage_rate": slip}, "initial_capital": 100000}
    if mode == "long_short":                      # short on a close of 99
        body.update(mode=mode, entry_rules=rule(-1), short_entry_rules=rule(99), short_exit_rules=rule(-1))
    v = validate_strategy(body)
    assert v["valid"], v["errors"]
    return v["strategy"]


def _run(rows, strat):
    r = run_window(strat, _frame(rows), None, 0, len(rows))
    return r, r["trades"].iloc[0]


SIGNAL = [_flat(100), _flat(101)]                 # rule true on bar 1, fill at the open of bar 2


def test_slippage_is_charged_on_entry_and_exit():
    # fill 100*1.01 = 101, final sale 100*0.99 = 99; 939 shares fit; commission 0.1% each side
    r, t = _run(SIGNAL + [_flat(100)] * 4, _strategy(comm=0.001, slip=0.01))
    assert t.EntryPrice == pytest.approx(101) and t.ExitPrice == pytest.approx(99)
    fees = 939 * (101 + 99) * 0.001
    assert t.NetPnL == pytest.approx(939 * (99 - 101) - fees)
    assert t.SlippageCost == pytest.approx(939 * 2.0)                 # 1 rupee on each side
    assert r["stats"]["Equity Final [$]"] == pytest.approx(100000 + 939 * -2 - fees)


def test_short_pays_slippage_both_ways():
    rows = [_flat(100), _flat(99)] + [_flat(100)] * 4
    _, t = _run(rows, _strategy(slip=0.01, mode="long_short"))
    assert t.EntryPrice == pytest.approx(99) and t.ExitPrice == pytest.approx(101)


def test_buy_and_hold_pays_exit_slippage():
    st = run_buy_hold(_strategy(slip=0.01), _frame([_flat(100)] * 5))
    assert st["_trades"].iloc[0].ExitPrice == pytest.approx(99)


def test_gap_up_does_not_trigger_a_target_set_from_the_signal_close():
    # fill 120: target must be 132 and stop 114, so nothing is hit
    r, t = _run(SIGNAL + [[120, 121, 119, 120]] * 2 + [_flat(120)] * 2, _strategy(take_profit_pct=10, stop_loss_pct=5))
    assert t.TP == pytest.approx(132) and t.SL == pytest.approx(114)
    assert t.ExitSignal == "open_at_end_closed_by_engine"


def test_gap_down_entry_is_not_stopped_out_at_once():
    _, t = _run(SIGNAL + [[80, 82, 79, 81], [81, 82, 80, 81]] + [_flat(81)] * 2, _strategy(stop_loss_pct=5))
    assert t.SL == pytest.approx(76) and t.ExitSignal == "open_at_end_closed_by_engine"


@pytest.mark.parametrize("risk", [{"stop_loss_pct": 5}, {"trailing_stop_pct": 5}])
def test_stop_works_on_the_fill_bar(risk):
    # fill 110, stop 104.5, the same bar trades down to 100
    _, t = _run(SIGNAL + [[110, 111, 100, 108], [108, 109, 107, 108], _flat(108), _flat(108)], _strategy(**risk))
    assert t.EntryBar == t.ExitBar == 2 and t.ExitPrice == pytest.approx(104.5)


def test_stop_and_target_in_one_bar_takes_the_stop():
    _, t = _run(SIGNAL + [_flat(101), [101, 120, 80, 100], _flat(100), _flat(100)], _strategy(stop_loss_pct=5, take_profit_pct=10))
    assert t.ExitSignal == "stop_loss" and t.ExitPrice == pytest.approx(95.95)


def test_gap_through_stop_fills_at_the_open():
    _, t = _run(SIGNAL + [_flat(101), [90, 91, 89, 90], _flat(90), _flat(90)], _strategy(stop_loss_pct=5, slip=0.0))
    assert t.ExitPrice == pytest.approx(90)


def test_aroon_and_mfi_edge_cases():
    df = _frame([[p, p, p, p] for p in (10, 11, 12, 12, 13, 14)])
    assert compute_indicator(_frame([_flat(10)] * 6), "aroon_up", {"period": 3}).iloc[-1] == 100
    assert compute_indicator(df, "mfi", {"period": 3}).iloc[-1] == 100


def test_indicators_match_hand_calculations():
    df = _frame([_flat(p) for p in (10, 11, 12, 11, 13)])
    assert compute_indicator(df, "sma", {"period": 3}).iloc[-1] == pytest.approx(12)
    # EMA(3), alpha 0.5 from the first close: 10, 10.5, 11.25, 11.125, 12.0625
    assert compute_indicator(df, "ema", {"period": 3}).iloc[-1] == pytest.approx(12.0625)
    # Wilder RSI(2), alpha 0.5: gains 1,1,0,2 -> 1,1,.5,1.25 ; losses 0,0,1,0 -> 0,0,.5,.25 ; 100-100/(1+5)
    assert compute_indicator(df, "rsi", {"period": 2}).iloc[-1] == pytest.approx(100 - 100 / 6)


def test_signal_on_the_final_close_does_not_fill_the_same_day():
    # rule true only on the last bar, which opened far below its close
    r = run_window(_strategy(comm=0.001), _frame([_flat(100)] * 4 + [[80, 101, 80, 101]]), None, 0, 5)
    assert len(r["trades"]) == 0 and r["stats"]["Equity Final [$]"] == 100000


def test_open_trade_is_valued_at_the_last_close_and_matches_the_equity():
    r, t = _run(SIGNAL + [_flat(100), _flat(100), [90, 130, 90, 120]], _strategy())
    assert t.ExitPrice == pytest.approx(120) and t.Status.startswith("Open")
    assert r["stats"]["Equity Final [$]"] == pytest.approx(100000 + t.NetPnL)
