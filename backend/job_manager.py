"""Background jobs for backtests: progress polling, best-effort cancellation, simple queue limit."""
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import database
from .backtest_engine import BacktestError
from .backtest_service import execute_backtest

import os
OUTPUT_ROOT = Path(os.environ.get("STUDIO_DATA_DIR", Path(__file__).resolve().parent.parent)) / "outputs"
MAX_ACTIVE_JOBS = 6
_executor = ThreadPoolExecutor(max_workers=2)
_jobs = {}   # id -> {status, progress, message, cancel}
_batches = {}   # id -> summary dict (see submit_batch)
_batch_executor = ThreadPoolExecutor(max_workers=1)      # batches run one at a time, strategies inside one after another
MAX_BATCH = 200
BASE_KEYS = ("instrument", "benchmark", "timeframe", "initial_capital", "position_sizing", "costs", "leverage", "lot_size")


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


# ---------------- batches: many strategies, same asset / period / capital / costs ----------------
def submit_batch(body):
    """body = {base: wizard strategy (asset, bar size, capital, sizing, costs), items: [{preset, params} | {saved_id} | {definition}], data, evaluation}"""
    from .strategy_presets import build_preset
    items = body.get("items") or []
    if not items:
        raise ValueError("Pick at least one strategy.")
    if len(items) > MAX_BATCH:
        raise ValueError(f"A batch can hold at most {MAX_BATCH} strategies.")
    if any(b["status"] in ("queued", "running") for b in _batches.values()):
        raise RuntimeError("Another batch is still running. Wait for it to finish or cancel it.")
    from . import universe_run_service
    if universe_run_service.is_running():
        raise RuntimeError("A Top 100 run is going. Wait for it to finish or cancel it so two heavy jobs do not compete.")
    base = body.get("base") or {}
    if not base.get("instrument"):
        raise ValueError("Choose an asset first.")
    strategies = []
    for it in items:
        if it.get("preset"):
            s = build_preset(it["preset"], it.get("params") or {}, {})
        elif it.get("saved_id") is not None:
            row = database.get_strategy(int(it["saved_id"]))
            if not row:
                raise ValueError(f"Saved strategy {it['saved_id']} not found.")
            s = dict(row["definition"])
        elif it.get("definition"):
            s = dict(it["definition"])
        else:
            raise ValueError("Each item needs a preset, saved_id or definition.")
        s.update({k: base[k] for k in BASE_KEYS if k in base})      # the wizard's asset, capital and costs apply to every strategy
        strategies.append(s)
    batch_id = "b" + uuid.uuid4().hex[:11]
    synthetic = (body.get("data") or {}).get("provider") == "synthetic_demo"
    _batches[batch_id] = {"id": batch_id, "status": "queued", "progress": 0, "message": "Queued", "cancel": False, "synthetic": synthetic, "created_at": database.now(),
                          "instrument": base["instrument"], "data": body.get("data"), "evaluation": body.get("evaluation") or {"mode": "single"},
                          "items": [{"name": s.get("name", "Untitled"), "preset": it.get("preset"), "section": None, "id": None, "status": "queued", "error": None, "windows": {}} for s, it in zip(strategies, items)]}
    _batch_executor.submit(_run_batch, batch_id, strategies, body.get("data"), body.get("evaluation") or {"mode": "single"})
    return batch_id


def _window_stats(run):
    o, ta = run["overview"], run["trade_analysis"]
    n = ta.get("trades", 0) if ta.get("available") else 0
    return {"total_return_pct": o["total_return_pct"], "cagr_pct": o["cagr_pct"], "sharpe": o["sharpe"], "max_drawdown_pct": o["max_drawdown_pct"], "n_trades": o["n_trades"],
            "win_rate_pct": round(100 * ta["winners"] / n, 1) if n else None, "buy_hold_pct": o["buy_hold_return_executable_pct"],
            "profit_factor": run["native_stats"].get("Profit Factor"), "exposure_pct": run["native_stats"].get("Exposure Time [%]")}


def _run_batch(batch_id, strategies, data, evaluation):
    from .strategy_presets import PRESET_MAP
    b = _batches[batch_id]
    b["status"] = "running"
    n = len(strategies)
    for i, (strat, item) in enumerate(zip(strategies, b["items"])):
        if b["cancel"]:
            for rest in b["items"][i:]:
                rest["status"] = "cancelled"
            b["status"], b["message"] = "cancelled", f"Cancelled after {i} of {n}."
            break
        item["section"] = PRESET_MAP[item["preset"]]["section"] if item["preset"] else "Your own"
        b["message"], b["progress"] = f"Running {i + 1} of {n}: {item['name']}", int(100 * i / n)
        bid = uuid.uuid4().hex[:12]
        if PRESET_MAP.get(item["preset"], {}).get("needs_benchmark") and not strat.get("benchmark"):
            item.update(status="skipped", error="Needs a benchmark: choose one in the asset step (for example ^NSEI).")
            continue
        item["id"], item["status"] = bid, "running"
        try:
            result = execute_backtest({"strategy": strat, "data": data, "evaluation": evaluation}, bid, OUTPUT_ROOT / bid)
            database.save_backtest(bid, item["name"], strat.get("instrument", ""), "done", result=result, synthetic=b["synthetic"])
            item["windows"] = {r["label"]: _window_stats(r) for r in result["runs"]}
            item["status"] = "done"
        except BacktestError as exc:
            database.save_backtest(bid, item["name"], strat.get("instrument", ""), "failed", error=str(exc))
            item.update(status="failed", error=str(exc))
        except Exception as exc:
            traceback.print_exc()
            database.save_backtest(bid, item["name"], strat.get("instrument", ""), "failed", error=f"Unexpected error: {exc}")
            item.update(status="failed", error=f"Unexpected error: {exc}")
    else:
        b["status"], b["progress"], b["message"] = "done", 100, "Finished"
    if not b["synthetic"]:
        database.save_batch(batch_id, {k: v for k, v in b.items() if k != "cancel"})


def batch_status(bid):
    if bid in _batches:
        return {k: v for k, v in _batches[bid].items() if k != "cancel"}
    return database.get_batch(bid)


def cancel_batch(bid):
    if bid in _batches and _batches[bid]["status"] in ("queued", "running"):
        _batches[bid]["cancel"] = True
        return True
    return False
