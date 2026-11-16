"""Plain-English reasons for every entry and exit: which rule conditions were true on the signal bar, with the
actual numbers, and why a stop, target or holding limit closed a trade. Built from the same compiled rules the
simulation used, evaluated on history up to the window end only."""
import numpy as np

from .candle_explainer import explain_pattern
from .candlestick_patterns import PATTERNS
from .indicators import CATALOG, PRICE_FIELDS
from .strategy_compiler import Compiler, evaluate
from .strategy_schema import COMPARE_OPS, CROSS_OPS, TREND_OPS, _condition_text, _is_group

EVENT_SUFFIX = " (event, on the bar of the cross)"


def _short(o):
    if o.get("value") is not None:
        return f"{o['value']:g}"
    name = o["ind"]
    if name in PRICE_FIELDS:
        return name
    merged = {**CATALOG[name]["params"], **(o.get("params") or {})}
    inner = ",".join(f"{v:g}" for v in merged.values())
    return f"{name.upper()}({inner})" if inner else name.upper()


def _num(x):
    return "n/a" if x is None or np.isnan(x) else f"{x:,.2f}"


def _at(a, i):
    return a[i] if 0 <= i < len(a) else np.nan


def _values(comp, c, g, state):
    """The numbers behind one condition on bar g, as one readable string."""
    op, L, ln = c["operator"], comp.series(c["left"]), _short(c["left"])
    name = (c["left"] or {}).get("ind") or ""
    if name.startswith("cdl_") and op in ("eq", "ge", "gt"):
        df, shown = comp.df, []
        for back in range(2, -1, -1):          # the last three candles, oldest first, so the pattern can be checked by eye
            j = g - back
            if j >= 0:
                r = df.iloc[j]
                shown.append(f"{_d(df.index[j])[:10]} O {_num(r['Open'])} H {_num(r['High'])} L {_num(r['Low'])} C {_num(r['Close'])}")
        return ("pattern present" if L[g] >= 1 else "pattern not present") + "; candles: " + " | ".join(shown)
    if op in COMPARE_OPS:
        R = comp.series(c["right"])
        return f"{ln} {_num(L[g])}, {_short(c['right'])} {_num(R[g])}"
    if op in CROSS_OPS:
        R = comp.series(c["right"])
        return (f"{ln} {_num(L[g])} vs {_short(c['right'])} {_num(R[g])} on this bar; "
                f"previous bar {_num(_at(L, g - 1))} vs {_num(_at(R, g - 1))}")
    if op in TREND_OPS:
        k = int(c["right"]["value"])
        return f"{ln} over the last {k + 1} bars: " + ", ".join(_num(_at(L, j)) for j in range(g - k, g + 1))
    ref = c["reference"]
    if ref["type"] == "entry_price":
        base, what = (state or {}).get("entry_price", np.nan), "entry price"
    elif ref["type"] == "bars_ago":
        base, what = _at(L, g - int(ref.get("bars", 1))), f"{int(ref.get('bars', 1))} bar(s) earlier"
    else:
        nm = "rolling_high" if ref["type"] == "rolling_high" else "rolling_low"
        base = comp.series({"ind": nm, "params": {"period": int(ref.get("period", 20))}})[g]
        what = f"{'highest high' if nm == 'rolling_high' else 'lowest low'} of the previous {int(ref.get('period', 20))} bars"
    change = (L[g] / base - 1) * 100 if base and not np.isnan(base) else np.nan
    return f"{ln} {_num(L[g])} vs {what} {_num(base)}: change {change:+.2f}%" if not np.isnan(change) else f"{ln} {_num(L[g])}"


def _leaves(group):
    for n in group.get("conditions", []):
        if _is_group(n):
            yield from _leaves(n)
        else:
            yield n


def _what(o):
    """One line saying what an indicator is, taken from the catalog. Price fields need none."""
    name = o.get("ind") or ""
    return None if o.get("value") is not None or name in PRICE_FIELDS or name not in CATALOG else f"{_short(o)} is: {CATALOG[name]['desc'].rstrip('.')}."


