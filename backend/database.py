"""Tiny SQLite store (stdlib sqlite3). Results are stored as JSON so a saved backtest can always be re-displayed and exported unchanged."""
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "backtesting_studio.db"
_lock = threading.Lock()


def _conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _lock, _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS backtests (
            id TEXT PRIMARY KEY, created_at TEXT, name TEXT, instrument TEXT, status TEXT, error TEXT, result_json TEXT);
        CREATE TABLE IF NOT EXISTS strategies (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, version INTEGER, created_at TEXT, definition_json TEXT);
        CREATE TABLE IF NOT EXISTS batches (id TEXT PRIMARY KEY, created_at TEXT, summary_json TEXT);
        CREATE TABLE IF NOT EXISTS watchlist (symbol TEXT PRIMARY KEY, added_at TEXT);
        """)
        cols = [r["name"] for r in c.execute("PRAGMA table_info(backtests)")]
        if "synthetic" not in cols:
            c.execute("ALTER TABLE backtests ADD COLUMN synthetic INTEGER DEFAULT 0")
        # Synthetic-data runs are for interface testing only: they never stay in Saved Research.
        c.execute("DELETE FROM backtests WHERE synthetic=1")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_backtest(bid, name, instrument, status, error=None, result=None, synthetic=False):
    with _lock, _conn() as c:
        c.execute("INSERT OR REPLACE INTO backtests (id, created_at, name, instrument, status, error, result_json, synthetic) VALUES (?,?,?,?,?,?,?,?)",
                  (bid, now(), name, instrument, status, error, json.dumps(result) if result is not None else None, 1 if synthetic else 0))


def get_backtest(bid):
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM backtests WHERE id=?", (bid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["result"] = json.loads(d.pop("result_json")) if d["result_json"] else None
    return d


def list_backtests(limit=100):
    with _lock, _conn() as c:
        rows = c.execute("SELECT id, created_at, name, instrument, status, error FROM backtests WHERE synthetic=0 ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def save_batch(bid, summary):
    with _lock, _conn() as c:
        c.execute("INSERT OR REPLACE INTO batches (id, created_at, summary_json) VALUES (?,?,?)", (bid, now(), json.dumps(summary)))


def get_batch(bid):
    with _lock, _conn() as c:
        r = c.execute("SELECT summary_json FROM batches WHERE id=?", (bid,)).fetchone()
    return json.loads(r["summary_json"]) if r else None


def delete_backtest(bid):
    with _lock, _conn() as c:
        c.execute("DELETE FROM backtests WHERE id=?", (bid,))


def clear_backtests():
    """Delete every saved backtest and every saved batch summary. Saved strategies and the watchlist are kept."""
    with _lock, _conn() as c:
        n = c.execute("SELECT COUNT(*) n FROM backtests").fetchone()["n"]
        c.execute("DELETE FROM backtests")
        c.execute("DELETE FROM batches")
    return n


def save_strategy(name, definition):
    """Saving under an existing name creates a new version; old versions are kept."""
    with _lock, _conn() as c:
        last = c.execute("SELECT MAX(version) v FROM strategies WHERE name=?", (name,)).fetchone()["v"] or 0
        cur = c.execute("INSERT INTO strategies (name, version, created_at, definition_json) VALUES (?,?,?,?)",
                        (name, last + 1, now(), json.dumps(definition)))
        return {"id": cur.lastrowid, "name": name, "version": last + 1}


def get_strategy(sid):
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM strategies WHERE id=?", (sid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["definition"] = json.loads(d.pop("definition_json"))
    return d


def list_strategies():
    with _lock, _conn() as c:
        rows = c.execute("SELECT id, name, version, created_at FROM strategies ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def watchlist_get():
    with _lock, _conn() as c:
        return [r["symbol"] for r in c.execute("SELECT symbol FROM watchlist ORDER BY added_at").fetchall()]


def watchlist_set(symbol, add=True):
    with _lock, _conn() as c:
        if add:
            c.execute("INSERT OR IGNORE INTO watchlist VALUES (?,?)", (symbol, now()))
        else:
            c.execute("DELETE FROM watchlist WHERE symbol=?", (symbol,))
