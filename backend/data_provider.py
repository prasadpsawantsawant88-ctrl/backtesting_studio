"""Historical OHLCV loading with local caching. Never substitutes a different instrument.

Providers:
  yfinance        Yahoo Finance (convenient research source, not an execution-grade feed)
  csv             your own file at data/manual_csv/<SYMBOL>.csv (columns: Date,Open,High,Low,Close[,Volume])
  synthetic_demo  random-walk data for testing the interface ONLY. Always labelled as synthetic.
"""
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import market_calendar

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
MANUAL_DIR = ROOT / "data" / "manual_csv"
CACHE_DIR.mkdir(exist_ok=True)
MANUAL_DIR.mkdir(parents=True, exist_ok=True)

COLS = ["Open", "High", "Low", "Close", "Volume"]
INTERVALS = {"1mo", "1wk", "1d", "1h", "30m", "15m", "5m", "1m"}
INTRADAY = {"1h", "30m", "15m", "5m", "1m"}
MINUTES = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
YAHOO_LOOKBACK_DAYS = {"1m": 7, "5m": 60, "15m": 60, "30m": 60, "1h": 730}      # how far back Yahoo serves each bar size
WARMUP_DAYS = {"1d": 730, "1wk": 730, "1mo": 3650}                               # extra history fetched only to warm indicators up


def warmup_start(start, interval):
    """Date to fetch from so indicators are warm when the reported window starts (intraday: none, Yahoo limits history)."""
    days = WARMUP_DAYS.get(interval)
    return (pd.Timestamp(start) - pd.Timedelta(days=days)).date().isoformat() if start and days else start
PROVIDERS = {"yfinance", "csv", "synthetic_demo"}


class DataError(RuntimeError):
    """Raised with an actionable message when data cannot be loaded."""


def _safe(symbol):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", symbol.replace("^", "INDEX_"))


def normalize_ohlcv(frame):
    """Flatten provider columns, sort, drop duplicate timestamps; return (clean, stats_removed)."""
    if frame is None or len(frame) == 0:
        return pd.DataFrame(columns=COLS), {"duplicates_removed": 0, "invalid_rows_removed": 0}
    out = frame.copy()
    if isinstance(out.columns, pd.MultiIndex):
        known = {"Open", "High", "Low", "Close", "Adj Close", "Volume"}
        out.columns = [next((str(p) for p in reversed(list(c)) if str(p) in known), str(c[-1])) for c in out.columns]
    out = out.loc[:, ~pd.Index(out.columns).duplicated(keep="first")]
    lower = {str(c).strip().lower(): c for c in out.columns}
    rename = {lower[c.lower()]: c for c in COLS if c.lower() in lower}
    out = out.rename(columns=rename)
    for c in ["Open", "High", "Low", "Close"]:
        if c not in out.columns:
            raise DataError(f"Data is missing required column '{c}'.")
    if "Volume" not in out.columns:
        out["Volume"] = np.nan
    out.index = pd.to_datetime(out.index, errors="coerce")
    if getattr(out.index, "tz", None) is not None:
        out.index = out.index.tz_localize(None)   # keep exchange-local wall-clock time
    out = out.loc[~out.index.isna(), COLS].apply(pd.to_numeric, errors="coerce")
    dups = int(out.index.duplicated(keep="last").sum())
    out = out[~out.index.duplicated(keep="last")].sort_index()
    before = len(out)
    out = out.dropna(subset=["Open", "High", "Low", "Close"])
    return out, {"duplicates_removed": dups, "invalid_rows_removed": before - len(out)}


def _synthetic(symbol, start, end, interval):
    if interval in INTRADAY:       # NSE-style session: 09:15 to 15:30, weekdays
        days = pd.bdate_range(start or "2015-01-01", end or datetime.now().date().isoformat())
        step = MINUTES[interval]
        offsets = pd.timedelta_range("9h15min", "15h29min", freq=f"{step}min")
        if len(days) * len(offsets) > 400_000:
            raise DataError("synthetic_demo intraday would be too large; choose a shorter date range or a larger bar size.")
        idx = pd.DatetimeIndex([d + o for d in days for o in offsets])
    else:
        idx = pd.bdate_range(start or "2015-01-01", end or datetime.now().date().isoformat(), freq={"1d": "B", "1wk": "W-FRI", "1mo": "BME"}[interval])
    rng = np.random.default_rng(sum(map(ord, symbol)))
    scale = {"1m": 0.0008, "5m": 0.0018, "15m": 0.003, "30m": 0.004, "1h": 0.0055, "1d": 0.015, "1wk": 0.033, "1mo": 0.07}[interval]
    ret = rng.normal(0.0003 * scale / 0.015, scale, len(idx))
    close = 1000 * np.exp(np.cumsum(ret))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.003, len(idx)))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.004, len(idx))))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.004, len(idx))))
    vol = rng.integers(100_000, 2_000_000, len(idx)).astype(float)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx)


MIN_GAP_S, RETRY_WAITS = 0.6, (2.0, 6.0)        # spacing between Yahoo calls, and pauses before retrying
_rate_lock, _last_call = threading.Lock(), [0.0]


