from fastapi import APIRouter, HTTPException, Request
from . import database, local_store as store, monitor_service as monitor
import sqlite3

router = APIRouter(prefix="/api")


@router.get("/portfolio")
def portfolio():
    result = []
    for m in database.monitor_list(full=True):
        if m["kind"] != "position" or (m.get("config") or {}).get("provider") == "synthetic_demo":
            continue
        pos = monitor.position_state(m)
        if pos["notional"]:
            continue
        row = monitor._row(m)
        qty = pos["open_quantity"]
        mark = row["current_price"] if row["freshness"] == "fresh" and row["signal"] != "DATA_UNAVAILABLE" else None
        cost = pos["remaining_basis"]
        value = qty * mark if mark is not None else None
        pnl = None if value is None else round((value-cost)*(-1 if m["direction"] == "short" else 1)-pos["unallocated_fees"], 2)
        result.append(dict(id=m["id"], symbol=m["instrument"], strategy=row["strategy"], direction=m["direction"],
                           currency=m["strategy"].get("currency") or "INR", status=m["status"], signal=row["signal"],
                           quantity=qty, price=mark, as_of=row["price_time"], average=pos["avg_entry_price"],
                           cost=cost, value=value, unrealized=pnl, realized=pos["realized_pnl"] or 0))
    return result


def allowed(request):
    if request.headers.get("host") not in {f"127.0.0.1:{p}" for p in range(8000,8011)}:
        raise HTTPException(403, "Use the local launcher address.")
    if request.headers.get("x-studio") != "backups" or (request.method != "GET" and request.headers.get("origin") != str(request.base_url).rstrip("/")):
        raise HTTPException(403, "Open Settings locally.")


@router.get("/backups")
def backups(request: Request):
    allowed(request)
    db = database.DB_PATH
    marker = store.pending(db)
    return {"enabled": db.parent == store.profile(), "pending": marker.read_text() if marker.exists() else None,
            "files": [p.name for p in sorted((db.parent/"backups").glob("*.db"), key=lambda p:p.stat().st_mtime,reverse=True) if not p.is_symlink()]}


@router.post("/backups")
def action(request: Request, body: dict):
    allowed(request)
    db = database.DB_PATH
    try:
        mode = body.get("action")
        if mode == "create":
            store.checkpoint(db)
        elif mode == "cancel":
            store.pending(db).unlink(missing_ok=True)
        elif mode == "restore" and db.parent == store.profile():
            path = store.selected(db, str(body.get("name")))
            with store.pending(db).open("x") as f:
                f.write(path.name)
        else:
            raise ValueError("Use start.bat to restore backups.")
        return backups(request)
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise HTTPException(400, "Backup operation failed. Check file integrity, permissions and pending restores.") from exc
