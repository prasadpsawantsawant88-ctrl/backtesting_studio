"""Run a SMA 50/20 crossover on real NSE history through the app, and again with a separate, plain-pandas simulator.

Needs internet (Yahoo Finance). Exit code 1 if any result disagrees or fewer than 4 of the symbols could be loaded.
    python -m scripts.real_data_check
"""
import sys

from backend.backtest_engine import clean_bt_ohlc, run_window
from backend.data_provider import DataError, load_history
from backend.strategy_schema import validate_strategy

SYMBOLS = ["RELIANCE.NS", "INFY.NS", "TCS.NS", "HDFCBANK.NS", "ITC.NS", "TATASTEEL.NS"]
COMM, SLIP, CASH, FRACTION = 0.001, 0.0005, 1_000_000.0, 0.95


def reference(h):
    """Buy when SMA50 crosses above SMA20, sell when it crosses below; act at the next open."""
    a, b = h.Close.rolling(50).mean(), h.Close.rolling(20).mean()
    up = (a > b) & (a.shift() <= b.shift())
    down = (a < b) & (a.shift() >= b.shift())
    cash, shares, trades = CASH, 0, 0
    for i in range(2, len(h)):           # an order from bar i-1 (the first actionable bar is 1) fills at the open of bar i
        o = h.Open.iloc[i]
        if not shares and up.iloc[i - 1]:
            price = o * (1 + SLIP)
            shares = int(cash * FRACTION // (price + o * COMM))
            cash -= shares * price * (1 + COMM)
        elif shares and down.iloc[i - 1]:
            price = o * (1 - SLIP)
            cash, shares, trades = cash + shares * price * (1 - COMM), 0, trades + 1
    if shares:
        cash, trades = cash + shares * h.Close.iloc[-1] * (1 - SLIP) * (1 - COMM), trades + 1
    return cash, trades


def main():
    cross = lambda op: {"conditions": [{"left": {"ind": "sma", "params": {"period": 50}}, "operator": op, "right": {"ind": "sma", "params": {"period": 20}}}]}
    checked = bad = 0
    for symbol in SYMBOLS:
        try:
            raw, meta = load_history(symbol, "2018-01-01", "2026-01-01")
        except DataError as exc:
            print(f"{symbol}: NOT TESTED, download failed: {str(exc)[:200]}")
            continue
        h = clean_bt_ohlc(raw)
        v = validate_strategy({"name": "check", "instrument": symbol, "entry_rules": cross("crosses_above"), "exit_rules": cross("crosses_below"),
                               "initial_capital": CASH, "costs": {"commission_rate": COMM, "slippage_rate": SLIP},
                               "position_sizing": {"method": "percent_equity", "value": FRACTION * 100}})
        run = run_window(v["strategy"], h, None, 0, len(h))
        got, n = run["stats"]["Equity Final [$]"], len(run["trades"])
        want, m = reference(h)
        ok = n == m and abs(got - want) / want < 1e-4
        checked, bad = checked + 1, bad + (not ok)
        print(f"{symbol}: {'OK' if ok else 'MISMATCH'} bars={len(h)} {str(h.index[0])[:10]}..{str(h.index[-1])[:10]} "
              f"trades app={n} reference={m} final app={got:,.2f} reference={want:,.2f}")
    print(f"{checked} of {len(SYMBOLS)} checked, {bad} mismatched")
    sys.exit(1 if bad or checked < 4 else 0)


if __name__ == "__main__":
    main()
