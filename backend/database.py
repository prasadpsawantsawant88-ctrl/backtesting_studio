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
        -- Top 100 batch: which preset strategies are switched ON for which company (no row = OFF)
        CREATE TABLE IF NOT EXISTS company_strategies (symbol TEXT, preset TEXT, active INTEGER NOT NULL, updated_at TEXT, PRIMARY KEY (symbol, preset));
        -- Top 100 batch runs: one row per run, per company and per company x strategy, so an interrupted run can resume
        CREATE TABLE IF NOT EXISTS universe_runs (id TEXT PRIMARY KEY, created_at TEXT, status TEXT, message TEXT, config_json TEXT, elapsed_s REAL DEFAULT 0, synthetic INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS universe_run_companies (run_id TEXT, seq INTEGER, symbol TEXT, name TEXT, industry TEXT, n_active INTEGER, error TEXT, PRIMARY KEY (run_id, symbol));
        CREATE TABLE IF NOT EXISTS universe_run_items (run_id TEXT, symbol TEXT, preset TEXT, seq INTEGER, strategy TEXT, status TEXT, active_at_run INTEGER,
            backtest_id TEXT, error TEXT, windows_json TEXT, started_at TEXT, finished_at TEXT, PRIMARY KEY (run_id, symbol, preset));
        """)
        cols = [r["name"] for r in c.execute("PRAGMA table_info(backtests)")]
        if "synthetic" not in cols:
            c.execute("ALTER TABLE backtests ADD COLUMN synthetic INTEGER DEFAULT 0")
        # Synthetic-data runs are for interface testing only: they never stay in Saved Research.
        c.execute("DELETE FROM backtests WHERE synthetic=1")
        _delete_universe_runs(c, "WHERE synthetic=1")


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
        _delete_universe_runs(c)            # Top 100 batch results too; the per-company strategy settings are kept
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


# ---------------- Top 100 batch: per-company strategy switches ----------------
def activation_all():
    """{symbol: [preset ids switched ON]}. A company or preset with no row is OFF."""
    with _lock, _conn() as c:
        rows = c.execute("SELECT symbol, preset FROM company_strategies WHERE active=1 ORDER BY preset").fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["symbol"], []).append(r["preset"])
    return out


def activation_set(symbols, presets, active=True, exclusive=False):
    """Switch `presets` ON (or OFF) for every symbol in `symbols`. exclusive=True: afterwards exactly `presets` are ON for those symbols."""
    t = now()
    with _lock, _conn() as c:
        for s in symbols:
            if exclusive:
                c.execute("UPDATE company_strategies SET active=0, updated_at=? WHERE symbol=? AND active=1", (t, s))
            for p in presets:
                c.execute("INSERT INTO company_strategies (symbol, preset, active, updated_at) VALUES (?,?,?,?) "
                          "ON CONFLICT(symbol, preset) DO UPDATE SET active=excluded.active, updated_at=excluded.updated_at", (s, p, 1 if active else 0, t))


# ---------------- Top 100 batch: runs ----------------
_RUN_COLS = {"status", "message", "elapsed_s"}
_COMPANY_COLS = {"error"}
_ITEM_COLS = {"status", "backtest_id", "error", "windows_json", "started_at", "finished_at"}


def _delete_universe_runs(c, where=""):
    ids = [r[0] for r in c.execute(f"SELECT id FROM universe_runs {where}").fetchall()]
    for rid in ids:
        c.execute("DELETE FROM universe_run_items WHERE run_id=?", (rid,))
        c.execute("DELETE FROM universe_run_companies WHERE run_id=?", (rid,))
        c.execute("DELETE FROM universe_runs WHERE id=?", (rid,))


def _set(c, table, allowed, where, keys, fields):
    bad = set(fields) - allowed
    if bad:
        raise ValueError(f"Unknown column(s) {sorted(bad)} for {table}.")
    if fields:
        c.execute(f"UPDATE {table} SET {', '.join(f'{k}=?' for k in fields)} WHERE {where}", (*fields.values(), *keys))


def urun_create(run_id, config, synthetic, companies, items):
    """companies: [{seq, symbol, name, industry, n_active}]; items: [{symbol, preset, seq, strategy}] (all start 'pending')."""
    with _lock, _conn() as c:
        c.execute("INSERT INTO universe_runs (id, created_at, status, message, config_json, elapsed_s, synthetic) VALUES (?,?,?,?,?,?,?)",
                  (run_id, now(), "queued", "Queued", json.dumps(config), 0, 1 if synthetic else 0))
        c.executemany("INSERT INTO universe_run_companies (run_id, seq, symbol, name, industry, n_active, error) VALUES (?,?,?,?,?,?,NULL)",
                      [(run_id, x["seq"], x["symbol"], x["name"], x["industry"], x["n_active"]) for x in companies])
        c.executemany("INSERT INTO universe_run_items (run_id, symbol, preset, seq, strategy, status, active_at_run) VALUES (?,?,?,?,?,'pending',1)",
                      [(run_id, x["symbol"], x["preset"], x["seq"], x["strategy"]) for x in items])


def urun_get(run_id):
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM universe_runs WHERE id=?", (run_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["config"] = json.loads(d.pop("config_json"))
    d["synthetic"] = bool(d["synthetic"])
    return d


def urun_list(limit=50):
    with _lock, _conn() as c:
        runs = [dict(r) for r in c.execute("SELECT id, created_at, status, message, elapsed_s, synthetic FROM universe_runs ORDER BY created_at DESC LIMIT ?", (limit,))]
        for r in runs:
            r["counts"] = {x["status"]: x["n"] for x in c.execute("SELECT status, COUNT(*) n FROM universe_run_items WHERE run_id=? GROUP BY status", (r["id"],))}
            r["companies"] = c.execute("SELECT COUNT(*) FROM universe_run_companies WHERE run_id=?", (r["id"],)).fetchone()[0]
            r["synthetic"] = bool(r["synthetic"])
    return runs


def urun_update(run_id, **fields):
    with _lock, _conn() as c:
        _set(c, "universe_runs", _RUN_COLS, "id=?", (run_id,), fields)


def urun_company_update(run_id, symbol, **fields):
    with _lock, _conn() as c:
        _set(c, "universe_run_companies", _COMPANY_COLS, "run_id=? AND symbol=?", (run_id, symbol), fields)


def urun_item_update(run_id, symbol, preset, **fields):
    with _lock, _conn() as c:
        _set(c, "universe_run_items", _ITEM_COLS, "run_id=? AND symbol=? AND preset=?", (run_id, symbol, preset), fields)


def urun_companies(run_id):
    """Companies in run order, each with its item counts by status."""
    with _lock, _conn() as c:
        comps = [dict(r) for r in c.execute("SELECT seq, symbol, name, industry, n_active, error FROM universe_run_companies WHERE run_id=? ORDER BY seq", (run_id,))]
        counts = {}
        for r in c.execute("SELECT symbol, status, COUNT(*) n FROM universe_run_items WHERE run_id=? GROUP BY symbol, status", (run_id,)):
            counts.setdefault(r["symbol"], {})[r["status"]] = r["n"]
    for x in comps:
        x["counts"] = counts.get(x["symbol"], {})
    return comps


def urun_items(run_id, symbol=None):
    q, args = "SELECT * FROM universe_run_items WHERE run_id=?", [run_id]
    if symbol is not None:
        q, args = q + " AND symbol=?", args + [symbol]
    with _lock, _conn() as c:
        rows = [dict(r) for r in c.execute(q + " ORDER BY symbol, seq", args)]
    for r in rows:
        r["windows"] = json.loads(r.pop("windows_json")) if r["windows_json"] else {}
        r["active_at_run"] = bool(r["active_at_run"])
    return rows


def urun_reset_for_resume(run_id, retry_failed=False):
    """Interrupted items (left 'running' by a stop or a crash) go back to 'pending'; failed ones too if asked. Finished ones are kept."""
    statuses = ("running", "failed") if retry_failed else ("running",)
    with _lock, _conn() as c:
        c.execute(f"UPDATE universe_run_items SET status='pending', error=NULL, started_at=NULL, finished_at=NULL WHERE run_id=? AND status IN ({','.join('?' * len(statuses))})",
                  (run_id, *statuses))
        if retry_failed:
            c.execute("UPDATE universe_run_companies SET error=NULL WHERE run_id=?", (run_id,))
        return c.execute("SELECT COUNT(*) FROM universe_run_items WHERE run_id=? AND status='pending'", (run_id,)).fetchone()[0]
