"""Indian market hours, trading holidays and data freshness, all in IST.

NSE and BSE equities trade 09:15 to 15:30 IST, Monday to Friday, except the holidays in data/market_holidays.json.
Yahoo Finance prices are delayed during the session and its daily bar is only final some time after the close,
so nothing here ever calls data "live": a bar is either completed (safe for confirmed signals) or still forming.
For symbols outside India the exchange calendar is unknown, and the app says so instead of guessing.
"""
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
HOLIDAYS_PATH = ROOT / "data" / "market_holidays.json"
IST = ZoneInfo("Asia/Kolkata")
OPEN, CLOSE = time(9, 15), time(15, 30)
FINAL_AFTER = time(16, 0)            # treat today's daily bar as final only from 16:00 IST (Yahoo settles it after the close)
INTRADAY_MIN = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
INDIAN_INDICES = {"^NSEI", "^NSEBANK", "^BSESN", "^CNXIT", "^CNXAUTO", "^CNXFMCG", "^CNXPHARMA", "^CNXMETAL", "^CNXENERGY", "^INDIAVIX", "^CRSLDX"}
_cache = {}


def now_ist():
    """Current IST wall-clock time without tzinfo (prices are stored in exchange-local wall-clock time). Patched in tests."""
    return datetime.now(IST).replace(tzinfo=None)


def market_for(symbol):
    """'IN' for NSE/BSE symbols and Indian indices; None when the exchange calendar is unknown."""
    s = (symbol or "").upper()
    if s.endswith(".NS") or s.endswith(".BO") or s in INDIAN_INDICES or s.startswith("^NSE") or s.startswith("^CNX"):
        return "IN"
    return None


def exchange_for(symbol):
    s = (symbol or "").upper()
    return "NSE" if s.endswith(".NS") or s.startswith("^NSE") or s.startswith("^CNX") or s == "^NSEI" else "BSE" if s.endswith(".BO") or s == "^BSESN" else ""


def _holidays(market):
    if market not in _cache:
        try:
            raw = json.loads(HOLIDAYS_PATH.read_text())
            _cache[market] = {y: {date.fromisoformat(d) for d in ds} for y, ds in (raw.get(market) or {}).items()}
        except (OSError, ValueError):
            _cache[market] = {}
    return _cache[market]


def holidays_known(market, year):
    return market is not None and str(year) in _holidays(market)


def is_trading_day(market, d):
    if d.weekday() >= 5:
        return False
    return d not in _holidays(market).get(str(d.year), set()) if market else True


def previous_trading_day(market, d):
    d -= timedelta(days=1)
    while not is_trading_day(market, d):
        d -= timedelta(days=1)
    return d


def last_completed_session(market, now=None):
    """The most recent trading day whose daily bar should be final by now."""
    now = now or now_ist()
    today = now.date()
    if is_trading_day(market, today) and now.time() >= FINAL_AFTER:
        return today
    return previous_trading_day(market, today)


def sessions_between(market, after, upto):
    """Trading days d with after < d <= upto."""
    n, d = 0, after + timedelta(days=1)
    while d <= upto:
        n += is_trading_day(market, d)
        d += timedelta(days=1)
    return n


def session_state(symbol, now=None):
    """Is the exchange open right now? Never claims live data: Yahoo quotes are delayed."""
    market, now = market_for(symbol), now or now_ist()
    out = {"market": market, "exchange": exchange_for(symbol), "now_ist": now.isoformat(timespec="minutes"), "timezone": "IST (UTC+05:30)" if market else None,
           "holidays_known": holidays_known(market, now.year)}
    if market is None:
        return {**out, "state": "unknown", "label": "Exchange hours unknown for this symbol"}
    today = now.date()
    if not is_trading_day(market, today):
        why = "weekend" if today.weekday() >= 5 else "trading holiday"
        return {**out, "state": "closed", "label": f"Market closed ({why})", "next_open": f"{_next_open(market, today)} 09:15 IST"}
    if now.time() < OPEN:
        return {**out, "state": "pre_open", "label": "Market opens at 09:15 IST", "next_open": f"{today} 09:15 IST"}
    if now.time() < CLOSE:
        return {**out, "state": "open", "label": "Market open (prices are delayed, not live)", "closes_at": f"{today} 15:30 IST"}
    return {**out, "state": "closed", "label": "Market closed for the day" + ("" if now.time() >= FINAL_AFTER else " (today's bar is being finalised)"),
            "next_open": f"{_next_open(market, today)} 09:15 IST"}


