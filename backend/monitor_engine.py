"""Evaluate one monitored strategy on its latest prices: HOLD, EXIT, CAUTION, ENTRY, WAIT or DATA UNAVAILABLE.

Deterministic and rule-based: the signal comes only from the strategy's own rules and the prices, never from a model.
It uses the same compiled rules (strategy_compiler) and the same exit mechanics as the backtest engine
(backtest_engine.make_strategy_class), replayed bar by bar from YOUR actual entry:

  * stop-loss and target are checked against each later bar's high/low; a gap through the level fills at the open;
    if both are inside one bar the stop is assumed first (as backtesting.py does);
  * the trailing stop follows the best high (low for shorts) of the completed bars since entry and never loosens;
  * exit rules are evaluated on each bar's close with the entry price and bars held, and fill at the next open;
  * a maximum holding period closes at the next open once reached.
On the entry day itself the stop and target are not checked against that day's high/low, because the app cannot
know whether those prices came before or after your entry.

Only completed bars give a confirmed signal. A bar that is still forming (market open, or today's daily bar before
16:00 IST) can only give a provisional one. Stale or missing data gives DATA UNAVAILABLE, never HOLD or EXIT.
"""
import math

import numpy as np
import pandas as pd

from . import market_calendar
from .indicators import CATALOG, PRICE_FIELDS
from .strategy_compiler import Compiler, CompileError, evaluate, match_dates
from .strategy_schema import CROSS_OPS, COMPARE_OPS, walk_conditions
from .trade_explainer import _explain_group, _short

SIGNALS = ("HOLD", "EXIT", "CAUTION", "ENTRY", "WAIT", "DATA_UNAVAILABLE", "CLOSED")
REASON_LABELS = {"stop_loss": "Stop-loss hit", "trailing_stop": "Trailing stop hit", "take_profit": "Target reached",
                 "exit_rule": "Exit rule satisfied", "max_holding_bars": "Maximum holding period reached"}


class EvalError(ValueError):
    pass


def _f(x, d=2):
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), d)


def _ts(ts):
    s = str(ts)
    return s[:-9] if s.endswith(" 00:00:00") else s


def entry_index(history, entry_date):
    """First bar on or after the entry date, or None when the entry is after the last bar."""
    if not entry_date:
        return None
    i = int(history.index.normalize().searchsorted(pd.Timestamp(entry_date).normalize()))
    return i if i < len(history) else None


def _levels(cfg, strat, side, entry_price):
    risk = strat.get("risk") or {}
    sl = cfg.get("stop_loss_price")
    if sl in (None, "") and risk.get("stop_loss_pct"):
        sl = entry_price * (1 - side * risk["stop_loss_pct"] / 100.0)
    tp = cfg.get("target_price")
    if tp in (None, "") and risk.get("take_profit_pct"):
        tp = entry_price * (1 + side * risk["take_profit_pct"] / 100.0)
    tsp = cfg.get("trailing_stop_pct")
    if tsp in (None, ""):
        tsp = risk.get("trailing_stop_pct")
    mh = cfg.get("max_holding_bars")
    if mh in (None, ""):
        mh = risk.get("max_holding_bars")
    return (float(sl) if sl not in (None, "") else None, float(tp) if tp not in (None, "") else None,
            float(tsp) if tsp else None, int(mh) if mh else None)


def _trail(history, e, i, side, tsp):
    """Trailing-stop level that applies to bar i: from the best price of bars e..i-1 (all complete before bar i)."""
    if not tsp or i <= e:
        return None
    if side == 1:
        return float(history["High"].iloc[e:i].max()) * (1 - tsp / 100.0)
    return float(history["Low"].iloc[e:i].min()) * (1 + tsp / 100.0)


def _effective_stop(initial, trail, side):
    vals = [v for v in (initial, trail) if v is not None]
    if not vals:
        return None, None
    best = max(vals) if side == 1 else min(vals)
    kind = "trailing_stop" if trail is not None and best == trail and (initial is None or trail != initial) else "stop_loss"
    return best, kind


