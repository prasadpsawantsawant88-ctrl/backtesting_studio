"""Background jobs for backtests: progress polling, best-effort cancellation, simple queue limit."""
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import database
from .backtest_engine import BacktestError
from .backtest_service import execute_backtest

OUTPUT_ROOT = Path(__file__).resolve().parent.parent / "outputs"
MAX_ACTIVE_JOBS = 6
_executor = ThreadPoolExecutor(max_workers=2)
_jobs = {}   # id -> {status, progress, message, cancel}


def submit(req):
    active = sum(1 for j in _jobs.values() if j["status"] in ("queued", "running"))
    if active >= MAX_ACTIVE_JOBS:
        raise RuntimeError(f"Too many backtests are queued or running ({active}). Wait for one to finish.")
    bid = uuid.uuid4().hex[:12]
    name = req["strategy"].get("name", "Untitled")
    instrument = req["strategy"].get("instrument", "")
    _jobs[bid] = {"status": "queued", "progress": 0, "message": "Queued", "cancel": False}
    database.save_backtest(bid, name, instrument, "queued")
    _executor.submit(_run, bid, req, name, instrument)
    return bid


def _run(bid, req, name, instrument):
    job = _jobs[bid]
    job["status"] = "running"

    def progress(p, m):
        job["progress"], job["message"] = p, m

    try:
        result = execute_backtest(req, bid, OUTPUT_ROOT / bid, progress, lambda: job["cancel"])
        database.save_backtest(bid, name, instrument, "done", result=result, synthetic=req.get("data", {}).get("provider") == "synthetic_demo")
        job.update(status="done", progress=100, message="Finished")
    except BacktestError as exc:
        status = "cancelled" if "Cancelled" in str(exc) else "failed"
        database.save_backtest(bid, name, instrument, status, error=str(exc))
        job.update(status=status, message=str(exc))
    except Exception as exc:  # unexpected: keep the traceback in the log, show a short message
        traceback.print_exc()
        database.save_backtest(bid, name, instrument, "failed", error=f"Unexpected error: {exc}")
        job.update(status="failed", message=f"Unexpected error: {exc}")


def status(bid):
    if bid in _jobs:
        return {"id": bid, **{k: v for k, v in _jobs[bid].items() if k != "cancel"}}
    row = database.get_backtest(bid)
    if not row:
        return None
    return {"id": bid, "status": row["status"], "progress": 100 if row["status"] == "done" else 0, "message": row["error"] or row["status"]}


def cancel(bid):
    if bid in _jobs and _jobs[bid]["status"] in ("queued", "running"):
        _jobs[bid]["cancel"] = True
        return True
    return False
