"""Currently Using Strategies: start using a strategy, keep it evaluated, record its signals, alert, and close or archive it.

A monitor freezes an exact copy of the strategy when it is started (rules, parameters, stops, timeframe, costs, plus a
hash), so later edits to a preset or saved strategy never change a position you are already following. Each refresh
loads prices once per symbol and bar size (monitor_data), evaluates every monitor with monitor_engine (the backtest
engine's own rules), stores the evaluation, adds one signal-history row per bar and alerts once per event.
Nothing here places orders: closing a position only records what you did at your broker.
"""
import hashlib
import json
import logging
import threading
import time
import uuid
from datetime import date, datetime, timedelta

import pandas as pd

from . import database, market_calendar, monitor_data, notifications
from .backtest_service import APP_VERSION
from .chart_service import indicator_layers, price_series
from .data_provider import DataError, INTRADAY, warmup_start
from .monitor_engine import REASON_LABELS, entry_index, evaluate_monitor
from .strategy_presets import PRESET_MAP, build_preset
from .strategy_schema import validate_strategy

log = logging.getLogger("backtesting_studio.monitor")
KINDS = {"position": "Open position", "paper": "Paper trade", "watch": "Watching (no position)"}
PREF_DEFAULTS = {"auto_refresh_ui": True, "refresh_minutes": 15, "server_refresh": False, "caution_pct": 2.0}
WATCH_LOOKBACK_DAYS = 400
_refresh_lock = threading.Lock()
_sched = {"thread": None}


class Conflict(ValueError):
    """The same strategy is already being monitored on this instrument."""


# ------------------------------------------------------------------ preferences
def preferences():
    p = {k: database.preference_get(k, v) for k, v in PREF_DEFAULTS.items()}
    p["last_refresh_at"] = database.preference_get("last_refresh_at")
    return p


def set_preferences(body):
    out = {}
    if "refresh_minutes" in body:
        m = int(body["refresh_minutes"])
        if not 1 <= m <= 1440:
            raise ValueError("Refresh interval must be between 1 and 1440 minutes.")
        out["refresh_minutes"] = m
    if "caution_pct" in body:
        c = float(body["caution_pct"])
        if not 0 <= c <= 50:
            raise ValueError("The warning band must be between 0 and 50%.")
        out["caution_pct"] = c
    for k in ("auto_refresh_ui", "server_refresh"):
        if k in body:
            out[k] = bool(body[k])
    for k, v in out.items():
        database.preference_set(k, v)
    return preferences()


# ------------------------------------------------------------------ where the strategy comes from
def _headline(result):
    runs = result.get("runs") or []
    run = next((r for r in runs if r["label"] == "Validation"), runs[0] if runs else None)
    if not run:
        return None
    o, ns, ta = run["overview"], run["native_stats"], run["trade_analysis"]
    n = ta.get("trades", 0) if ta.get("available") else 0
    return {"window": run["label"], "start": run["start"][:10], "end": run["end"][:10], "total_return_pct": o.get("total_return_pct"), "cagr_pct": o.get("cagr_pct"),
            "sharpe": o.get("sharpe"), "max_drawdown_pct": o.get("max_drawdown_pct"), "n_trades": o.get("n_trades"), "win_rate_pct": round(100 * ta["winners"] / n, 1) if n else None,
            "profit_factor": ns.get("Profit Factor"), "buy_hold_pct": o.get("buy_hold_return_executable_pct")}


def resolve_source(src):
    """-> (strategy dict, source info). src = {type: backtest|preset|saved|strategy, ...}."""
    t = (src or {}).get("type")
    if t == "backtest":
        rec = database.get_backtest(str(src.get("backtest_id")))
        if not rec or rec["status"] != "done" or not rec.get("result"):
            raise ValueError("That backtest was not found or has not finished.")
        res = rec["result"]
        return dict(res["strategy"]), {"type": "backtest", "backtest_id": rec["id"], "backtest_created_at": rec["created_at"], "data": res.get("request", {}).get("data"),
                                        "evaluation": res.get("evaluation", {}).get("mode"), "headline": _headline(res)}
    if t == "preset":
        if src.get("preset") not in PRESET_MAP:
            raise ValueError(f"Unknown preset '{src.get('preset')}'.")
        params = src.get("params") or {}
        return build_preset(src["preset"], params, {}), {"type": "preset", "preset": src["preset"], "params": params, "app_version": APP_VERSION}
    if t == "saved":
        row = database.get_strategy(int(src.get("saved_id")))
        if not row:
            raise ValueError("Saved strategy not found.")
        return dict(row["definition"]), {"type": "saved", "saved_id": row["id"], "saved_name": row["name"], "saved_version": row["version"]}
    if t == "strategy":
        if not isinstance(src.get("strategy"), dict):
            raise ValueError("No strategy definition was sent.")
        return dict(src["strategy"]), {"type": "custom", "app_version": APP_VERSION}
    raise ValueError("Say where the strategy comes from: a backtest, a preset, a saved strategy or a definition.")