def _intrabar(bar, side, stop, stop_kind, target):
    """Stop / target touched inside this bar? Stop first if both. Returns (reason, fill price) or None."""
    o, h, l = float(bar["Open"]), float(bar["High"]), float(bar["Low"])
    if stop is not None and ((side == 1 and l <= stop) or (side == -1 and h >= stop)):
        gap = (side == 1 and o <= stop) or (side == -1 and o >= stop)
        return stop_kind, o if gap else stop
    if target is not None and ((side == 1 and h >= target) or (side == -1 and l <= target)):
        gap = (side == 1 and o >= target) or (side == -1 and o <= target)
        return "take_profit", o if gap else target
    return None


def walk_position(history, comp, exit_node, cfg, strat, side, e, last):
    """Replay bars e..last for an open position. Returns the first exit event or None, plus the levels in force after `last`."""
    P = float(cfg["entry_price"])
    sl0, tp, tsp, mh = _levels(cfg, strat, side, P)
    for i in range(e, last + 1):
        bar = history.iloc[i]
        if i > e:
            stop, kind = _effective_stop(sl0, _trail(history, e, i, side, tsp), side)
            hit = _intrabar(bar, side, stop, kind, tp)
            if hit:
                return {"index": i, "date": _ts(history.index[i]), "reason": hit[0], "price": _f(hit[1]), "fill": "intrabar",
                        "detail": f"{REASON_LABELS[hit[0]]}: bar range {_f(bar['Low'])} to {_f(bar['High'])} touched {_f(stop if hit[0] != 'take_profit' else tp)}"
                                  + (" (opened through the level, so filled at the open)" if hit[1] == float(bar["Open"]) else "")}
        state = {"entry_price": P, "side": side, "bars_held": i - e}
        reason = None
        if exit_node is not None and evaluate(exit_node, i, state):
            reason = "exit_rule"
        elif mh and i - e >= mh:
            reason = "max_holding_bars"
        if reason:
            nxt = history.iloc[i + 1] if i + 1 < len(history) else None
            return {"index": i, "date": _ts(history.index[i]), "reason": reason, "price": _f(nxt["Open"]) if nxt is not None else None,
                    "fill": "next_open", "fill_date": _ts(history.index[i + 1]) if nxt is not None else None,
                    "detail": f"{REASON_LABELS[reason]} on the {_ts(history.index[i])[:16]} close" + (f" ({i - e} bars held)" if reason == "max_holding_bars" else "")
                              + ("; the strategy would sell at the next open" if side == 1 else "; the strategy would buy back at the next open")}
    return None


def _operands(groups):
    seen, out = set(), []
    for g in groups:
        for c, _ in (walk_conditions(g) if g else []):
            for side in ("left", "right"):
                o = c.get(side) or {}
                if o.get("ind") and o["ind"] in CATALOG and o["ind"] not in PRICE_FIELDS:      # price itself is shown separately
                    k = (o["ind"], tuple(sorted((o.get("params") or {}).items())))
                    if k not in seen:
                        seen.add(k)
                        out.append(o)
    return out


def _condition_tracker(comp, c, g, met):
    """Distance to a threshold, only where it means something (indicator or price against a fixed number or another line)."""
    op = c["operator"]
    if op not in COMPARE_OPS and op not in CROSS_OPS:
        return None
    L, R = comp.series(c["left"]), comp.series(c["right"])
    lv, rv = L[g], R[g]
    if np.isnan(lv) or np.isnan(rv):
        return None
    out = {"left": _short(c["left"]), "right": _short(c["right"]), "left_value": _f(lv, 4), "right_value": _f(rv, 4), "gap": _f(lv - rv, 4), "met": bool(met)}
    if op in CROSS_OPS:
        lp, rp = (L[g - 1], R[g - 1]) if g >= 1 else (np.nan, np.nan)
        out.update(kind="cross", previous_gap=_f(lp - rp, 4) if not (np.isnan(lp) or np.isnan(rp)) else None,
                   note=f"A cross needs the gap to change sign between two bars: previous {_f(lp - rp, 2)}, now {_f(lv - rv, 2)}.")
    else:
        out.update(kind="threshold", fixed=c["right"].get("value") is not None,
                   note=f"{_short(c['left'])} is {abs(lv - rv):,.2f} {'above' if lv > rv else 'below'} {_short(c['right'])}.")
    return out


