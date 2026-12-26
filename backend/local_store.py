"""Launcher-owned SQLite snapshots. Restore only at startup, before any worker opens the DB."""
import os
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "backtesting_studio.db"


def profile():
    if os.getenv("STUDIO_DATA_DIR"):
        return Path(os.environ["STUDIO_DATA_DIR"]).resolve()
    base = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local/share")
    return base / "BacktestingStudio" / "LocalApp"


def check(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("Backup is missing.")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("Database failed integrity checks.")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"backtests", "strategies"} <= tables:
            raise ValueError("This is not a Studio database.")


def snapshot(source, target):
    check(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(uuid.uuid4().hex + ".part")
    try:
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(part)) as dst:
            src.backup(dst)
        check(part)
        if target.exists():
            raise ValueError("Destination already exists.")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def checkpoint(db, purpose="manual"):
    name = f"{purpose}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.db"
    snapshot(db, db.parent/"backups"/name)
    return name


def selected(db, name):
    if not re.fullmatch(r"(?:manual|recovery|backtesting_studio)-[0-9a-f-]+\.db", name):
        raise ValueError("Invalid backup name.")
    path = db.parent/"backups"/name
    check(path)
    return path


def pending(db):
    return db.parent/"restore.pending"


def prepare(folder, legacy):
    folder.mkdir(parents=True, exist_ok=True)
    db = folder/NAME
    if not db.exists() and legacy.is_file():
        snapshot(legacy, db)
        print("Copied existing data to", folder, "and kept the original.")
    marker = pending(db)
    if marker.exists():
        # Claim the request once. A failed restore never loops on future launches.
        request = marker.rename(folder/f"restore-{uuid.uuid4().hex}.request")
        source = selected(db, request.read_text())
        rescue = checkpoint(db, "recovery")
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(db)) as dest:
            src.backup(dest)
        print("Restored", source.name, "Previous database preserved as", rescue)
    return db