def _worked(comp, c, g, state, met):
    """Step-by-step arithmetic for one condition on bar g: list of {"text", "ok"} (ok None = information only)."""
    op, ln = c["operator"], _short(c["left"])
    name = (c["left"] or {}).get("ind") or ""
    L = comp.series(c["left"])
    if name.startswith("cdl_") and name[4:] in PATTERNS and op in ("eq", "ge", "gt"):
        params = {**PATTERNS[name[4:]][3], **((c["left"] or {}).get("params") or {})}
        r = explain_pattern(comp.df, name[4:], params, g)
        lines = [{"text": "Candles involved (prices in the instrument's currency):", "ok": None}] + [{"text": t, "ok": None} for t in r["candles"]] + r["checks"]
        lines.append({"text": ("All checks passed, so the pattern completed on this bar's close." if r["passed"] else "At least one check failed, so the pattern was not present on this bar."), "ok": r["passed"]})
        return lines
    lines = [{"text": t, "ok": None} for t in (_what(c["left"]), _what(c["right"]) if c.get("right") else None) if t]
    if op in COMPARE_OPS:
        R = comp.series(c["right"])
        l, r = L[g], R[g]
        diff = l - r
        pct = f" ({diff / r * 100:+.2f}% of {_short(c['right'])})" if r and not np.isnan(r) and c["right"].get("value") is None else ""
        words = {"gt": "above", "ge": "at or above", "lt": "below", "le": "at or below", "eq": "equal to"}[op]
        lines += [{"text": f"{ln} on the signal bar = {_num(l)}", "ok": None}, {"text": f"{_short(c['right'])} = {_num(r)}", "ok": None},
                  {"text": f"Test: is {ln} {words} {_short(c['right'])}?  {_num(l)} {COMPARE_OPS[op]} {_num(r)}  (difference {diff:+,.2f}{pct})", "ok": bool(met)}]
    elif op in CROSS_OPS:
        R = comp.series(c["right"])
        l0, r0, l1, r1 = _at(L, g - 1), _at(R, g - 1), L[g], R[g]
        up = op == "crosses_above"
        lines += [{"text": f"Previous bar: {ln} {_num(l0)} vs {_short(c['right'])} {_num(r0)}  ->  {ln} was {'at or below' if up else 'at or above'} it: {(l0 <= r0) if up else (l0 >= r0)}", "ok": None},
                  {"text": f"This bar: {ln} {_num(l1)} vs {_short(c['right'])} {_num(r1)}  ->  {ln} is {'above' if up else 'below'} it: {(l1 > r1) if up else (l1 < r1)}", "ok": None},
                  {"text": f"Test: {ln} {'crosses above' if up else 'crosses below'} {_short(c['right'])} = was {'below or equal' if up else 'above or equal'} on the previous bar AND is {'above' if up else 'below'} now", "ok": bool(met)}]
    elif op in TREND_OPS:
        k = int(c["right"]["value"])
        vals = [_at(L, j) for j in range(g - k, g + 1)]
        steps = [f"{_num(vals[i])} -> {_num(vals[i + 1])} ({'up' if vals[i + 1] > vals[i] else 'down' if vals[i + 1] < vals[i] else 'flat'})" for i in range(len(vals) - 1)]
        lines += [{"text": f"{ln} over the last {k + 1} bars, oldest first: " + "; ".join(steps), "ok": None},
                  {"text": f"Test: {ln} {'rose' if op == 'rising_for' else 'fell'} on each of the last {k} bars", "ok": bool(met)}]
    else:
        pct = c["right"]["value"]
        ref = c["reference"]
        if ref["type"] == "entry_price":
            base, what = (state or {}).get("entry_price", np.nan), "the entry price"
        elif ref["type"] == "bars_ago":
            base, what = _at(L, g - int(ref.get("bars", 1))), f"its value {int(ref.get('bars', 1))} bar(s) earlier"
        else:
            nm = "rolling_high" if ref["type"] == "rolling_high" else "rolling_low"
            base = comp.series({"ind": nm, "params": {"period": int(ref.get("period", 20))}})[g]
            what = f"the {'highest high' if nm == 'rolling_high' else 'lowest low'} of the previous {int(ref.get('period', 20))} bars"
        change = (L[g] / base - 1) * 100 if base and not np.isnan(base) else np.nan
        lines += [{"text": f"{ln} on the signal bar = {_num(L[g])}", "ok": None}, {"text": f"Reference: {what} = {_num(base)}", "ok": None},
                  {"text": f"Change = ({_num(L[g])} / {_num(base)} - 1) x 100 = {change:+.2f}%; the rule asks for {'at least' if op == 'pct_change_gte' else 'at most'} {pct:g}%", "ok": bool(met)}]
    return lines


def _explain_group(comp, group, g, state):
    items = []
    for c in _leaves(group):
        met = evaluate(comp.condition(c), g, state)
        try:
            worked = _worked(comp, c, g, state, met)
        except Exception:        # the worked lines are extra detail; never lose the main explanation
            worked = []
        items.append({"text": _condition_text(c).replace(EVENT_SUFFIX, ""), "values": _values(comp, c, g, state), "met": bool(met), "worked": worked})
    return items


def _d(ts):
    s = str(ts)
    return s[:-9] if s.endswith(" 00:00:00") else s


