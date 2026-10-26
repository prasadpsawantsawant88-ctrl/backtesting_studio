"""Historical OHLCV loading with local caching. Never substitutes a different instrument.

Providers:
  yfinance        Yahoo Finance (convenient research source, not an execution-grade feed)
  csv             your own file at data/manual_csv/<SYMBOL>.csv (columns: Date,Open,High,Low,Close[,Volume])
  synthetic_demo  random-walk data for testing the interface ONLY. Always labelled as synthetic.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
MANUAL_DIR = ROOT / "data" / "manual_csv"
CACHE_DIR.mkdir(exist_ok=True)
MANUAL_DIR.mkdir(parents=True, exist_ok=True)

COLS = ["Open", "High", "Low", "Close", "Volume"]
INTERVALS = {"1d", "1wk", "1h", "15m", "5m", "1m"}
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
    if interval not in ("1d", "1wk"):
        raise DataError("synthetic_demo supports daily/weekly data only.")
    idx = pd.bdate_range(start or "2015-01-01", end or datetime.now().date().isoformat(), freq="B" if interval == "1d" else "W-FRI")
    rng = np.random.default_rng(sum(map(ord, symbol)))
    ret = rng.normal(0.0003, 0.015, len(idx))
    close = 1000 * np.exp(np.cumsum(ret))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.003, len(idx)))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.004, len(idx))))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.004, len(idx))))
    vol = rng.integers(100_000, 2_000_000, len(idx)).astype(float)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx)


def _yfinance(symbol, start, end, interval, adjusted):
    try:
        import yfinance as yf
    except ImportError as exc:
        raise DataError("yfinance is not installed: pip install yfinance") from exc
    last_err = None
    for _ in range(2):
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

    if provider != "synthetic_demo" and cache_csv.exists() and cache_meta.exists() and not refresh:
        df = pd.read_csv(cache_csv, index_col=0, parse_dates=True)
        meta = json.loads(cache_meta.read_text())
        meta["from_cache"] = True
        return df, meta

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
        df, cleaning = normalize_ohlcv(_yfinance(symbol, start, end, interval, adjusted))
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
    if provider != "synthetic_demo":
        df.to_csv(cache_csv, index_label="Date")
        cache_meta.write_text(json.dumps(meta))
    return df, meta