def _conditions(comp, group, g, e, state_now, state_entry):
    if not group or not group.get("conditions"):
        return []
    now = _explain_group(comp, group, g, state_now)
    then = _explain_group(comp, group, e, state_entry) if e is not None and e <= g else [None] * len(now)
    leaves = [c for c, _ in walk_conditions(group)]
    rows = []
    for c, n, t in zip(leaves, now, then):
        rows.append({"text": n["text"], "values": n["values"], "met": n["met"], "worked": n["worked"], "at_entry": t["values"] if t else None,
                     "met_at_entry": t["met"] if t else None, "tracker": _condition_tracker(comp, c, g, n["met"])})
    return rows


def _logic_text(group):
    if not group or not group.get("conditions"):
        return None
    logic = group.get("logic", "AND")
    return {"AND": "ALL of these must be true", "OR": "ANY ONE of these is enough", "NOT": "NONE of these may be true (NOT)"}.get(logic, logic) + \
        (" (nested groups keep their own AND/OR logic)" if any("conditions" in n for n in group["conditions"]) else "")


def evaluate_monitor(cfg, history, benchmark=None, now=None):
    """cfg: {strategy (validated dict), kind: position|paper|watch, direction: long|short, entry_date, entry_price, quantity,
    stop_loss_price, target_price, trailing_stop_pct, max_holding_bars, caution_pct, costs}. history: cleaned OHLCV, may end with a forming bar."""
    strat, symbol = cfg["strategy"], cfg["instrument"]
    interval = strat.get("timeframe") or "1d"
    now = now or market_calendar.now_ist()
    session = market_calendar.session_state(symbol, now)
    base = {"evaluated_at": now.isoformat(timespec="seconds"), "session": session, "interval": interval, "notes": []}
    if history is None or len(history) == 0:
        return {**base, "signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "No market data", "reasons": ["No prices could be loaded."]}
    forming = not market_calendar.bar_is_complete(symbol, interval, history.index[-1], now)
    g = len(history) - 2 if forming else len(history) - 1
    if g < 1:
        return {**base, "signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "Not enough completed bars", "reasons": ["Fewer than two completed bars are available."]}
    fresh = market_calendar.freshness(symbol, interval, history.index[g], now)
    comp = Compiler(history, benchmark)
    groups = {"entry_long": strat.get("entry_rules"), "exit_long": strat.get("exit_rules"), "entry_short": strat.get("short_entry_rules"), "exit_short": strat.get("short_exit_rules")}
    try:
        nodes = {k: comp.group(v) if v and v.get("conditions") else None for k, v in groups.items()}
    except (CompileError, KeyError, ValueError) as exc:
        return {**base, "signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "The rules cannot be evaluated on this data", "reasons": [str(exc)]}
    warmup = max(comp.used.values()) if comp.used else 0
    last, cur = history.iloc[g], history.iloc[-1]
    price, price_time = float(cur["Close"]), _ts(history.index[-1])
    out = {**base, "as_of": _ts(history.index[g]), "latest_bar": price_time, "latest_is_complete": not forming, "price": _f(price), "price_time": price_time,
           "completed_close": _f(last["Close"]), "freshness": fresh, "warmup_bars": warmup, "bars_available": g + 1,
           "indicators": [], "levels": [], "exit_event": None, "provisional": None}
    if forming:
        out["notes"].append(f"The {price_time[:16]} bar is still forming, so its price is provisional; confirmed signals use the {out['as_of'][:16]} close.")
    if session.get("state") == "unknown":
        out["notes"].append("Exchange hours for this symbol are unknown, so a bar of today is treated as still forming.")

    kind = cfg.get("kind", "position")
    side = -1 if cfg.get("direction") == "short" else 1
    e = None
    if kind != "watch":
        if cfg.get("entry_date") and pd.Timestamp(cfg["entry_date"]).normalize() < history.index[0].normalize():
            return {**out, "signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "History does not reach the entry date",
                    "reasons": [f"The loaded prices start on {_ts(history.index[0])[:10]}, after your entry date {cfg['entry_date']}."]}
        e = entry_index(history, cfg.get("entry_date"))
        if e is not None and e > g:
            e = None              # entered on the bar that is still forming: nothing completed since the entry yet
    state_now = {"entry_price": float(cfg["entry_price"]), "side": side, "bars_held": max(0, g - e)} if e is not None else None
    state_entry = {"entry_price": float(cfg["entry_price"]), "side": side, "bars_held": 0} if e is not None else None

    for o in _operands(groups.values()):
        y = comp.series(o)
        out["indicators"].append({"label": _short(o), "name": o["ind"], "unit": CATALOG[o["ind"]].get("unit", ""), "now": _f(y[g], 4), "previous": _f(y[g - 1], 4) if g >= 1 else None,
                                  "provisional": _f(y[-1], 4) if forming else None, "at_entry": _f(y[e], 4) if e is not None and e <= g else None})
    exit_group = groups["exit_long"] if side == 1 else groups["exit_short"]
    out["rules"] = {"entry": _conditions(comp, groups["entry_long"] if side == 1 or kind == "watch" else groups["entry_short"], g, e, None, None),
                    "entry_logic": _logic_text(groups["entry_long"] if side == 1 or kind == "watch" else groups["entry_short"]),
                    "exit": _conditions(comp, exit_group, g, e, state_now, state_entry) if kind != "watch" else [],
                    "exit_logic": _logic_text(exit_group) if kind != "watch" else None}
    def add_dates(key, group):
        for row, (condition, _) in zip(out["rules"][key], walk_conditions(group)):
            row.update(match_dates(comp.condition(condition), history.index, g))

    if out["rules"]["entry"]:
        add_dates("entry", groups["entry_long"] if side == 1 or kind == "watch" else groups["entry_short"])
    if kind == "watch" and strat.get("mode") == "long_short" and groups["entry_short"]:
        out["rules"]["short_entry"] = _conditions(comp, groups["entry_short"], g, None, None, None)
        add_dates("short_entry", groups["entry_short"])

    if fresh["state"] == "stale":
        return {**out, "signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "Market data is stale", "reasons": [fresh["note"]]}
    if g < warmup:              # `warmup` is the first bar where every indicator has a value (len(history) if one never does)
        return {**out, "signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "Not enough history to warm up the indicators",
                "reasons": [f"The indicators need {warmup + 1} bars before they have values; only {g + 1} completed bars were loaded."]}
    if fresh["state"] == "delayed":
        out["notes"].append(fresh["note"])
    paid = float(cfg.get("first_entry_price") or 0)
    if kind != "watch" and e is not None and paid and cfg.get("provider") != "synthetic_demo":   # demo prices are random
        lo, hi = float(history["Low"].iloc[e]), float(history["High"].iloc[e])
        if not lo * 0.8 <= paid <= hi * 1.2:       # a split or bonus rescales past prices; comparing would fake a stop or a gain
            why = (f"Your entry price {paid:,.2f} is far outside the {_ts(history.index[e])[:10]} range in the price history ({lo:,.2f} to {hi:,.2f}). "
                   "This usually means a split or bonus issue since you bought, or a typing mistake. Check the entry date, price and quantity.")
            return {**out, "signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "Your entry price does not match the price history", "reasons": [why]}

    if kind == "watch":
        return {**out, **_watch_signal(history, nodes, strat, g, forming, cfg.get("since"), warmup)}
    return {**out, **_position_signal(history, comp, nodes, cfg, strat, side, e, g, forming, price, now)}


def _watch_signal(history, nodes, strat, g, forming, since=None, warmup=0):
    def at(i):
        lg = evaluate(nodes["entry_long"], i)
        sh = strat.get("mode") == "long_short" and evaluate(nodes["entry_short"], i)
        if lg and sh:
            return None, "Both long and short entry rules are true; the engine skips such bars."
        if lg and nodes["exit_long"] is not None and nodes["exit_long"].static is not None and evaluate(nodes["exit_long"], i):
            return None, "The entry rules are true, but so is an exit rule; the engine lets the exit win."
        if sh and nodes["exit_short"] is not None and nodes["exit_short"].static is not None and evaluate(nodes["exit_short"], i):
            return None, "The short entry rules are true, but so is a short exit rule; the engine lets the exit win."
        return ("long" if lg else "short" if sh else None), None
    side, why = at(g)
    res = {"position": None, "missed": []}
    if since:                     # completed bars that passed since the last check, oldest first (at most 250)
        for i in range(max(warmup, g - 250), g):
            if _ts(history.index[i]) <= since:
                continue
            missed_side, _ = at(i)
            if missed_side:
                item = {"bar_time": _ts(history.index[i]), "side": missed_side, "price": _f(history["Close"].iloc[i])}
                exit_node = nodes["exit_long" if missed_side == "long" else "exit_short"]
                if exit_node is not None and exit_node.static is not None:      # say so if that entry is already over
                    over = next((j for j in range(i + 1, g + 1) if evaluate(exit_node, j)), None)
                    if over is not None:
                        item["exit_bar_time"] = _ts(history.index[over])
                res["missed"].append(item)
    if side:
        res.update(signal="ENTRY", confirmed=True, side=side, headline=f"ENTRY SIGNAL ({side.upper()}) on the {_ts(history.index[g])[:16]} close",
                   reasons=[f"The {side} entry rules are all satisfied on the last completed bar; the strategy would {'buy' if side == 'long' else 'sell short'} at the next open."])
    else:
        res.update(signal="WAIT", confirmed=True, side=None, headline="WAIT: no entry signal", reasons=[why or "The entry rules are not satisfied on the last completed bar."])
    if forming and not side:
        pside, _ = at(len(history) - 1)
        if pside:
            res["provisional"] = {"signal": "ENTRY", "side": pside, "note": "The entry rules are true on the bar that is still forming. This is provisional until that bar closes."}
    return res


def _position_signal(history, comp, nodes, cfg, strat, side, e, g, forming, price, now):
    P, qty = float(cfg["entry_price"]), float(cfg.get("quantity") or 0)
    sl0, tp, tsp, mh = _levels(cfg, strat, side, P)
    exit_node = nodes["exit_long"] if side == 1 else nodes["exit_short"]
    costs = cfg.get("costs") or strat.get("costs") or {}
    rate = float(costs.get("commission_rate") or 0) + float(costs.get("slippage_rate") or 0)
    pos = {"direction": "long" if side == 1 else "short", "entry_date": cfg.get("entry_date"), "entry_price": _f(P), "quantity": qty or None}
    if e is None:                 # entered after the last bar (for example today, before today's bar exists)
        res = _pnl(pos, P, price, qty, side, rate, None, None, None)
        res.update(initial_stop=_f(sl0), stop=_f(sl0), target=_f(tp), trailing_stop_pct=tsp, max_holding_bars=mh, bars_held=0)
        return {"signal": "HOLD", "confirmed": False, "position": res, "headline": "HOLD: no completed bar since your entry yet",
                "reasons": ["Exit conditions are checked from the first completed bar after the entry."], "levels": _level_rows(price, side, sl0, None, sl0, tp, mh, 0, cfg)}
    ev = walk_position(history, comp, exit_node, cfg, strat, side, e, g)
    end = ev["index"] if ev else g
    # levels that apply to the NEXT bar (the stop ratchets with every completed bar)
    trail_next = _trail(history, e, g + 1, side, tsp)
    stop_next, stop_kind = _effective_stop(sl0, trail_next, side)
    seg = history.iloc[e:end + 1]
    hi, lo = float(seg["High"].iloc[1:].max()) if len(seg) > 1 else P, float(seg["Low"].iloc[1:].min()) if len(seg) > 1 else P
    mfe = (hi / P - 1) * 100 if side == 1 else (1 - lo / P) * 100
    mae = (lo / P - 1) * 100 if side == 1 else (1 - hi / P) * 100
    closes = history["Close"].iloc[e:g + 1].to_numpy(dtype=float)
    path = 1 + side * (closes / P - 1)
    dd = float((path / np.maximum.accumulate(np.r_[1.0, path])[1:] - 1).min() * 100) if len(path) else 0.0
    pos = _pnl(pos, P, price, qty, side, rate, max(mfe, 0.0), min(mae, 0.0), min(dd, 0.0))
    pos.update(bars_held=g - e, initial_stop=_f(sl0), stop=_f(stop_next), stop_kind=stop_kind, trailing_level=_f(trail_next), trailing_stop_pct=tsp, target=_f(tp), max_holding_bars=mh,
               days_held=(now.date() - pd.Timestamp(cfg["entry_date"]).date()).days if cfg.get("entry_date") else None)
    levels = _level_rows(price, side, stop_next, stop_kind, sl0, tp, mh, g - e, cfg)
    res = {"position": pos, "levels": levels}
    if ev:
        return {**res, "signal": "EXIT", "confirmed": True, "exit_event": ev, "headline": f"EXIT SIGNAL: {REASON_LABELS[ev['reason']]}",
                "reasons": [ev["detail"]] + ([f"The strategy's exit price would be {ev['price']:,.2f} ({ev['fill'].replace('_', ' ')})."] if ev.get("price") else [])}
    if forming:                    # provisional: the forming bar against the levels and rules
        i = len(history) - 1
        bar = history.iloc[i]
        hit = _intrabar(bar, side, stop_next, stop_kind, tp)
        rule = exit_node is not None and evaluate(exit_node, i, {"entry_price": P, "side": side, "bars_held": i - e})
        if hit or rule:
            why = REASON_LABELS[hit[0]] if hit else REASON_LABELS["exit_rule"]
            res["provisional"] = {"signal": "EXIT", "reason": hit[0] if hit else "exit_rule",
                                  "note": f"{why} on the bar that is still forming ({_ts(history.index[i])[:16]}). Provisional: it is confirmed only if it still holds when the bar closes."}
            return {**res, "signal": "EXIT", "confirmed": False, "headline": f"EXIT SIGNAL (provisional): {why}", "reasons": [res["provisional"]["note"]]}
    near = [r for r in levels if r.get("caution")]
    if near:
        return {**res, "signal": "CAUTION", "confirmed": True, "headline": f"CAUTION: {near[0]['label']} is close",
                "reasons": [f"{r['label']} is {r['distance_pct']:.2f}% away, inside your {cfg.get('caution_pct')}% warning band." for r in near] + ["No exit condition is satisfied yet."]}
    return {**res, "signal": "HOLD", "confirmed": True, "headline": "HOLD: no exit condition is satisfied",
            "reasons": ["None of the strategy's exit conditions, stops, target or holding limit has been triggered since your entry."]}


def _pnl(pos, P, price, qty, side, rate, mfe, mae, dd):
    ret = side * (price / P - 1) * 100
    gross = side * (price - P) * qty if qty else None
    fees = (P + price) * qty * rate if qty else None          # entry cost plus the estimated cost of exiting now
    return {**pos, "current_price": _f(price), "return_pct": _f(ret), "pnl_gross": _f(gross), "est_costs": _f(fees), "pnl": _f(gross - fees) if qty else None,
            "invested": _f(P * qty) if qty else None, "market_value": _f(price * qty) if qty else None, "mfe_pct": _f(mfe), "mae_pct": _f(mae), "max_drawdown_pct": _f(dd)}


def _level_rows(price, side, stop, stop_kind, initial_stop, target, mh, held, cfg):
    caution = float(cfg.get("caution_pct") or 0)
    rows = []
    for key, label, lvl in (("stop", "Trailing stop" if stop_kind == "trailing_stop" else "Stop-loss", stop), ("target", "Target", target)):
        if lvl is None:
            continue
        dist = (price - lvl) if (key == "stop") == (side == 1) else (lvl - price)       # positive = still away from the level
        pct = abs(price - lvl) / price * 100
        rows.append({"key": key, "label": label, "level": _f(lvl), "distance": _f(dist), "distance_pct": _f(pct), "triggered": dist <= 0, "meaningful": True,
                     "caution": bool(caution and dist > 0 and pct <= caution)})
    if mh:
        rows.append({"key": "max_hold", "label": "Maximum holding period", "level": mh, "distance": mh - held, "distance_pct": None, "triggered": held >= mh, "meaningful": True,
                     "caution": False, "progress": _f(min(1.0, held / mh), 3), "unit": "bars"})
    return rows