def strategy_hash(strat):
    """Fingerprint of everything that decides signals. Same hash = same rules, parameters, stops and bar size."""
    keys = ("mode", "timeframe", "entry_rules", "exit_rules", "short_entry_rules", "short_exit_rules", "risk")
    return hashlib.sha256(json.dumps({k: strat.get(k) for k in keys}, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _validated(strat, instrument=None, timeframe=None, benchmark="__keep__", costs=None):
    s = dict(strat)
    if instrument:
        s["instrument"] = instrument.strip()
    if timeframe:
        s["timeframe"] = timeframe
    if benchmark != "__keep__":
        s["benchmark"] = benchmark or None
    if costs:
        s["costs"] = {**(s.get("costs") or {}), **costs}
    if not s.get("instrument"):
        raise ValueError("Choose the stock or instrument.")
    v = validate_strategy(s, benchmark_available=bool(s.get("benchmark")))
    if not v["valid"]:
        raise ValueError("The strategy is not valid: " + " | ".join(v["errors"]))
    st = v["strategy"]
    return st.model_dump() if hasattr(st, "model_dump") else dict(st), v.get("description", "")


def index():
    """Active and closed monitors in brief, so other pages can say 'already monitored'."""
    return [{"id": m["id"], "instrument": m["instrument"], "name": m["name"], "strategy": (m["config"] or {}).get("strategy_name") or m["name"],
             "preset": (m["source"] or {}).get("preset") or (m["config"] or {}).get("preset"),
             "strategy_hash": m["strategy_hash"], "kind": m["kind"], "status": m["status"], "signal": m["last_signal"]} for m in database.monitor_list(("active",))]


def prefill(params):
    """Everything the 'Start using strategy' form can fill in by itself, from a backtest, preset, saved strategy or definition."""
    src = {k: v for k, v in params.items() if v not in (None, "")}
    strat, info = resolve_source(src)
    instrument = (params.get("instrument") or strat.get("instrument") or "").strip()
    try:                       # fill in the schema defaults (costs, sizing) the way a run would
        strat = {**_validated(strat, instrument or "PREVIEW.NS")[0], "instrument": instrument or strat.get("instrument", "")}
    except ValueError:
        pass
    risk = strat.get("risk") or {}
    provider = (info.get("data") or {}).get("provider") or "yfinance"
    out = {"strategy": strat, "source": info, "name": strat.get("name"), "provider": provider, "instrument": instrument, "exchange": market_calendar.exchange_for(instrument),
           "timeframe": strat.get("timeframe") or "1d", "mode": strat.get("mode"), "directions": ["long", "short"] if strat.get("mode") == "long_short" else ["long"],
           "risk": {k: risk.get(k) for k in ("stop_loss_pct", "take_profit_pct", "trailing_stop_pct", "max_holding_bars")}, "costs": strat.get("costs"),
           "benchmark": strat.get("benchmark"), "preset": strat.get("preset"), "params": (PRESET_MAP.get(strat.get("preset")) or {}).get("params"),
           "caution_pct": preferences()["caution_pct"], "latest": None, "already": []}
    if instrument:
        h = strategy_hash(strat)
        out["already"] = [x for x in index() if x["instrument"] == instrument and x["strategy_hash"] == h]
        if params.get("quote", True) not in (False, "0", "false"):
            try:
                hist, _ = monitor_data.history(instrument, out["timeframe"], (date.today() - timedelta(days=30)).isoformat(), provider)
                out["latest"] = {"price": round(float(hist["Close"].iloc[-1]), 2), "time": str(hist.index[-1])[:16].replace(" 00:00", ""),
                                 "complete": market_calendar.bar_is_complete(instrument, out["timeframe"], hist.index[-1])}
            except (DataError, Exception) as exc:      # the form still works without a quote
                out["latest_error"] = str(exc)[:200]
    return out


# ------------------------------------------------------------------ create, edit, positions
def _num(body, key, lo=None, hi=None, allow_none=True, cast=float):
    v = body.get(key)
    if v in (None, ""):
        if allow_none:
            return None
        raise ValueError(f"'{key}' is required.")
    try:
        v = cast(v)
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' must be a number.")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValueError(f"'{key}' must be between {lo} and {hi}.")
    return v


def _date(body, key, required=True):
    v = body.get(key)
    if not v:
        if required:
            raise ValueError(f"'{key}' is required.")
        return None
    try:
        d = date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValueError(f"'{key}' must be a date (YYYY-MM-DD).")
    if d > market_calendar.now_ist().date():
        raise ValueError(f"'{key}' cannot be in the future.")
    return d.isoformat()


def _levels_config(body, direction, entry_price, defaults=None):
    d = dict(defaults or {})
    for k, lo, hi, cast in (("stop_loss_price", 0, None, float), ("target_price", 0, None, float), ("trailing_stop_pct", 0, 50, float),
                            ("max_holding_bars", 1, 100000, int), ("caution_pct", 0, 50, float)):
        if k in body:
            d[k] = _num(body, k, lo, hi, cast=cast)
    if entry_price:
        sl, tp = d.get("stop_loss_price"), d.get("target_price")
        if sl is not None and ((direction == "long" and sl >= entry_price) or (direction == "short" and sl <= entry_price)):
            raise ValueError(f"A {direction} stop-loss must be {'below' if direction == 'long' else 'above'} the entry price.")
        if tp is not None and ((direction == "long" and tp <= entry_price) or (direction == "short" and tp >= entry_price)):
            raise ValueError(f"A {direction} target must be {'above' if direction == 'long' else 'below'} the entry price.")
    return d


def create(body):
    strat0, info = resolve_source(body.get("source") or {})
    costs = body.get("costs") if isinstance(body.get("costs"), dict) else None
    strat, description = _validated(strat0, body.get("instrument") or strat0.get("instrument"), body.get("timeframe"), body.get("benchmark", "__keep__"), costs)
    instrument = strat["instrument"]
    kind = body.get("kind", "position")
    direction = body.get("direction", "long")
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {sorted(KINDS)}.")
    if direction not in ("long", "short"):
        raise ValueError("direction must be long or short.")
    if direction == "short" and strat.get("mode") != "long_short":
        raise ValueError("This strategy only has long rules, so it cannot follow a short position.")
    entry_date = entry_price = quantity = None
    if kind != "watch":
        entry_date = _date(body, "entry_date")
        entry_price = _num(body, "entry_price", 0.0001, allow_none=False)
        quantity = _num(body, "quantity", 0)
        invested = _num(body, "invested", 0)
        if not quantity and invested:
            quantity = float(int(invested // entry_price))
    cfg = _levels_config(body, direction, entry_price, {"caution_pct": preferences()["caution_pct"]})
    cfg.update(notes=(body.get("notes") or "")[:4000], provider=body.get("provider") or "yfinance", adjusted=bool(body.get("adjusted", True)),
               preset=strat.get("preset"), strategy_name=strat.get("name"), description=description)
    if cfg["provider"] not in ("yfinance", "csv", "synthetic_demo"):
        raise ValueError("Unknown data provider.")
    h = strategy_hash(strat)
    if not body.get("allow_duplicate"):
        dup = [m for m in database.monitor_list(("active",)) if m["instrument"] == instrument and m["strategy_hash"] == h and m["kind"] == kind
               and (kind == "watch" or m["entry_date"] == entry_date)]
        if dup:
            raise Conflict(f"This strategy is already monitored on {instrument} ({dup[0]['name']}, started {dup[0]['created_at'][:10]}).")
    mid = "m" + uuid.uuid4().hex[:11]
    name = (body.get("name") or strat.get("name") or "Strategy").strip()[:120]
    database.monitor_create({"id": mid, "name": name, "instrument": instrument, "exchange": body.get("exchange") or market_calendar.exchange_for(instrument), "kind": kind,
                             "direction": direction, "entry_date": entry_date, "entry_price": entry_price, "quantity": quantity, "config": cfg, "strategy": strat,
                             "strategy_hash": h, "source": {**info, "activated_at": database.now(), "strategy_version": h}})
    if kind != "watch":
        rate = float((strat.get("costs") or {}).get("commission_rate") or 0) + float((strat.get("costs") or {}).get("slippage_rate") or 0)
        entry_costs = _num(body, "entry_costs", 0)
        database.monitor_tx_add(mid, "entry", entry_date, entry_price, quantity or 0, entry_costs if entry_costs is not None else round(entry_price * (quantity or 0) * rate, 2),
                                reason="Position opened", notes=None)
    try:
        refresh([mid])
    except Exception as exc:                 # creating must not fail because prices are unavailable right now
        log.warning("First evaluation of %s failed: %s", mid, exc)
    return detail(mid, chart=False)


def position_state(m, txs=None):
    """Open quantity, average entry price, realized P&L and costs from the position's own transactions."""
    txs = database.monitor_txs(m["id"]) if txs is None else txs
    side = -1 if m["direction"] == "short" else 1
    qty = basis = realized = bought = cost_sold = entry_fees = unused_fees = exit_fees = 0.0
    exits = []
    for t in txs:
        q, p, c = float(t["quantity"] or 0), float(t["price"]), float(t["costs"] or 0)
        if t["kind"] in ("entry", "add"):
            qty, basis, bought, entry_fees, unused_fees = qty + q, basis + p * q, bought + q, entry_fees + c, unused_fees + c
        elif t["kind"] == "exit":
            avg = basis / qty if qty else (m["entry_price"] or p)
            fee_share = unused_fees * min(q / qty, 1.0) if qty else 0.0      # each buy-side fee is charged once
            unused_fees -= fee_share
            realized += side * (p - avg) * q - c - fee_share
            basis, qty, exit_fees, cost_sold = basis - avg * q, qty - q, exit_fees + c, cost_sold + avg * q
            exits.append(t)
    if qty > 1e-9:
        avg = basis / qty
    else:                                   # fully closed: average cost of the shares sold, not the first buy price
        sold = sum(float(t["quantity"] or 0) for t in exits)
        avg = cost_sold / sold if sold else float(m["entry_price"] or 0)
    return {"open_quantity": round(qty, 6), "avg_entry_price": round(avg, 4) if avg else None, "bought": bought, "realized_pnl": round(realized, 2) if exits else None,
            "remaining_basis": round(basis, 6), "cost_sold": round(cost_sold, 6), "unallocated_fees": unused_fees, "entry_costs": round(entry_fees, 2), "exit_costs": round(exit_fees, 2), "exits": exits, "notional": bought == 0}


def _engine_cfg(m, pos=None):
    c = m["config"] or {}
    pos = pos or position_state(m)
    return {"strategy": m["strategy"], "instrument": m["instrument"], "kind": m["kind"], "direction": m["direction"], "entry_date": m["entry_date"],
            "entry_price": pos["avg_entry_price"] or m["entry_price"], "first_entry_price": m["entry_price"], "quantity": pos["open_quantity"] if not pos["notional"] else None,
            "costs": m["strategy"].get("costs"), "provider": c.get("provider"), **{k: c.get(k) for k in ("stop_loss_price", "target_price", "trailing_stop_pct", "max_holding_bars", "caution_pct")}}


def update(mid, body):
    m = _get(mid)
    if m["status"] != "active":
        raise ValueError("Only an active monitor can be edited.")
    cfg = dict(m["config"] or {})
    fields = {}
    if "name" in body:
        name = (body.get("name") or "").strip()
        if not name:
            raise ValueError("The name cannot be empty.")
        fields["name"] = name[:120]
    if "notes" in body:
        cfg["notes"] = (body.get("notes") or "")[:4000]
    entry_price = m["entry_price"]
    if m["kind"] != "watch" and ("entry_price" in body or "entry_date" in body):
        txs = database.monitor_txs(mid)
        if any(t["kind"] != "entry" for t in txs):
            raise ValueError("The entry cannot be edited after quantity changes or exits; record a correction instead.")
        entry_price = _num(body, "entry_price", 0.0001, allow_none=False) if "entry_price" in body else entry_price
        fields.update(entry_price=entry_price, entry_date=_date(body, "entry_date") if "entry_date" in body else m["entry_date"])
        with database._lock, database._conn() as c:
            c.execute("UPDATE monitor_transactions SET price=?, date=? WHERE monitor_id=? AND kind='entry'", (entry_price, fields["entry_date"], mid))
        fields["entry_snapshot"] = None              # recaptured at the next evaluation, from the corrected entry bar
    cfg = _levels_config({k: v for k, v in body.items() if k in ("stop_loss_price", "target_price", "trailing_stop_pct", "max_holding_bars", "caution_pct")},
                         m["direction"], entry_price if m["kind"] != "watch" else None, cfg)
    database.monitor_update(mid, config=cfg, **fields)
    refresh([mid], offline=True)
    return detail(mid, chart=False)


def add_transaction(mid, body):
    """Change the quantity of an open position: kind 'add' buys more (sells more for a short), 'exit' with a part of the quantity is a partial exit."""
    m = _get(mid)
    if m["status"] != "active" or m["kind"] == "watch":
        raise ValueError("Quantity can only be changed on an active position or paper trade.")
    kind = body.get("kind")
    if kind == "exit":
        return close(mid, body)
    if kind != "add":
        raise ValueError("kind must be 'add' or 'exit'.")
    d = _date(body, "date")
    if d < m["entry_date"]:
        raise ValueError("The date cannot be before the entry date.")
    database.monitor_tx_add(mid, "add", d, _num(body, "price", 0.0001, allow_none=False), _num(body, "quantity", 0.0001, allow_none=False), _num(body, "costs", 0) or 0.0,
                            reason="Added to position", notes=(body.get("notes") or None))
    refresh([mid], offline=True)
    return detail(mid, chart=False)


def _check_holdings(mid, exit_date, quantity):
    """A back-dated sale must not sell shares that were only bought later."""
    held = 0.0
    txs = database.monitor_txs(mid) + [{"kind": "exit", "date": exit_date, "quantity": quantity, "id": float("inf")}]
    for t in sorted(txs, key=lambda t: (t["date"], t["id"])):
        held += float(t["quantity"] or 0) * (-1 if t["kind"] == "exit" else 1)
        if held < -1e-9:
            raise ValueError(f"On {t['date']} this would sell more than was held at that time. Check the exit date and quantity.")


def close(mid, body):
    """Record an exit you made at your broker (all of it, or part). Never places an order."""
    m = _get(mid)
    if m["status"] != "active":
        raise ValueError("This position is not active.")
    if m["kind"] == "watch":
        raise ValueError("A watched strategy has no position to close; archive it instead.")
    pos = position_state(m)
    exit_date = _date(body, "exit_date", required=False) or _date(body, "date")
    if exit_date < m["entry_date"]:
        raise ValueError("The exit date cannot be before the entry date.")
    price = _num(body, "exit_price", 0.0001, allow_none=True) or _num(body, "price", 0.0001, allow_none=False)
    q = _num(body, "quantity", 0)
    open_q = pos["open_quantity"]
    if pos["notional"]:
        q = 0.0
    elif q is None or q == 0:
        q = open_q
    elif q > open_q + 1e-9:
        raise ValueError(f"You can exit at most the open quantity ({open_q:g}).")
    ev = m.get("last_eval") or {}
    if not pos["notional"]:
        _check_holdings(mid, exit_date, q)
    followed = body.get("followed_signal")
    if followed in (None, ""):
        followed = ev.get("signal") == "EXIT"
    database.monitor_tx_add(mid, "exit", exit_date, price, q, _num(body, "costs", 0) or 0.0, reason=(body.get("reason") or "Closed")[:200],
                            followed_signal=bool(followed), notes=(body.get("notes") or None))
    pos = position_state(m)
    if pos["notional"] or pos["open_quantity"] <= 1e-9:
        side = -1 if m["direction"] == "short" else 1
        exits = pos["exits"]
        tot_q = sum(float(t["quantity"] or 0) for t in exits)
        avg_exit = sum(float(t["price"]) * float(t["quantity"] or 0) for t in exits) / tot_q if tot_q else price
        # Weighted average cost of the shares actually sold (an overall average of all buys is wrong after selling and buying again).
        entry_p = float(m["entry_price"]) if pos["notional"] or not tot_q else pos["cost_sold"] / tot_q
        strat_exit = ev.get("exit_event")
        gross_ret = side * (avg_exit / entry_p - 1) * 100
        net_ret = pos["realized_pnl"] / pos["cost_sold"] * 100 if not pos["notional"] and tot_q and pos["realized_pnl"] is not None else None
        journal = {"exit_date": exit_date, "entry_price": round(entry_p, 4), "exit_price": round(avg_exit, 4), "quantity": tot_q or None, "reason": (body.get("reason") or "Closed")[:200],
                   "followed_signal": bool(followed), "notes": body.get("notes") or None, "realized_pnl": pos["realized_pnl"] if not pos["notional"] else None,
                   "realized_return_pct": round(net_ret if net_ret is not None else gross_ret, 2), "gross_return_pct": round(gross_ret, 2),
                   "return_basis": "after costs" if net_ret is not None else "before costs (no quantity recorded)", "costs": round(pos["entry_costs"] + pos["exit_costs"], 2),
                   "days_held": (date.fromisoformat(exit_date) - date.fromisoformat(m["entry_date"])).days,
                   "strategy_exit": {"date": strat_exit["date"], "fill_date": strat_exit.get("fill_date"), "price": strat_exit.get("price"), "reason": REASON_LABELS.get(strat_exit["reason"]),
                                     "return_pct": round(side * (strat_exit["price"] / entry_p - 1) * 100, 2) if strat_exit.get("price") else None} if strat_exit else None,
                   "signal_at_close": ev.get("signal"), "closed_at": database.now()}
        database.monitor_update(mid, status="closed", closed=journal, last_signal="CLOSED")
    else:
        refresh([mid], offline=True)              # partial exit: update quantity and P&L
    return detail(mid, chart=False)


def archive(mid, restore=False):
    m = _get(mid)
    if restore:
        if m["status"] != "archived":
            raise ValueError("Only an archived strategy can be restored.")
        database.monitor_update(mid, status="closed" if m.get("closed") else "active")
    else:
        if m["status"] == "archived":
            return detail(mid, chart=False)
        if m["status"] == "active" and m["kind"] != "watch" and not position_state(m)["notional"] and position_state(m)["open_quantity"] > 0:
            raise ValueError("Close the position first (record your exit), then archive it.")
        database.monitor_update(mid, status="archived")
    return detail(mid, chart=False)


def _get(mid):
    m = database.monitor_get(mid)
    if not m:
        raise KeyError("Monitored strategy not found.")
    return m


# ------------------------------------------------------------------ evaluation
def _start_for(m, today=None):
    today = today or market_calendar.now_ist().date()
    tf = m["strategy"].get("timeframe") or "1d"
    anchor = m["entry_date"] or (today - timedelta(days=WATCH_LOOKBACK_DAYS)).isoformat()
    anchor = min(anchor, (today - timedelta(days=WATCH_LOOKBACK_DAYS)).isoformat()) if m["kind"] == "watch" else anchor
    if tf in INTRADAY:
        return anchor
    return warmup_start(anchor, tf)


def _history_for(m, cache, offline=False, bench=False):
    tf = m["strategy"].get("timeframe") or "1d"
    sym = m["strategy"].get("benchmark") if bench else m["instrument"]
    c = m["config"] or {}
    # Positions are compared with prices you actually paid, so they use prices NOT reduced for later dividends.
    adjusted = c.get("adjusted", True) and m["kind"] == "watch"
    key = (sym, tf, c.get("provider", "yfinance"), adjusted, bench)
    if key not in cache:
        start = _start_for(m)
        try:
            if offline and c.get("provider", "yfinance") == "yfinance":
                cache[key] = _cached_only(sym, tf, start, adjusted)
            else:
                cache[key] = monitor_data.history(sym, tf, start, c.get("provider", "yfinance"), adjusted)
        except DataError as exc:
            cache[key] = exc
    v = cache[key]
    if isinstance(v, Exception):
        raise v
    return v


def _cached_only(sym, tf, start, adjusted):
    csv, meta = monitor_data._paths(sym, tf, adjusted)
    if not csv.exists():
        return monitor_data.history(sym, tf, start, "yfinance", adjusted)
    from .backtest_engine import clean_bt_ohlc
    df = pd.read_csv(csv, index_col=0, parse_dates=True)
    return clean_bt_ohlc(df.loc[df.index >= pd.Timestamp(start)]), {"mode": "cached", "error": None}


def refresh(ids=None, offline=False):
    """Evaluate active monitors (all, or `ids`). Prices are loaded once per symbol and bar size. Returns a short report.
    offline=True re-evaluates from cached prices only (after an edit), without downloading."""
    if not _refresh_lock.acquire(blocking=bool(ids)):
        return {"busy": True, "message": "A refresh is already running; its results will appear when it finishes."}
    try:
        ms = [m for m in database.monitor_list(("active",), full=True) if not ids or m["id"] in ids]
        ms.sort(key=lambda m: (m["instrument"], m["strategy"].get("timeframe") or "1d"))
        cache, done, errors = {}, 0, []
        for m in ms:
            try:
                hist, meta = _history_for(m, cache, offline)
                bench = None
                if m["strategy"].get("benchmark"):
                    try:
                        bench = _history_for(m, cache, offline, bench=True)[0]
                    except DataError as exc:
                        raise DataError(f"Benchmark {m['strategy']['benchmark']} could not be loaded: {exc}")
                since = database.monitor_last_checked_bar(m["id"]) if m["kind"] == "watch" else None
                ev = evaluate_monitor({**_engine_cfg(m), "since": since}, hist, bench)
                ev["data"] = {k: meta.get(k) for k in ("mode", "error", "retrieved_at", "price_convention", "delay_note", "provider")}
                if meta.get("error"):
                    ev.setdefault("notes", []).append(f"The latest download failed, so cached prices were used: {meta['error'][:160]}")
            except (DataError, ValueError, KeyError) as exc:
                ev = {"signal": "DATA_UNAVAILABLE", "confirmed": False, "headline": "Market data unavailable", "reasons": [str(exc)[:300]],
                      "evaluated_at": market_calendar.now_ist().isoformat(timespec="seconds"), "session": market_calendar.session_state(m["instrument"])}
                errors.append({"id": m["id"], "error": str(exc)[:200]})
            _save_eval(m, ev)
            done += 1
        if not offline:
            database.preference_set("last_refresh_at", market_calendar.now_ist().isoformat(timespec="seconds"))
        return {"busy": False, "evaluated": done, "errors": errors, "at": market_calendar.now_ist().isoformat(timespec="seconds"),
                "downloads": sum(1 for v in cache.values() if not isinstance(v, Exception))}
    finally:
        _refresh_lock.release()


def _save_eval(m, ev):
    fields = {"last_eval": ev, "last_eval_at": database.now(), "last_signal": ev.get("signal"), "last_confirmed": 1 if ev.get("confirmed") else 0}
    if not m.get("entry_snapshot") and m["kind"] != "watch" and ev.get("rules") and any(i.get("at_entry") is not None for i in ev.get("indicators") or []):
        fields["entry_snapshot"] = {"captured_at": database.now(), "indicators": [{"label": i["label"], "value": i["at_entry"]} for i in ev["indicators"]],
                                    "entry_rules": [{"text": r["text"], "values": r["at_entry"], "met": r["met_at_entry"]} for r in ev["rules"].get("entry", [])],
                                    "exit_rules": [{"text": r["text"], "values": r["at_entry"], "met": r["met_at_entry"]} for r in ev["rules"].get("exit", [])]}
    database.monitor_update(m["id"], **fields)
    sig = ev.get("signal")
    bar = (ev.get("exit_event") or {}).get("date") if sig == "EXIT" and ev.get("confirmed") else ev.get("as_of")
    bar = bar or market_calendar.now_ist().date().isoformat()
    pos = ev.get("position") or {}
    detail = {"reasons": ev.get("reasons"), "indicators": [{"label": i["label"], "value": i["now"]} for i in ev.get("indicators") or []],
              "return_pct": pos.get("return_pct"), "stop": pos.get("stop"), "target": pos.get("target"), "exit_event": ev.get("exit_event"), "provisional": ev.get("provisional"),
              "reconstructed": bool(ev.get("as_of") and bar < ev["as_of"])}
    _save_missed(m, ev.pop("missed", None))
    # An exit found after the fact is filed under its own bar, so it carries the strategy's exit price, not today's price.
    price = (ev.get("exit_event") or {}).get("price") if detail["reconstructed"] and sig == "EXIT" else None
    price = price if price is not None else ev.get("price")
    database.monitor_signal_add(m["id"], bar, sig, bool(ev.get("confirmed")), price, ev.get("headline"), detail)
    _alert(m, {**ev, "price": price}, bar)


def _save_missed(m, missed):
    """Entry signals on bars nobody checked at the time. They are worked out afterwards from the prices loaded now, and say so."""
    added = []
    for x in missed or []:
        headline = f"ENTRY SIGNAL ({x['side'].upper()}) on the {x['bar_time'][:16]} close, reconstructed afterwards"
        detail = {"reconstructed": True, "side": x["side"], "indicators": [],
                  "reasons": ["The app did not check this bar at the time. Recalculated later from the prices then available."]}
        if x.get("exit_bar_time"):
            headline += f"; exit rule followed on {x['exit_bar_time'][:10]}"
            detail["reasons"].append(f"This entry is no longer current: the exit rule was true on the {x['exit_bar_time'][:10]} close.")
        if database.monitor_signal_add(m["id"], x["bar_time"], "ENTRY", True, x["price"], headline, detail):
            added.append(x)
    if added:
        last = added[-1]
        notifications.notify(m["id"], "entry", f"{len(added)} missed entry signal(s) · {m['name']} on {m['instrument']}",
                             f"Most recent on {last['bar_time'][:16]}." + (f" Its exit rule then fired on {last['exit_bar_time'][:10]}, so it is over." if last.get("exit_bar_time") else " Check current prices before acting."), last["price"], last["bar_time"],
                             f"{m['id']}|missed|{last['bar_time']}")


def _alert(m, ev, bar):
    sig, who = ev.get("signal"), f"{m['name']} on {m['instrument']}"
    body = " ".join(ev.get("reasons") or [])[:600]
    if sig == "EXIT" and ev.get("confirmed"):
        reason = (ev.get("exit_event") or {}).get("reason", "exit_rule")
        kind = {"stop_loss": "stop_loss", "trailing_stop": "stop_loss", "take_profit": "target"}.get(reason, "exit")
        notifications.notify(m["id"], kind, f"{ev.get('headline')} · {who}", body, ev.get("price"), bar, f"{m['id']}|exit|{bar}")
    elif sig == "ENTRY" and ev.get("confirmed"):
        notifications.notify(m["id"], "entry", f"{ev.get('headline')} · {who}", body, ev.get("price"), bar, f"{m['id']}|entry|{bar}")
    elif sig == "CAUTION":
        notifications.notify(m["id"], "caution", f"{ev.get('headline')} · {who}", body, ev.get("price"), bar, f"{m['id']}|caution|{bar}")
    elif sig == "DATA_UNAVAILABLE":
        day = market_calendar.now_ist().date().isoformat()
        notifications.notify(m["id"], "data", f"Market data unavailable · {who}", body, None, day, f"{m['id']}|data|{day}")


# ------------------------------------------------------------------ dashboard, detail, journal
def _row(m):
    ev = m.get("last_eval") or {}
    pos = ev.get("position") or {}
    fresh = (ev.get("freshness") or {}).get("state")
    return {"id": m["id"], "name": m["name"], "instrument": m["instrument"], "exchange": m["exchange"], "kind": m["kind"], "kind_label": KINDS.get(m["kind"]),
            "direction": m["direction"], "status": m["status"], "entry_date": m["entry_date"], "entry_price": pos.get("entry_price") or m["entry_price"],
            "quantity": pos.get("quantity") if pos else m["quantity"], "current_price": ev.get("price"), "price_time": ev.get("price_time"), "return_pct": pos.get("return_pct"),
            "pnl": pos.get("pnl"), "invested": pos.get("invested"), "days_held": pos.get("days_held"), "bars_held": pos.get("bars_held"), "stop": pos.get("stop"),
            "target": pos.get("target"), "signal": m["last_signal"] or "PENDING", "confirmed": m["last_confirmed"], "provisional": (ev.get("provisional") or {}).get("signal"),
            "headline": ev.get("headline"), "freshness": fresh, "evaluated_at": ev.get("evaluated_at"), "strategy": m["strategy"].get("name"),
            "preset": m["strategy"].get("preset"), "timeframe": m["strategy"].get("timeframe"), "source_type": (m["source"] or {}).get("type"),
            "synthetic": (m["config"] or {}).get("provider") == "synthetic_demo", "closed": m.get("closed")}


def rows(statuses=("active",)):
    return [_row(m) for m in database.monitor_list(statuses, full=True)]


def summary():
    rs = rows()
    pos = [r for r in rs if r["kind"] != "watch"]
    real = [r for r in pos if r["kind"] == "position"]
    count = lambda s: sum(1 for r in rs if r["signal"] == s)
    rets = [r["return_pct"] for r in pos if r["return_pct"] is not None]
    pnl = [r["pnl"] for r in real if r["pnl"] is not None]
    return {"active": len(rs), "open_positions": len(real), "paper_positions": sum(1 for r in pos if r["kind"] == "paper"), "watching": sum(1 for r in rs if r["kind"] == "watch"),
            "hold": count("HOLD"), "exit": count("EXIT"), "caution": count("CAUTION"), "entry": count("ENTRY"), "wait": count("WAIT"),
            "stale": sum(1 for r in rs if r["signal"] in ("DATA_UNAVAILABLE", "PENDING") or r["freshness"] in ("stale", "delayed")),
            "capital_deployed": round(sum(r["invested"] or 0 for r in real), 2) if real else None, "unrealized_pnl": round(sum(pnl), 2) if pnl else None,
            "average_return_pct": round(sum(rets) / len(rets), 2) if rets else None, "actionable": count("EXIT") + count("ENTRY"),
            "unread_notifications": database.notifications_unread(), "preferences": preferences()}


def detail(mid, chart=True):
    m = _get(mid)
    txs = database.monitor_txs(mid)
    out = {**{k: v for k, v in m.items() if k not in ("last_eval",)}, "row": _row(m), "evaluation": m.get("last_eval"), "transactions": txs,
           "position_state": {k: v for k, v in position_state(m, txs).items() if k != "exits"}, "signals": database.monitor_signals(mid, 200),
           "kind_label": KINDS.get(m["kind"]), "session": market_calendar.session_state(m["instrument"])}
    if chart:
        try:
            out["chart"] = _chart(m)
        except Exception as exc:             # the page still shows everything else
            out["chart_error"] = str(exc)[:300]
    return out


def _chart(m):
    cache = {}
    hist, _ = _history_for(m, cache, offline=True)
    bench = _history_for(m, cache, offline=True, bench=True)[0] if m["strategy"].get("benchmark") else None
    ev = m.get("last_eval") or {}
    e = entry_index(hist, m["entry_date"]) if m["entry_date"] else None
    s_idx = max(0, (e if e is not None else len(hist)) - 120)
    overlays, panels = indicator_layers(m["strategy"], hist, bench, s_idx, len(hist))
    window = hist.iloc[s_idx:]
    trades, levels = [], []
    pos = ev.get("position") or {}
    if e is not None:
        exev = ev.get("exit_event") or {}
        side = -1 if m["direction"] == "short" else 1
        exit_time = exev.get("fill_date") or exev.get("date") or str(hist.index[-1])
        exit_price = exev.get("price") or ev.get("price") or float(hist["Close"].iloc[-1])
        P, q = float(pos.get("entry_price") or m["entry_price"]), float(pos.get("quantity") or 0)
        trades.append({"TradeNo": 1, "Side": "Long" if side == 1 else "Short", "EntryTime": str(hist.index[e]), "ExitTime": str(pd.Timestamp(exit_time)), "EntryBar": e, "ExitBar": len(hist) - 1,
                       "Size": q * side, "EntryPrice": P, "ExitPrice": float(exit_price), "PositionValue": P * q, "GrossPnL": side * (exit_price - P) * q, "Fees": 0, "SlippageCost": 0,
                       "NetPnL": side * (exit_price - P) * (q or 1), "ReturnPct": side * (exit_price / P - 1) * 100, "Duration": "", "EntrySignal": "your entry",
                       "ExitSignal": exev.get("reason") or "open", "SL": pos.get("stop"), "TP": pos.get("target"), "Status": "Strategy exit" if exev else "Open",
                       "EntryWhy": "Your recorded entry", "ExitWhy": REASON_LABELS.get(exev.get("reason"), "Still open: marked at the latest price")})
        for key, label in (("stop", "Stop"), ("target", "Target"), ("initial_stop", "Initial stop")):
            v = pos.get(key)
            if v and not (key == "initial_stop" and v == pos.get("stop")):
                levels.append({"label": f"{label} {v:,.2f}", "y": v, "kind": "loss" if key != "target" else "gain"})
    return {"price": price_series(window), "trades": trades, "overlays": overlays, "panels": panels, "levels": levels,
            "benchmark_return_pct": _bench_return(bench, m["entry_date"]) if bench is not None and m["entry_date"] else None}


def _bench_return(bench, entry_date):
    i = int(bench.index.normalize().searchsorted(pd.Timestamp(entry_date)))
    if i >= len(bench):
        return None
    return round((float(bench["Close"].iloc[-1]) / float(bench["Close"].iloc[i]) - 1) * 100, 2)


def journal():
    out = []
    for m in database.monitor_list(("closed", "archived"), full=False):
        j = m.get("closed") or {}
        se = j.get("strategy_exit") or {}
        out.append({"id": m["id"], "name": m["name"], "instrument": m["instrument"], "kind": m["kind"], "kind_label": KINDS.get(m["kind"]), "direction": m["direction"], "status": m["status"],
                    "entry_date": m["entry_date"], "entry_price": j.get("entry_price") or position_state(m)["avg_entry_price"] or m["entry_price"], "exit_date": j.get("exit_date"), "exit_price": j.get("exit_price"), "quantity": j.get("quantity"),
                    "realized_pnl": j.get("realized_pnl"), "realized_return_pct": j.get("realized_return_pct"), "days_held": j.get("days_held"), "reason": j.get("reason"),
                    "followed_signal": j.get("followed_signal"), "strategy_exit_date": se.get("date"), "strategy_exit_price": se.get("price"), "strategy_exit_reason": se.get("reason"),
                    "strategy_return_pct": se.get("return_pct"), "difference_pct": round(j["realized_return_pct"] - se["return_pct"], 2) if se.get("return_pct") is not None and j.get("realized_return_pct") is not None else None,
                    "costs": j.get("costs"), "notes": j.get("notes")})
    return out


# ------------------------------------------------------------------ background refresh (only while the server runs)
def _due(prefs, now):
    """Every `refresh_minutes` while the Indian market is open, once after the daily close (16:00 IST), otherwise never."""
    last = prefs.get("last_refresh_at")
    last = datetime.fromisoformat(last) if last else None
    if last and (now - last).total_seconds() < prefs["refresh_minutes"] * 60:
        return False
    if market_calendar.session_state("RELIANCE.NS", now)["state"] == "open":
        return True
    final = now.replace(hour=16, minute=0, second=0, microsecond=0)
    if market_calendar.is_trading_day("IN", now.date()) and now >= final:
        return last is None or last < final
    return last is None


def _loop():
    while True:
        time.sleep(30)
        try:
            prefs = preferences()
            if prefs["server_refresh"] and database.monitor_list(("active",)) and _due(prefs, market_calendar.now_ist()):
                refresh()
        except Exception as exc:          # keep the scheduler alive whatever happens
            log.warning("Scheduled monitor refresh failed: %s", exc)


def start_scheduler():
    """Background evaluation while the server process runs (off unless switched on in Preferences).
    It cannot run while the server is stopped or asleep (for example on a free host that sleeps)."""
    if _sched["thread"] is None or not _sched["thread"].is_alive():
        _sched["thread"] = threading.Thread(target=_loop, name="monitor-scheduler", daemon=True)
        _sched["thread"].start()