def _space_requests():
    with _rate_lock:
        wait = MIN_GAP_S - (time.monotonic() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.monotonic()


def cache_is_current(meta, symbol, end, interval, now=None):
    """A cached download may be reused only while it cannot be missing a bar the caller asked for."""
    now = now or market_calendar.now_ist()
    try:
        got = pd.Timestamp(meta["retrieved_at"]).tz_convert(market_calendar.IST).tz_localize(None).to_pydatetime()
    except (KeyError, TypeError, ValueError):
        return False
    if end and pd.Timestamp(end).date() <= got.date():                 # `end` is exclusive: every bar asked for was already final
        return True
    if interval in INTRADAY:
        return now - got < timedelta(minutes=15)
    last = market_calendar.last_completed_session(market_calendar.market_for(symbol), now)
    return got >= datetime.combine(last, market_calendar.FINAL_AFTER)  # downloaded after the latest session was final


def _yfinance(symbol, start, end, interval, adjusted):
    try:
        import yfinance as yf
    except ImportError as exc:
        raise DataError("yfinance is not installed: pip install yfinance") from exc
    limit = YAHOO_LOOKBACK_DAYS.get(interval)
    if limit and start and (pd.Timestamp.now().normalize() - pd.Timestamp(start)).days > limit:
        raise DataError(f"Yahoo Finance only provides {interval} bars for the last {limit} days, so a start date of {start} is too early. "
                        f"Pick a start date after {(pd.Timestamp.now().normalize() - pd.Timedelta(days=limit - 1)).date()}, use a larger bar size, or load your own CSV.")
    last_err = None
    for attempt in range(len(RETRY_WAITS) + 1):
        if attempt:       # back off; wait much longer when Yahoo says we are asking too often
            limited = any(w in str(last_err).lower() for w in ("rate", "429", "too many"))
            time.sleep(RETRY_WAITS[attempt - 1] * (8 if limited else 1))
        _space_requests()
        try:
            raw = yf.download(symbol, start=start, end=end, interval=interval, auto_adjust=adjusted,
                              actions=False, progress=False, threads=False)
            if raw is not None and len(raw):
                return raw
            raw = yf.Ticker(symbol).history(start=start, end=end, interval=interval, auto_adjust=adjusted, actions=False)
            if raw is not None and len(raw):
                return raw
        except Exception as exc:  # network / provider errors
            last_err = exc
    msg = f"Yahoo Finance returned no data for '{symbol}' ({interval}, {start} to {end})."
    if last_err:
        msg += f" Last error: {last_err}."
    msg += " Check the symbol (e.g. TCS.NS, ^NSEI), the date range (intraday history is limited to recent days), or use a manual CSV."
    raise DataError(msg)


def load_history(symbol, start=None, end=None, interval="1d", provider="yfinance", adjusted=True, refresh=False):
    """Return (df, meta). meta records source, retrieval time and policy so a run is reproducible."""
    if not symbol:
        raise DataError("No instrument selected.")
    if interval not in INTERVALS:
        raise DataError(f"Unsupported interval '{interval}'. Supported: {sorted(INTERVALS)}.")
    if provider not in PROVIDERS:
        raise DataError(f"Unknown data provider '{provider}'. Supported: {sorted(PROVIDERS)}.")

    key = f"{provider}_{_safe(symbol)}_{interval}_{start or 'min'}_{end or 'max'}_{'adj' if adjusted else 'raw'}"
    cache_csv, cache_meta = CACHE_DIR / f"{key}.csv", CACHE_DIR / f"{key}.json"
    cleaning = {"duplicates_removed": 0, "invalid_rows_removed": 0}

    cached = None
    if provider == "yfinance" and cache_csv.exists() and cache_meta.exists():     # a manual CSV is always re-read
        df = pd.read_csv(cache_csv, index_col=0, parse_dates=True)
        meta = json.loads(cache_meta.read_text())
        meta["from_cache"] = True
        if not refresh and cache_is_current(meta, symbol, end, interval):
            return df, meta
        cached = (df, meta)

    if provider == "csv":
        path = MANUAL_DIR / f"{_safe(symbol)}.csv"
        if not path.exists():
            raise DataError(f"No manual CSV at {path}. Create it with columns Date,Open,High,Low,Close[,Volume].")
        raw = pd.read_csv(path)
        date_col = next((c for c in raw.columns if str(c).strip().lower() in {"date", "datetime", "timestamp"}), raw.columns[0])
        raw = raw.set_index(pd.to_datetime(raw[date_col], errors="coerce")).drop(columns=[date_col])
        df, cleaning = normalize_ohlcv(raw)
        if start:
            df = df.loc[df.index >= pd.Timestamp(start)]
        if end:
            df = df.loc[df.index < pd.Timestamp(end)]
    elif provider == "yfinance":
        try:
            df, cleaning = normalize_ohlcv(_yfinance(symbol, start, end, interval, adjusted))
        except DataError as exc:
            if cached is None or refresh:              # an explicit refresh must not quietly return old prices
                raise
            df, meta = cached
            meta["stale_warning"] = f"The download failed, so prices saved on {meta.get('retrieved_at', '?')[:10]} were used. {str(exc)[:160]}"
            return df, meta
    else:
        df, cleaning = normalize_ohlcv(_synthetic(symbol, start, end, interval))

    if df.empty:
        raise DataError(f"No usable rows for '{symbol}' in the requested range.")

    meta = {
        "symbol": symbol, "provider": provider, "interval": interval, "requested_start": start, "requested_end": end,
        "price_convention": "adjusted for splits/dividends" if adjusted and provider == "yfinance" else "as supplied",
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "synthetic": provider == "synthetic_demo", "from_cache": False, "cleaning": cleaning,
    }
    if provider == "yfinance":
        df.to_csv(cache_csv, index_label="Date")
        cache_meta.write_text(json.dumps(meta))
    return df, meta
