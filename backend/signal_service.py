"""'Can this strategy be applied today?' for every strategy of a batch.

Loads fresh prices up to now, takes the last COMPLETED bar, and checks each strategy's entry rules on it with the same
compiled rules the backtest used. A signal on that bar means: if you held no position, the strategy would place its
order at the NEXT bar's open. Nothing here knows about positions you may already hold, and nothing is traded.
"""
from datetime import datetime

import pandas as pd

from . import database, job_manager, market_calendar
from .backtest_engine import clean_bt_ohlc
from .data_provider import DataError, INTRADAY, MINUTES, YAHOO_LOOKBACK_DAYS, WARMUP_DAYS, load_history
from .strategy_compiler import match_dates, Compiler, evaluate
from .trade_explainer import _explain_group, _joined


def _drop_unfinished(history, interval, include_today):
    """Remove the last bar if it is still forming. Returns (history, note or None)."""
    if history.empty:
        return history, None
    last, now = history.index[-1], pd.Timestamp.now(tz=history.index.tz) if history.index.tz else pd.Timestamp.now()
    today = now.normalize()
    if interval in INTRADAY:
        unfinished = last + pd.Timedelta(minutes=MINUTES[interval]) > now
    elif interval == "1d":      # today's bar counts once it is final (16:00 IST), not only from tomorrow
        unfinished = not include_today and not market_calendar.bar_is_complete("NSE.NS", "1d", last)
    elif interval == "1wk":
        unfinished = now < last.normalize() + pd.Timedelta(days=7) and now.weekday() < 5 and not include_today
    else:
        unfinished = (last.year, last.month) == (now.year, now.month) and not include_today
    if unfinished:
        return history.iloc[:-1], f"The latest bar ({str(last)[:16].replace(' 00:00', '')}) is still forming, so it was left out; signals use the bar before it."
    return history, None


def scan_rows(history, benchmark, entries):
    """Check the long-entry (and short-entry) rules of every strategy on the last bar of `history`.
    entries = [{name, section, id, strategy (validated dict)}]. Returns rows, signals first. Used by the batch panel and the Top 100 run."""
    g = len(history) - 1
    close = float(history["Close"].iloc[g])
    comp = Compiler(history, benchmark)          # one compiler for all strategies, so shared indicators are computed once
    rows = []
    for e in entries:
        s = e["strategy"]
        row = {"name": e["name"], "section": e.get("section"), "id": e.get("id"), "signal": "none", "items": [], "summary": "", "stop": None, "target": None}
        try:
            sides = [("long", s["entry_rules"])] + ([("short", s.get("short_entry_rules"))] if s["mode"] == "long_short" and s.get("short_entry_rules") else [])
            risk = s["risk"]
            for side, group in sides:
                node = comp.group(group)
                hit = evaluate(node, g, None)
                items = _explain_group(comp, group, g, None)
                if hit or side == "long":
                    row["items"] = [{"text": i["text"], "values": i["values"], "met": i["met"], "worked": i["worked"] if hit else []} for i in items]
                if hit:
                    row.update(match_dates(node, history.index, g))
                    sgn = 1 if side == "long" else -1
                    row.update(signal=side, summary=f"Entry rules are true on the {str(history.index[g])[:10]} close: {_joined(items)}.")
                    if risk.get("stop_loss_pct"):
                        row["stop"] = round(close * (1 - sgn * risk["stop_loss_pct"] / 100), 2)
                    if risk.get("take_profit_pct"):
                        row["target"] = round(close * (1 + sgn * risk["take_profit_pct"] / 100), 2)
                    break
            if row["signal"] == "none":
                met = sum(i["met"] for i in row["items"])
                row["summary"] = f"{met} of {len(row['items'])} entry conditions are true." if row["items"] else "No entry conditions."
        except Exception as exc:      # one broken strategy must not hide the others
            row.update(signal="error", summary=str(exc)[:200])
        rows.append(row)
    order = {"long": 0, "short": 1, "none": 2, "error": 3}
    rows.sort(key=lambda r: (order[r["signal"]], -(sum(i["met"] for i in r["items"]) / max(len(r["items"]), 1)), r["name"]))
    return rows


def scan(batch_id, include_today=False):
    batch = job_manager.batch_status(batch_id)
    if not batch:
        raise KeyError("Batch not found.")
    if batch.get("synthetic") or (batch.get("data") or {}).get("provider") == "synthetic_demo":
        raise ValueError("Today's signals need real prices. This batch used the synthetic demo provider, whose prices are random.")
    items = [it for it in batch["items"] if it["status"] == "done" and it.get("id")]
    if not items:
        raise ValueError("No strategy in this batch finished, so there is nothing to check.")
    strategies = []
    for it in items:
        rec = database.get_backtest(it["id"])
        if rec and rec.get("result"):
            strategies.append((it, rec["result"]["strategy"]))
    s0 = strategies[0][1]
    interval, provider = s0["timeframe"], (batch.get("data") or {}).get("provider", "yfinance")
    adjusted = (batch.get("data") or {}).get("adjusted", True)
    today = pd.Timestamp.now().normalize()
    days = YAHOO_LOOKBACK_DAYS.get(interval) or WARMUP_DAYS.get(interval, 730)
    start = (today - pd.Timedelta(days=days - 1 if interval in YAHOO_LOOKBACK_DAYS else days)).date().isoformat()
    raw, meta = load_history(s0["instrument"], start, None, interval, provider, adjusted, True)      # refresh: never serve yesterday's cache
    history, note = _drop_unfinished(clean_bt_ohlc(raw), interval, include_today)
    benchmark = None
    if any(s.get("benchmark") for _, s in strategies):
        braw, _ = load_history(s0["benchmark"], start, None, interval, provider, adjusted, True)
        benchmark = clean_bt_ohlc(braw)
    if len(history) < 30:
        raise DataError(f"Only {len(history)} bars are available, too few to evaluate indicators.")
    rows = scan_rows(history, benchmark, [{"name": it["name"], "section": it.get("section"), "id": it["id"], "strategy": st} for it, st in strategies])
    g = len(history) - 1
    close = float(history["Close"].iloc[g])
    return {"batch_id": batch_id, "instrument": s0["instrument"], "interval": interval, "bar_date": str(history.index[g])[:16].replace(" 00:00", ""), "last_close": round(close, 2),
            "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "note": note, "provider": meta.get("provider"), "n_long": sum(r["signal"] == "long" for r in rows),
            "n_short": sum(r["signal"] == "short" for r in rows), "n_strategies": len(rows), "rows": rows,
            "disclaimer": "Research output, not advice. A signal means the rules are true on the last completed bar, so the strategy would order at the next open. Positions you already hold are not considered, and fills can differ from the last close."}
