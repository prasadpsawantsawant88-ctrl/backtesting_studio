import sqlite3
from datetime import date, timedelta

import pytest

import launch


def test_backup_is_a_readable_copy_and_old_ones_are_pruned(tmp_path):
    db, folder = tmp_path / "studio.db", tmp_path / "backups"
    assert launch.backup_database(db, folder) is None          # nothing to copy on a first run
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE t (x)")
        c.execute("INSERT INTO t VALUES (7)")
    for n in range(launch.KEEP_BACKUPS + 3):
        last = launch.backup_database(db, folder, date(2027, 1, 1) + timedelta(days=n))
    assert len(list(folder.glob("*.db"))) == launch.KEEP_BACKUPS
    assert sqlite3.connect(last).execute("SELECT x FROM t").fetchone() == (7,)


def test_health_identifies_the_app():
    from fastapi.testclient import TestClient
    from backend.main import app
    assert TestClient(app).get("/api/health").json() == {"app": "backtesting-studio"}


def test_damaged_pip_asks_for_a_rebuild(monkeypatch, tmp_path):
    (tmp_path / "requirements.txt").write_text("x")
    monkeypatch.setattr(launch, "ROOT", tmp_path)
    monkeypatch.setattr(launch.subprocess, "call", lambda *a, **k: 1)
    monkeypatch.setattr(launch.subprocess, "check_call", lambda *a, **k: pytest.fail("must not install with a damaged pip"))
    with pytest.raises(SystemExit) as stop:
        launch.install_packages()
    assert stop.value.code == launch.REBUILD_ENV


def test_retired_pages_are_set_aside(monkeypatch, tmp_path):
    old = tmp_path / launch.RETIRED[0]
    old.parent.mkdir(parents=True)
    old.write_text("old")
    monkeypatch.setattr(launch, "WEB", tmp_path)
    launch.set_aside_retired()
    launch.set_aside_retired()          # nothing left to do the second time
    assert not old.exists() and old.with_name("page.tsx.old").read_text() == "old"


def test_retired_pages_are_not_in_the_app():
    assert not [n for n in launch.RETIRED if (launch.ROOT / "frontend" / n).exists()]
