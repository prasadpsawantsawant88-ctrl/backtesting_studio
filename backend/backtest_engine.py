"""Run a validated strategy through backtesting.py and collect its native output.

Timing model (no look-ahead):
  * Indicators/rules are computed from completed bars only (see strategy_compiler.py).
  * A signal found on bar T is submitted at the end of bar T and filled at the OPEN of bar T+1.
  * Every fill, entry AND exit, is moved against you by the slippage rate. backtesting.py's own `spread`
    only adjusts entries, so StudioBroker below applies the same rate to exits.
  * Percentage stops/targets are set from the actual fill price and are active on the fill bar itself.
  * Commission is charged by backtesting.py on entry and on exit.
Stops/targets are checked by the engine against each bar's high/low; if both could have been
hit in one bar, backtesting.py assumes the stop was hit first (the conservative choice).
"""
import math
import numpy as np
import pandas as pd
from functools import partial
from backtesting import Backtest, Strategy
from backtesting.backtesting import _Broker      # private API: backtesting is pinned in requirements.txt

from .strategy_compiler import compile_strategy, evaluate, CompileError


class BacktestError(RuntimeError):
    pass


def clean_bt_ohlc(df):
    out = df.copy()
    for c in ["Open", "High", "Low", "Close"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["Volume"] = pd.to_numeric(out["Volume"], errors="coerce").fillna(0.0) if "Volume" in out.columns else 0.0
    out = out.dropna(subset=["Open", "High", "Low", "Close"])
    out = out[(out[["Open", "High", "Low", "Close"]] > 0).all(axis=1)]
    out["High"] = out[["Open", "High", "Low", "Close"]].max(axis=1)
    out["Low"] = out[["Open", "High", "Low", "Close"]].min(axis=1)
    return out[["Open", "High", "Low", "Close", "Volume"]]


class StudioBroker(_Broker):
    """Two corrections to backtesting.py 0.6.6, both covered by tests/test_fills.py:
    exits pay slippage too, and percentage stops/targets are measured from the fill, not the signal close."""

    def __init__(self, *, risk=None, **kwargs):
        super().__init__(**kwargs)
        self._risk = risk or {}
        self._seen = None

    def next(self):
        """With finalize_trades the library runs the last bar a second time, which would fill an order placed on
        the final close at that same day's open. Instead: drop new orders and value open trades at the last close."""
        i = len(self._data) - 1
        if i != self._seen:
            self._seen = i
            return super().next()
        for trade in list(self.trades):
            self._close_trade(trade, self.last_price, i)
        self.orders.clear()
        self._equity[i] = self.equity

    def _open_trade(self, price, size, sl, tp, time_index, tag):
        side = 1 if size > 0 else -1
        slp, tpp, tsp = (self._risk.get(k) for k in ("stop_loss_pct", "take_profit_pct", "trailing_stop_pct"))
        if slp:
            sl = price * (1 - side * slp / 100.0)
        if tsp:                                   # until a later bar improves it, the trail starts at the fill
            trail = price * (1 - side * tsp / 100.0)
            sl = trail if sl is None else (max if side == 1 else min)(sl, trail)
        if tpp:
            tp = price * (1 + side * tpp / 100.0)
        super()._open_trade(price, size, sl, tp, time_index, tag)

    def _close_trade(self, trade, price, time_index):
        super()._close_trade(trade, price * (1 - (1 if trade.size > 0 else -1) * self._spread), time_index)


def make_strategy_class(strat, nodes, offset, counters):
    """Build the backtesting.py Strategy subclass. `offset` maps window bar -> full-history bar."""
    sizing, risk = strat["position_sizing"], strat["risk"]
    slip, comm = strat["costs"]["slippage_rate"], strat["costs"]["commission_rate"]
    lot, reserve, leverage = int(strat["lot_size"]), strat["min_cash_reserve_pct"] / 100.0, strat["leverage"]
    long_short = strat["mode"] == "long_short"

    class CompiledStrategy(Strategy):
        def init(self):
            self.reasons = {}          # window bar index -> why we asked to close

        # --- sizing: returns a fraction (0,1), whole units (>=1), or None when nothing can be bought ---
        def _size(self, price):
            m, v = sizing["method"], sizing["value"]
            deployable = self.equity * (1 - reserve) * leverage
            unit_cost = price * (1 + slip) * (1 + comm) * 1.005     # small buffer for the overnight gap
            if m in ("percent_equity", "percent_cash"):
                return min(v / 100.0, 1 - reserve, 0.9999)
            if m == "fixed_units":
                units = int(v)
            elif m == "fixed_cash":
                units = math.floor(min(v, deployable) / unit_cost)
            else:  # risk_per_trade
                risk_cash = self.equity * v / 100.0
                units = math.floor(risk_cash / (price * risk["stop_loss_pct"] / 100.0))
            units = min(units, math.floor(deployable / unit_cost))
            units = (units // lot) * lot
            return units if units >= 1 else None

        def _levels(self, price, side):
            sl = tp = None
            if risk.get("stop_loss_pct"):
                sl = price * (1 - side * risk["stop_loss_pct"] / 100.0)
            if risk.get("take_profit_pct"):
                tp = price * (1 + side * risk["take_profit_pct"] / 100.0)
            tsp = risk.get("trailing_stop_pct")
            if tsp:      # the order must carry a stop, or backtesting.py would not check it on the fill bar
                trail = price * (1 - side * tsp / 100.0)
                sl = trail if sl is None else (max if side == 1 else min)(sl, trail)
            return sl, tp

        def next(self):
            i = len(self.data) - 1
            g = i + offset
            price = float(self.data.Close[-1])

            if self.position:
                tr = self.trades[-1]
                side = 1 if self.position.is_long else -1
                tsp = risk.get("trailing_stop_pct")
                if tsp:      # the stop only ever moves in the trade's favour, using bars that are already complete
                    if side == 1:
                        level = float(np.max(self.data.High[tr.entry_bar:])) * (1 - tsp / 100.0)
                        if tr.sl is None or level > tr.sl:
                            tr.sl = level
                    else:
                        level = float(np.min(self.data.Low[tr.entry_bar:])) * (1 + tsp / 100.0)
                        if tr.sl is None or level < tr.sl:
                            tr.sl = level
                state = {"entry_price": tr.entry_price, "side": side, "bars_held": i - tr.entry_bar}
                exit_node = nodes["exit_long"] if side == 1 else nodes["exit_short"]
                reason = None
                if evaluate(exit_node, g, state):
                    reason = "exit_rule"
                elif risk.get("max_holding_bars") and state["bars_held"] >= risk["max_holding_bars"]:
                    reason = "max_holding_bars"
                if reason:
                    self.position.close()
                    self.reasons[i] = reason
                return  # repeated entry signals while in a position are ignored (no pyramiding)

            cd = risk.get("cooldown_bars")
            if cd and self.closed_trades and i - self.closed_trades[-1].exit_bar < cd:
                return
            long_sig = evaluate(nodes["entry_long"], g)
            short_sig = long_short and evaluate(nodes["entry_short"], g)
            if long_sig and short_sig:
                counters["conflicting_entry_signals"] += 1
                return
            if long_sig and nodes["exit_long"] is not None and nodes["exit_long"].static is not None and evaluate(nodes["exit_long"], g):
                counters["entry_blocked_by_exit_signal"] += 1     # exit wins on a tie
                return
            if short_sig and nodes["exit_short"] is not None and nodes["exit_short"].static is not None and evaluate(nodes["exit_short"], g):
                counters["entry_blocked_by_exit_signal"] += 1
                return
            if not (long_sig or short_sig):
                return
            side = 1 if long_sig else -1
            size = self._size(price)
            if size is None:
                counters["skipped_insufficient_cash"] += 1
                return
            sl, tp = self._levels(price, side)
            tag = "entry_long" if side == 1 else "entry_short"
            counters["orders_submitted"] += 1
            if side == 1:
                self.buy(size=size, sl=sl, tp=tp, tag=tag)
            else:
                self.sell(size=size, sl=sl, tp=tp, tag=tag)

    return CompiledStrategy


class BuyAndHold(Strategy):
    def init(self):
        self.bought = False

    def next(self):
        # Buy on the first bar the engine gives us (filled at the next open, with the same costs as the strategy).
        if not self.bought:
            self.bought = True
            self.buy(size=0.9999)


def _build_bt(bt_data, strategy_class, strat, risk=None):
    bt = Backtest(
        bt_data, strategy_class, cash=strat["initial_capital"],
        spread=strat["costs"]["slippage_rate"], commission=strat["costs"]["commission_rate"],
        margin=1.0 / strat["leverage"], trade_on_close=False, hedging=False,
        exclusive_orders=True, finalize_trades=True,
    )
    bt._broker = partial(StudioBroker, *bt._broker.args, risk=risk, **bt._broker.keywords)
    return bt


def enrich_trades(stats, bt_data, strat, reasons):
    """Add the trade-log fields the native table lacks (side, fees, signals, open/closed flag)."""
    t = stats["_trades"].copy()
    if t.empty:
        return t
    spread = strat["costs"]["slippage_rate"]
    last_bar = len(bt_data) - 1
    t.insert(0, "TradeNo", np.arange(1, len(t) + 1))
    t["Side"] = np.where(t["Size"] > 0, "Long", "Short")
    t["PositionValue"] = t["Size"].abs() * t["EntryPrice"]
    t["GrossPnL"] = t["PnL"] + t["Commission"]            # before commission, after slippage
    t["Fees"] = t["Commission"]
    t["NetPnL"] = t["PnL"]
    side = np.sign(t["Size"])
    raw_entry = t["EntryPrice"] / (1 + side * spread)
    raw_exit = t["ExitPrice"] / (1 - side * spread)
    t["SlippageCost"] = t["Size"].abs() * (raw_entry * spread + raw_exit * spread)
    exit_signal = []
    for _, r in t.iterrows():
        sl, tp = r["SL"], r["TP"]
        long = r["Size"] > 0
        fill = r["ExitPrice"] / (1 - (1 if long else -1) * spread)     # price before exit slippage
        why = reasons.get(int(r["ExitBar"]) - 1)
        if why is None:
            if pd.notna(sl) and ((long and fill <= sl * (1 + 1e-9)) or (not long and fill >= sl * (1 - 1e-9))):
                why = "stop_loss"
                tsp, slp = strat["risk"].get("trailing_stop_pct"), strat["risk"].get("stop_loss_pct")
                if tsp:
                    initial = r["EntryPrice"] * (1 - (1 if long else -1) * slp / 100.0) if slp else None
                    if initial is None or abs(sl - initial) > 1e-9 * max(1.0, abs(initial)):
                        why = "trailing_stop"
            elif pd.notna(tp) and ((long and fill >= tp * (1 - 1e-9)) or (not long and fill <= tp * (1 + 1e-9))):
                why = "take_profit"
            else:
                why = "open_at_end_closed_by_engine"
        exit_signal.append(why)
    t["ExitSignal"] = exit_signal
    t["Status"] = np.where(t["ExitSignal"].eq("open_at_end_closed_by_engine") & (t["ExitBar"] >= last_bar), "Open at end (marked to last close)", "Closed")
    t["EntrySignal"] = t["Tag"]
    t["ReturnPct"] = t["ReturnPct"] * 100
    return t


def run_window(strat, history, benchmark, start_idx, end_idx, label="run"):
    """Backtest bars [start_idx, end_idx) of `history`. Rules see only data up to the window end."""
    if end_idx - start_idx < 3:
        raise BacktestError("The evaluation window has fewer than 3 bars.")
    visible = history.iloc[:end_idx]                      # nothing after the window end is ever visible
    try:
        nodes = compile_strategy(strat, visible, benchmark)
    except CompileError as exc:
        raise BacktestError(str(exc)) from exc
    window = history.iloc[start_idx:end_idx].copy()
    counters = {"orders_submitted": 0, "conflicting_entry_signals": 0, "entry_blocked_by_exit_signal": 0, "skipped_insufficient_cash": 0}
    cls = make_strategy_class(strat, nodes, start_idx, counters)
    bt = _build_bt(window, cls, strat, strat["risk"])
    try:
        stats = bt.run()
    except Exception as exc:
        raise BacktestError(f"The simulation engine failed: {exc}") from exc
    reasons = getattr(stats["_strategy"], "reasons", {})
    trades = enrich_trades(stats, window, strat, reasons)
    notes = []
    if nodes["warmup_bars"] > end_idx:
        notes.append("Indicator warm-up is longer than the available history: the rules could never produce a valid signal.")
    elif nodes["warmup_bars"] > start_idx:
        notes.append(f"Indicators need {nodes['warmup_bars']} bars of history; the first {nodes['warmup_bars'] - start_idx} bars of this window cannot produce signals.")
    unfilled = counters["orders_submitted"] - len(trades)
    if unfilled > 0:
        notes.append(f"{unfilled} order(s) were submitted but not filled (the signal came on the final bar, so it would fill after the test ends, or there was not enough cash at the next open).")
    if counters["skipped_insufficient_cash"]:
        notes.append(f"{counters['skipped_insufficient_cash']} signal(s) skipped because the position size rounded to zero shares.")
    if counters["conflicting_entry_signals"]:
        notes.append(f"{counters['conflicting_entry_signals']} bar(s) had both a long and a short entry signal and were skipped.")
    if counters["entry_blocked_by_exit_signal"]:
        notes.append(f"{counters['entry_blocked_by_exit_signal']} entry signal(s) were suppressed because an exit signal was true on the same bar (exit wins).")
    return {"label": label, "stats": stats, "bt": bt, "data": window, "trades": trades, "counters": counters,
            "notes": notes, "nodes_info": {"warmup_bars": nodes["warmup_bars"], "indicators_used": nodes["indicators_used"]}}


def run_buy_hold(strat, window):
    bt = _build_bt(window, BuyAndHold, strat)
    return bt.run()
