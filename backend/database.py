"""Tiny SQLite store (stdlib sqlite3). Results are stored as JSON so a saved backtest can always be re-displayed and exported unchanged."""
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import os
DB_PATH = Path(os.environ.get("STUDIO_DATA_DIR", Path(__file__).resolve().parent.parent)) / "backtesting_studio.db"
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
        CREATE TABLE IF NOT EXISTS top100_runs (id TEXT PRIMARY KEY, created_at TEXT, updated_at TEXT, status TEXT, summary_json TEXT);
        CREATE TABLE IF NOT EXISTS watchlist (symbol TEXT PRIMARY KEY, added_at TEXT);
        -- Currently Using Strategies: monitored strategies, their frozen strategy snapshot, signal history, trades and alerts
        CREATE TABLE IF NOT EXISTS monitors (
            id TEXT PRIMARY KEY, created_at TEXT, updated_at TEXT, name TEXT, instrument TEXT, exchange TEXT,
            kind TEXT, direction TEXT, status TEXT, entry_date TEXT, entry_price REAL, quantity REAL,
            config_json TEXT, strategy_json TEXT, strategy_hash TEXT, source_json TEXT, entry_snapshot_json TEXT,
            last_eval_json TEXT, last_eval_at TEXT, last_signal TEXT, last_confirmed INTEGER, closed_json TEXT);
        CREATE INDEX IF NOT EXISTS monitors_status ON monitors(status);
        CREATE TABLE IF NOT EXISTS monitor_signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT, monitor_id TEXT NOT NULL REFERENCES monitors(id), created_at TEXT, bar_time TEXT,
            signal TEXT, confirmed INTEGER, price REAL, headline TEXT, detail_json TEXT, UNIQUE(monitor_id, bar_time, signal, confirmed));
        CREATE TABLE IF NOT EXISTS monitor_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, monitor_id TEXT NOT NULL REFERENCES monitors(id), created_at TEXT, kind TEXT,
            date TEXT, price REAL, quantity REAL, costs REAL, reason TEXT, followed_signal INTEGER, notes TEXT);
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, monitor_id TEXT, kind TEXT, title TEXT, body TEXT,
            price REAL, bar_time TEXT, read INTEGER DEFAULT 0, dedupe_key TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value_json TEXT, updated_at TEXT);
        """)
        cols = [r["name"] for r in c.execute("PRAGMA table_info(backtests)")]
        if "synthetic" not in cols:
            c.execute("ALTER TABLE backtests ADD COLUMN synthetic INTEGER DEFAULT 0")
        # Synthetic-data runs are for interface testing only: they never stay in Run history.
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


def save_universe_run(rid, status, summary):
    with _lock, _conn() as c:
        c.execute("INSERT INTO top100_runs (id, created_at, updated_at, status, summary_json) VALUES (?,?,?,?,?) "
                  "ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at, status=excluded.status, summary_json=excluded.summary_json",
                  (rid, summary.get("created_at") or now(), now(), status, json.dumps(summary)))


def get_universe_run(rid):
    with _lock, _conn() as c:
        r = c.execute("SELECT status, summary_json FROM top100_runs WHERE id=?", (rid,)).fetchone()
    if not r:
        return None
    d = json.loads(r["summary_json"])
    d["status"] = r["status"]                 # the column is the truth: interrupt_universe_runs only updates it
    return d


def list_universe_runs():
    with _lock, _conn() as c:
        rows = c.execute("SELECT id, created_at, status, summary_json FROM top100_runs ORDER BY created_at DESC").fetchall()
    out = []
    for r in rows:
        s = json.loads(r["summary_json"])
        out.append({"id": r["id"], "created_at": r["created_at"], "status": r["status"], "n_companies": len(s["companies"]), "counts": s.get("counts"), "universe": s.get("universe")})
    return out


def interrupt_universe_runs():
    """A run left 'running' by a closed app or crash is marked interrupted so it can be resumed."""
    with _lock, _conn() as c:
        c.execute("UPDATE top100_runs SET status='interrupted' WHERE status IN ('running','queued')")


def delete_backtest(bid):
    with _lock, _conn() as c:
        c.execute("DELETE FROM backtests WHERE id=?", (bid,))


def clear_backtests():
    """Delete every saved backtest and every saved batch summary. Saved strategies and the watchlist are kept."""
    with _lock, _conn() as c:
        n = c.execute("SELECT COUNT(*) n FROM backtests").fetchone()["n"]
        c.execute("DELETE FROM backtests")
        c.execute("DELETE FROM batches")
        c.execute("DELETE FROM top100_runs")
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


# ---------------- Currently Using Strategies ----------------
_MONITOR_JSON = ("config", "strategy", "source", "entry_snapshot", "last_eval", "closed")
_MONITOR_COLS = {"updated_at", "name", "exchange", "kind", "direction", "status", "entry_date", "entry_price", "quantity", "config_json", "strategy_json",
                 "strategy_hash", "source_json", "entry_snapshot_json", "last_eval_json", "last_eval_at", "last_signal", "last_confirmed", "closed_json"}


def _monitor_row(r, full=True):
    d = dict(r)
    for k in _MONITOR_JSON:
        raw = d.pop(f"{k}_json", None)
        if full or k in ("config", "source", "closed"):
            d[k] = json.loads(raw) if raw else None
    d["last_confirmed"] = bool(d.get("last_confirmed")) if d.get("last_confirmed") is not None else None
    return d


def monitor_create(m):
    with _lock, _conn() as c:
        c.execute("""INSERT INTO monitors (id, created_at, updated_at, name, instrument, exchange, kind, direction, status, entry_date, entry_price, quantity,
                     config_json, strategy_json, strategy_hash, source_json, entry_snapshot_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (m["id"], now(), now(), m["name"], m["instrument"], m["exchange"], m["kind"], m["direction"], "active", m.get("entry_date"), m.get("entry_price"),
                   m.get("quantity"), json.dumps(m["config"]), json.dumps(m["strategy"]), m["strategy_hash"], json.dumps(m["source"]), json.dumps(m.get("entry_snapshot"))))


