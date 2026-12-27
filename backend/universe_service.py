"""The Top 100 companies of the Nifty 500, by market capitalisation.

Live path: NSE's Nifty 500 constituent list, then each company's market cap from Yahoo, ranked, top 100 kept, cached for a week.
Fallback: the editable file data/universe_top100.json (used when offline or when too few market caps could be read).
The selection is always taken from ONE place (top100()), and every run stores the snapshot it used.
"""
import csv
import io
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLED = ROOT / "data" / "universe_top100.json"
CACHE = ROOT / "cache" / "universe_top100.json"
NIFTY500_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
MAX_AGE_DAYS = 7
N = 100
_status = {"state": "idle", "message": "", "done": 0, "total": 0}


def status():
    return dict(_status)


def _bundled():
    d = json.loads(BUNDLED.read_text())
    return {"as_of": d.get("as_of"), "source": "bundled", "count": len(d["companies"][:N]), "companies": [{**c, "market_cap": None} for c in d["companies"][:N]],
            "warning": "Using the bundled list (not live). Click 'Refresh from NSE and Yahoo' while online to rank the real Nifty 500 by market cap."}


def top100(refresh=False):
    """Fresh cache if there is one, else the bundled list. Never touches the network (use refresh_live for that)."""
    if CACHE.exists() and not refresh:
        d = json.loads(CACHE.read_text())
        age_days = (time.time() - CACHE.stat().st_mtime) / 86400
        d["age_days"] = round(age_days, 1)
        d["stale"] = age_days > MAX_AGE_DAYS
        return d
    return _bundled()


def _constituents():
    req = urllib.request.Request(NIFTY500_URL, headers={"User-Agent": "Mozilla/5.0"})
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    out = [{"symbol": r["Symbol"].strip() + ".NS", "name": r["Company Name"].strip(), "sector": r.get("Industry", "").strip()} for r in rows if r.get("Symbol")]
    if len(out) < 400:
        raise ValueError(f"The Nifty 500 list had only {len(out)} rows.")
    return out


def _market_cap(symbol):
    import yfinance as yf
    try:
        v = yf.Ticker(symbol).fast_info["market_cap"]
        return float(v) if v else None
    except Exception:
        return None


def refresh_live(workers=4):
    """Blocking: download the constituents, read market caps, rank, cache. Returns the new snapshot, or the bundled one with a warning on failure."""
    _status.update(state="running", message="Downloading the Nifty 500 list", done=0, total=0)
    try:
        comps = _constituents()
        _status.update(message="Reading market caps", total=len(comps))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for c, cap in zip(comps, ex.map(lambda c: _tick(_market_cap(c["symbol"])), comps)):
                c["market_cap"] = cap
        for c in [c for c in comps if not c["market_cap"]]:        # one slower second pass for those Yahoo refused
            time.sleep(0.5)
            c["market_cap"] = _market_cap(c["symbol"])
        got = [c for c in comps if c["market_cap"]]
        if len(got) < 0.8 * len(comps):
            raise ValueError(f"Market caps were available for only {len(got)} of {len(comps)} companies.")
        got.sort(key=lambda c: c["market_cap"], reverse=True)
        top = [{"rank": i, **c} for i, c in enumerate(got[:N], 1)]
        snap = {"as_of": datetime.now(timezone.utc).date().isoformat(), "source": "live: NSE Nifty 500 list + Yahoo market cap", "count": len(top), "companies": top, "warning": None,
                "universe_size": len(comps), "missing_market_cap": len(comps) - len(got)}
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(snap))
        _status.update(state="done", message=f"Ranked {len(got)} companies; kept the top {len(top)}.")
        return {**snap, "age_days": 0, "stale": False}
    except Exception as exc:
        _status.update(state="failed", message=str(exc)[:300])
        d = top100()
        d["warning"] = f"Live refresh failed ({str(exc)[:160]}). " + (d.get("warning") or "Using the last saved list.")
        return d


def _tick(v):
    _status["done"] += 1
    return v
