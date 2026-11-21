"""The Top 100 companies: NSE's Nifty 100 index, i.e. the 100 largest Nifty 500 companies by free-float market cap.

The list is NSE's own constituent file, stored unchanged at data/universes/nifty100.csv. It is re-read whenever the
file changes, so replacing the file (or pressing "Refresh list" in the app, which downloads NSE's current file)
updates the companies everywhere at once. Nothing else in the app keeps its own copy of the list.
"""
import csv
import io
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNIVERSE_PATH = ROOT / "data" / "universes" / "nifty100.csv"
SOURCE_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv"
NAME = "Nifty 100"
COLUMNS = ["Company Name", "Industry", "Symbol", "Series", "ISIN Code"]
MIN_ROWS, MAX_ROWS = 90, 110                 # a refreshed file outside this range is rejected, not used
_SYMBOL = re.compile(r"^[A-Z0-9&-]{1,20}$")
_cache = {"mtime": None, "path": None, "rows": []}


def yahoo_symbol(nse_symbol):
    """NSE symbol -> the Yahoo Finance symbol the data provider expects (RELIANCE -> RELIANCE.NS)."""
    return f"{nse_symbol}.NS"


def parse(text):
    """NSE constituent CSV -> [{seq, symbol, nse_symbol, name, industry, isin}] in file order. Raises ValueError if the file is not NSE's format."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise ValueError(f"The constituent file is missing column(s) {missing}; expected NSE's format {COLUMNS}.")
    rows, seen = [], set()
    for raw in reader:
        r = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
        sym = r["Symbol"].upper()
        if not sym:
            continue
        if not _SYMBOL.match(sym):
            raise ValueError(f"Unexpected symbol '{sym}' in the constituent file.")
        if sym in seen:
            continue
        seen.add(sym)
        rows.append({"seq": len(rows) + 1, "symbol": yahoo_symbol(sym), "nse_symbol": sym, "name": r["Company Name"],
                     "industry": r["Industry"], "isin": r["ISIN Code"]})
    return rows


def load():
    """The current list. Cached until the file changes on disk."""
    path = UNIVERSE_PATH
    if not path.exists():
        raise FileNotFoundError(f"No constituent file at {path}. Use 'Refresh list' to download NSE's current {NAME} list.")
    mtime = path.stat().st_mtime
    if _cache["mtime"] != mtime or _cache["path"] != path:
        _cache.update(mtime=mtime, path=path, rows=parse(path.read_text(encoding="utf-8")))
    return [dict(r) for r in _cache["rows"]]


def info():
    path = UNIVERSE_PATH
    exists = path.exists()
    return {"name": NAME, "source_url": SOURCE_URL, "file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
            "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds") if exists else None,
            "count": len(load()) if exists else 0,
            "note": f"NSE's {NAME}: the 100 largest companies of the Nifty 500 by free-float market capitalisation. NSE reviews it every March and September."}


def _download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh) BacktestingStudio/0.1", "Accept": "text/csv,*/*"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read(1_000_001)
    if len(body) > 1_000_000:
        raise ValueError("The downloaded file is unexpectedly large; not used.")
    return body.decode("utf-8", errors="replace")


def refresh(fetch=None):
    """Download NSE's current list and replace the stored file, but only if it parses and has a sensible size.
    Returns which companies joined and left. `fetch(url) -> text` can be swapped in tests."""
    try:
        text = (fetch or _download)(SOURCE_URL)
    except Exception as exc:
        raise ValueError(f"Could not download the {NAME} list from NSE ({type(exc).__name__}: {exc}). The stored list is unchanged.") from exc
    rows = parse(text)
    if not MIN_ROWS <= len(rows) <= MAX_ROWS:
        raise ValueError(f"The downloaded list has {len(rows)} companies, expected about 100. The stored list is unchanged.")
    old = {r["symbol"] for r in load()} if UNIVERSE_PATH.exists() else set()
    new = {r["symbol"] for r in rows}
    UNIVERSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = UNIVERSE_PATH.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, UNIVERSE_PATH)                 # atomic: readers see either the old file or the new one
    return {"count": len(rows), "added": sorted(new - old), "removed": sorted(old - new), **{k: v for k, v in info().items() if k != "count"}}