def _gap(history, g, fill):
    """How far the fill was from the signal bar's close (overnight gap plus slippage), when it is worth mentioning."""
    if g < 0:
        return ""
    close = float(history["Close"].iloc[g])
    pct = (fill / close - 1) * 100
    return f" ({pct:+.2f}% from the signal close of {close:,.2f})" if abs(pct) >= 0.5 else ""


def _joined(items):
    met = [i for i in items if i["met"]]
    return "; ".join(f"{i['text']} ({i['values']})" for i in met) if met else "the rule group was satisfied"


def explain_trades(strat, history, benchmark, s_idx, e_idx, trades):
    """Return {trade_no: {"entry": {...}, "exit": {...}}}. Never raises: a missing explanation must not break a run."""
    out = {}
    if trades is None or len(trades) == 0:
        return out
    try:
        comp = Compiler(history.iloc[:e_idx], benchmark)
        risk = strat["risk"]
        for _, t in trades.iterrows():
            long = t["Side"] == "Long"
            side = 1 if long else -1
            eb, xb = int(t["EntryBar"]), int(t["ExitBar"])
            fill_in, fill_out = _d(t["EntryTime"]), _d(t["ExitTime"])
            entry_group = strat["entry_rules"] if long else strat.get("short_entry_rules")
            g = s_idx + eb - 1
            items = _explain_group(comp, entry_group, g, None) if entry_group and g >= 0 else []
            sig_in = _d(history.index[g]) if g >= 0 else None
            e = {"signal_date": sig_in, "fill_date": fill_in, "fill_price": float(t["EntryPrice"]), "items": items,
                 "logic": (entry_group or {}).get("logic", "AND"),
                 "summary": f"Signal on the {sig_in} close: {_joined(items)}. Order filled at the next bar's open, {fill_in}, at {t['EntryPrice']:,.2f}{_gap(history, g, t['EntryPrice'])}."}
            why = t["ExitSignal"]
            held = xb - eb
            x = {"kind": why, "fill_date": fill_out, "fill_price": float(t["ExitPrice"]), "items": [], "signal_date": None, "logic": None}
            if why == "exit_rule":
                grp = strat["exit_rules"] if long else strat.get("short_exit_rules")
                gx = s_idx + xb - 1
                state = {"entry_price": float(t["EntryPrice"]), "side": side, "bars_held": held - 1}
                xi = _explain_group(comp, grp, gx, state) if grp else []
                x.update(items=xi, logic=(grp or {}).get("logic", "OR"), signal_date=_d(history.index[gx]))
                x["summary"] = f"Exit signal on the {x['signal_date']} close: {_joined(xi)}. Order filled at the next bar's open, {fill_out}, at {t['ExitPrice']:,.2f}."
            elif why in ("stop_loss", "trailing_stop"):
                lvl = t["SL"]
                kind = "Trailing stop" if why == "trailing_stop" else "Stop-loss"
                detail = (f"{risk['trailing_stop_pct']:g}% below the best price since entry" if why == "trailing_stop"
                          else f"{risk['stop_loss_pct']:g}% from the entry price {t['EntryPrice']:,.2f}")
                x["summary"] = (f"{kind} hit: price {'fell' if long else 'rose'} to the stop level {_num(lvl)} ({detail}) on {fill_out}. "
                                f"Filled at {t['ExitPrice']:,.2f}; a gap through the level fills at the open instead.")
            elif why == "take_profit":
                x["summary"] = (f"Take-profit hit: price {'rose' if long else 'fell'} to the target {_num(t['TP'])} "
                                f"({risk['take_profit_pct']:g}% from the entry price {t['EntryPrice']:,.2f}) on {fill_out}. Filled at {t['ExitPrice']:,.2f}.")
            elif why == "max_holding_bars":
                x["summary"] = f"Holding limit: the position had been held {held} bars, the strategy's maximum of {risk['max_holding_bars']}. Closed at the next open, {fill_out}, at {t['ExitPrice']:,.2f}."
            else:
                x["summary"] = f"The test window ended with the position still open, so it was closed at the last price, {t['ExitPrice']:,.2f}, on {fill_out}. No exit rule fired."
            out[str(int(t["TradeNo"]))] = {"entry": e, "exit": x}
    except Exception:       # explanations are a convenience; the run itself must not fail
        return {}
    return out


def attach_explanations(strat, history, benchmark, s_idx, e_idx, trades):
    """Add EntryWhy / ExitWhy text columns to the trades frame and return the detailed explanations."""
    exp = explain_trades(strat, history, benchmark, s_idx, e_idx, trades)
    if trades is not None and len(trades):
        trades["EntryWhy"] = [exp.get(str(int(n)), {}).get("entry", {}).get("summary", "") for n in trades["TradeNo"]]
        trades["ExitWhy"] = [exp.get(str(int(n)), {}).get("exit", {}).get("summary", "") for n in trades["TradeNo"]]
    return exp