def monitor_get(mid):
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM monitors WHERE id=?", (mid,)).fetchone()
    return _monitor_row(r) if r else None


def monitor_list(statuses=None, full=False):
    q, args = "SELECT * FROM monitors", []
    if statuses:
        q += f" WHERE status IN ({','.join('?' * len(statuses))})"
        args = list(statuses)
    with _lock, _conn() as c:
        rows = c.execute(q + " ORDER BY created_at DESC", args).fetchall()
    return [_monitor_row(r, full) for r in rows]


def monitor_update(mid, **fields):
    for k in _MONITOR_JSON:
        if k in fields:
            fields[f"{k}_json"] = json.dumps(fields.pop(k))
    bad = set(fields) - _MONITOR_COLS
    if bad:
        raise ValueError(f"Unknown monitor field(s) {sorted(bad)}.")
    fields["updated_at"] = now()
    with _lock, _conn() as c:
        c.execute(f"UPDATE monitors SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?", (*fields.values(), mid))


def monitor_signal_add(mid, bar_time, signal, confirmed, price, headline, detail):
    """One row per monitor, bar and signal: re-evaluating the same bar adds nothing. Returns True if the row is new."""
    with _lock, _conn() as c:
        cur = c.execute("INSERT OR IGNORE INTO monitor_signals (monitor_id, created_at, bar_time, signal, confirmed, price, headline, detail_json) VALUES (?,?,?,?,?,?,?,?)",
                        (mid, now(), bar_time, signal, 1 if confirmed else 0, price, headline, json.dumps(detail)))
        return cur.rowcount > 0


def monitor_last_checked_bar(mid):
    """The newest completed bar on which a watch monitor's entry rules were actually evaluated, or None."""
    with _lock, _conn() as c:
        r = c.execute("SELECT MAX(bar_time) AS b FROM monitor_signals WHERE monitor_id=? AND confirmed=1 AND signal IN ('ENTRY','WAIT')", (mid,)).fetchone()
    return r["b"]


def monitor_signals(mid=None, limit=500):
    q, args = "SELECT s.*, m.name, m.instrument FROM monitor_signals s JOIN monitors m ON m.id = s.monitor_id", []
    if mid:
        q, args = q + " WHERE s.monitor_id=?", [mid]
    with _lock, _conn() as c:
        rows = c.execute(q + " ORDER BY s.bar_time DESC, s.id DESC LIMIT ?", (*args, limit)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["detail"] = json.loads(d.pop("detail_json")) if d["detail_json"] else None
        d["confirmed"] = bool(d["confirmed"])
        out.append(d)
    return out


def monitor_tx_add(mid, kind, date, price, quantity, costs=0.0, reason=None, followed_signal=None, notes=None):
    with _lock, _conn() as c:
        c.execute("INSERT INTO monitor_transactions (monitor_id, created_at, kind, date, price, quantity, costs, reason, followed_signal, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (mid, now(), kind, date, price, quantity, costs or 0.0, reason, None if followed_signal is None else int(bool(followed_signal)), notes))


def monitor_txs(mid):
    with _lock, _conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM monitor_transactions WHERE monitor_id=? ORDER BY date, id", (mid,))]
    for r in rows:
        r["followed_signal"] = None if r["followed_signal"] is None else bool(r["followed_signal"])
    return rows


def notification_add(monitor_id, kind, title, body, price, bar_time, dedupe_key):
    """Returns the new id, or None when this exact event was already notified."""
    with _lock, _conn() as c:
        cur = c.execute("INSERT OR IGNORE INTO notifications (created_at, monitor_id, kind, title, body, price, bar_time, read, dedupe_key) VALUES (?,?,?,?,?,?,?,0,?)",
                        (now(), monitor_id, kind, title, body, price, bar_time, dedupe_key))
        return cur.lastrowid if cur.rowcount else None


def notifications_list(unread_only=False, limit=200):
    with _lock, _conn() as c:
        rows = c.execute("SELECT n.*, m.name AS monitor_name, m.instrument FROM notifications n LEFT JOIN monitors m ON m.id = n.monitor_id"
                         + (" WHERE n.read=0" if unread_only else "") + " ORDER BY n.id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "read": bool(r["read"])} for r in rows]


def notifications_unread():
    with _lock, _conn() as c:
        return c.execute("SELECT COUNT(*) FROM notifications WHERE read=0").fetchone()[0]


def notifications_mark(ids=None, read=True):
    with _lock, _conn() as c:
        if ids is None:
            c.execute("UPDATE notifications SET read=?", (1 if read else 0,))
        else:
            c.executemany("UPDATE notifications SET read=? WHERE id=?", [(1 if read else 0, int(i)) for i in ids])


def preference_get(key, default=None):
    with _lock, _conn() as c:
        r = c.execute("SELECT value_json FROM preferences WHERE key=?", (key,)).fetchone()
    return json.loads(r["value_json"]) if r else default


def preference_set(key, value):
    with _lock, _conn() as c:
        c.execute("INSERT INTO preferences (key, value_json, updated_at) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                  (key, json.dumps(value), now()))