def _next_open(market, d):
    d += timedelta(days=1)
    while not is_trading_day(market, d):
        d += timedelta(days=1)
    return d


def bar_is_complete(symbol, interval, bar_ts, now=None):
    """True once the bar can no longer change. A daily bar of today is complete only after the close (16:00 IST)."""
    now, ts = now or now_ist(), pd.Timestamp(bar_ts).to_pydatetime().replace(tzinfo=None)
    market = market_for(symbol)
    if interval in INTRADAY_MIN:
        return ts + timedelta(minutes=INTRADAY_MIN[interval]) <= now
    if interval == "1d":
        if ts.date() < now.date():
            return True
        return market is not None and ts.date() == now.date() and now.time() >= FINAL_AFTER
    if interval == "1wk":
        return now.date() >= ts.date() + timedelta(days=7)
    first_next = (pd.Timestamp(ts.date()) + pd.offsets.MonthBegin(1)).date()
    return now.date() >= first_next


def freshness(symbol, interval, last_completed_ts, now=None):
    """How far behind the latest completed bar is. 'stale' data must never produce HOLD or EXIT."""
    now = now or now_ist()
    market = market_for(symbol)
    if last_completed_ts is None:
        return {"state": "stale", "sessions_behind": None, "note": "No completed bar is available."}
    last = pd.Timestamp(last_completed_ts).to_pydatetime().replace(tzinfo=None)
    if interval == "1d":
        expected = last_completed_session(market, now)
        behind = sessions_between(market, last.date(), expected) if last.date() < expected else 0
        state = "fresh" if behind == 0 else "delayed" if behind == 1 else "stale"
        note = {0: "Up to date with the last completed session.", 1: f"One session behind (expected a bar for {expected}). Yahoo sometimes publishes the daily bar late."}.get(
            behind, f"{behind} sessions behind (expected a bar for {expected}). Signals are not computed on stale data.")
        if market and not holidays_known(market, now.year):
            note += f" The {now.year} holiday list is not loaded, so holidays may be counted as missing sessions."
        return {"state": state, "sessions_behind": behind, "expected": str(expected), "note": note}
    if interval in INTRADAY_MIN:
        gap = (now - last).total_seconds() / 60
        mins = INTRADAY_MIN[interval]
        in_session = market is None or (is_trading_day(market, now.date()) and OPEN <= now.time() < CLOSE)
        if not in_session:
            exp_day = last_completed_session(market, now) if market else now.date()
            ok = last.date() >= exp_day or (market and last.date() >= previous_trading_day(market, now.date()) and now.time() < FINAL_AFTER)
            return {"state": "fresh" if ok else "stale", "sessions_behind": None, "note": "Market closed; the last bar of the latest session is the newest data." if ok else "The last session's bars are missing."}
        state = "fresh" if gap <= 2 * mins + 20 else "delayed" if gap <= 6 * mins + 30 else "stale"
        return {"state": state, "sessions_behind": None, "note": f"Latest completed bar is {gap:.0f} minutes old (Yahoo intraday data is delayed about 15 minutes)."}
    limit = 14 if interval == "1wk" else 62
    age = (now.date() - last.date()).days
    return {"state": "fresh" if age <= limit else "stale", "sessions_behind": None, "note": f"Latest completed {'week' if interval == '1wk' else 'month'} starts {last.date()} ({age} days ago)."}
