import sqlite3
import pytest
from backend import local_store, database, monitor_service
from tests.test_service_api import client


def test_migration_and_restore(tmp_path, monkeypatch):
    old = tmp_path/"old.db"
    monkeypatch.setattr(database, "DB_PATH", old)
    database.init_db()
    database.watchlist_set("INFY.NS", True)
    home = tmp_path/"local"
    db = local_store.prepare(home,old)
    monkeypatch.setattr(database, "DB_PATH", db)
    assert "INFY.NS" in database.watchlist_get()
    name = local_store.checkpoint(db)
    database.watchlist_set("TEST.NS",True)
    assert local_store.prepare(home,old) == db
    assert "TEST.NS" in database.watchlist_get()
    local_store.pending(db).write_text(name)
    local_store.prepare(home,old)
    assert "TEST.NS" not in database.watchlist_get()
    assert old.exists()
    rescue = next((home/"backups").glob("recovery-*.db"))
    local_store.pending(db).write_text(rescue.name)
    local_store.prepare(home,old)
    assert "TEST.NS" in database.watchlist_get()
    with pytest.raises(ValueError):
        local_store.selected(db,"../old.db")


def test_invalid_backup_preserves_database(tmp_path,monkeypatch):
    db=tmp_path/local_store.NAME
    monkeypatch.setattr(database,"DB_PATH",db)
    database.init_db()
    database.watchlist_set("TEST.NS",True)
    (tmp_path/"backups").mkdir()
    (tmp_path/"backups/manual-01.db").write_bytes(b'bad')
    local_store.pending(db).write_text('manual-01.db')
    with pytest.raises(sqlite3.DatabaseError):
        local_store.prepare(tmp_path,tmp_path/"missing")
    assert local_store.prepare(tmp_path,tmp_path/"missing") == db
    assert "TEST.NS" in database.watchlist_get()


def test_portfolio(client,monkeypatch):
    from backend import workspace_api
    base=dict(id="abc",direction="long",kind="position",config={"provider":"csv"},
              instrument="ABC.NS",strategy={"currency":"INR"},status="active",entry_price=100)
    monkeypatch.setattr(database,"monitor_list",lambda **kw:[base,dict(base,kind="paper"),dict(base,kind="watch"),dict(base,config={"provider":"synthetic_demo"})])
    monkeypatch.setattr(database,"monitor_txs",lambda mid:[
        dict(kind="entry",quantity=10,price=100,costs=1),
        dict(kind="add",quantity=10,price=120,costs=1),
        dict(kind="exit",quantity=5,price=130,costs=2)])
    row=dict(current_price=130,price_time="2026-01-01",strategy="test",freshness="fresh",signal="HOLD")
    monkeypatch.setattr(monitor_service,"_row",lambda m:row)
    r=client.get("/api/portfolio").json()
    assert len(r)==1
    assert (r[0]["quantity"],r[0]["cost"],r[0]["value"],r[0]["realized"],r[0]["unrealized"])==(15,1650,1950,97.5,298.5)
    row["freshness"]="stale"
    assert client.get("/api/portfolio").json()[0]["value"] is None


def test_restore_requires_local_origin(client):
    assert client.post('/api/backups',json={"action":"restore","name":"bad"}).status_code==403
