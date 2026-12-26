"""Prices for monitoring: one cached file per symbol and bar size, topped up with only the newest bars.

A refresh downloads from about a week before the last cached bar, so the bar that was still forming is replaced
and late revisions are picked up. If the overlapping closes no longer match (a dividend or split changed the
adjusted history), the whole history is downloaded again, so adjusted prices stay consistent with the provider.
Calls to Yahoo Finance are spaced out and retried; when a download fails, the cached prices are returned with
the error, and the freshness check then decides whether a signal can still be computed.
"""
import json
import threading
import time
from pathlib import Path

import pandas as pd

from . import data_provider
from .backtest_engine import clean_bt_ohlc
from .data_provider import DataError, YAHOO_LOOKBACK_DAYS, normalize_ohlcv

CACHE = data_provider.CACHE_DIR / "monitor"
MIN_GAP_S = 0.6               # space Yahoo calls out (rate limit)
OVERLAP_DAYS = 7
REVISION_TOL = 0.002          # 0.2% difference on an overlapping close = the adjusted history changed
_lock = threading.Lock()
_last_call = [0.0]


def _paths(symbol, interval, adjusted):
    stem = f"{data_provider._safe(symbol)}_{interval}_{'adj' if adjusted else 'raw'}"
    return CACHE / f"{stem}.csv", CACHE / f"{stem}.json"


def _download(symbol, start, interval, adjusted):
    with _lock:
        wait = MIN_GAP_S - (time.monotonic() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        try:
            raw = data_provider._yfinance(symbol, start, None, interval, adjusted)      # retries twice inside
        except DataError:
            time.sleep(2.0)                                                        # one more try after a pause
            raw = data_provider._yfinance(symbol, start, None, interval, adjusted)
        finally:
            _last_call[0] = time.monotonic()
    df, _ = normalize_ohlcv(raw)
    if df.empty:
        raise DataError(f"No usable rows for '{symbol}'.")
    return df


def _clip_start(start, interval):
    limit = YAHOO_LOOKBACK_DAYS.get(interval)
    if limit:
        earliest = (pd.Timestamp.now().normalize() - pd.Timedelta(days=limit - 1)).date().isoformat()
        return max(start, earliest)
    return start


def history(symbol, interval, start, provider="yfinance", adjusted=True, force_full=False):
    """-> (cleaned OHLCV from `start` to now, meta). Never raises for a download failure if cached prices exist."""
    if provider != "yfinance":            # csv and synthetic_demo: read through the normal provider (no network)
        raw, meta = data_provider.load_history(symbol, start, None, interval, provider, adjusted, True)
        return clean_bt_ohlc(raw), {**meta, "mode": "provider"}
    start = _clip_start(start, interval)
    CACHE.mkdir(parents=True, exist_ok=True)
    csv, meta_path = _paths(symbol, interval, adjusted)
    cached, meta = None, {}
    if csv.exists() and meta_path.exists() and not force_full:
        try:
            cached = pd.read_csv(csv, index_col=0, parse_dates=True)
            meta = json.loads(meta_path.read_text())
        except (OSError, ValueError):
            cached = None
    mode, error = "incremental", None
    try:
        if cached is None or cached.empty or meta.get("requested_start", "9999") > start:
            df, mode = _download(symbol, start, interval, adjusted), "full"
        else:
            since = (cached.index[-1] - pd.Timedelta(days=OVERLAP_DAYS)).date().isoformat()
            new = _download(symbol, _clip_start(since, interval), interval, adjusted)
            common = cached.index[:-1].intersection(new.index)               # the last cached bar may have been forming
            if len(common):
                a, b = cached.loc[common, "Close"].astype(float), new.loc[common, "Close"].astype(float)
                if ((a - b).abs() / b).max() > REVISION_TOL:
                    df, mode = _download(symbol, start, interval, adjusted), "full (adjusted history changed)"
                else:
                    df = pd.concat([cached[cached.index < new.index[0]], new])
            else:
                df, mode = _download(symbol, start, interval, adjusted), "full (no overlap)"
        df = df[~df.index.duplicated(keep="last")].sort_index()
        df.to_csv(csv, index_label="Date")
        meta = {"symbol": symbol, "interval": interval, "adjusted": adjusted, "provider": "yfinance", "requested_start": min(start, meta.get("requested_start", start)),
                "retrieved_at": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "rows": len(df)}
        meta_path.write_text(json.dumps(meta))
    except DataError as exc:
        if cached is None or cached.empty:
            raise
        df, mode, error = cached, "cached (download failed)", str(exc)
    out = clean_bt_ohlc(df.loc[df.index >= pd.Timestamp(start)] if len(df.loc[df.index >= pd.Timestamp(start)]) else df)
    return out, {**meta, "mode": mode, "error": error, "price_convention": "adjusted for splits/dividends" if adjusted else "as supplied",
                 "delay_note": "Yahoo Finance data: delayed during the session, final after the close. Not a live feed."}
