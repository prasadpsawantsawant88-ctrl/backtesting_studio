"""Top 100 run: for every company, find the strategies whose BUY rules are true today, and backtest only those.

For each company, one after another:
  1. download fresh prices once (the backtests reuse the same cached file, so nothing is downloaded per strategy);
  2. check the long-entry rules of every preset and every saved strategy on the last completed bar (same code as the batch "today's signals");
  3. a strategy with a buy signal is ACTIVE for that company; the others are not run;
  4. backtest each active strategy with the existing engine (execute_backtest) and save it like any other backtest.
Nothing about the engine, the presets or the rules is changed here. The run is stored after every strategy, so an interrupted run can be resumed.
"""
import gc
import shutil
import tempfile
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from . import database, market_calendar, universe_service
from .backtest_engine import BacktestError, clean_bt_ohlc
from .backtest_service import execute_backtest
from .data_provider import DataError, load_history, warmup_start
from .metrics_service import jsonable
from .signal_service import _drop_unfinished, scan_rows
from .strategy_presets import PRESET_MAP, PRESETS, build_preset
from .strategy_schema import validate_strategy

BASE_KEYS = ("benchmark", "timeframe", "initial_capital", "position_sizing", "costs", "leverage", "lot_size")
ALLOWED_TIMEFRAMES = ("1d", "1wk", "1mo")
LOG_LINES = 300
_executor = ThreadPoolExecutor(max_workers=1)         # one run at a time, one company at a time, one backtest at a time
_runs = {}                                            # id -> run dict while this process knows it
_cancel = {}
_lock = threading.Lock()


# ------------------------------------------------------------------ small helpers
def is_running():
    return any(r["status"] in ("queued", "running") for r in _runs.values())


def _log(run, text):
    run["log"].append(f"{time.strftime('%H:%M:%S')}  {text}")
    del run["log"][:-LOG_LINES]


def _save(run):
    run["counts"] = _counts(run)
    database.save_universe_run(run["id"], run["status"], jsonable({k: v for k, v in run.items() if not k.startswith("_")}))


def _counts(run):
    cs = run["companies"]
    strategies = [s for c in cs for s in c["strategies"]]
    return {"companies_total": len(cs), "companies_done": sum(c["status"] in ("done", "no_active", "failed", "cancelled") for c in cs),
            "companies_ok": sum(c["status"] == "done" for c in cs), "companies_no_active": sum(c["status"] == "no_active" for c in cs),
            "companies_failed": sum(c["status"] == "failed" for c in cs),
            "active_found": len(strategies), "backtests_ok": sum(s["status"] == "done" for s in strategies), "backtests_failed": sum(s["status"] == "failed" for s in strategies),
            "backtests_skipped": sum(s["status"] in ("skipped", "cancelled") for s in strategies)}


def elapsed(run):
    return run.get("elapsed_before", 0) + ((time.monotonic() - run["_segment"]) if run.get("_segment") and run["status"] == "running" else 0)


def _headline(windows, mode):
    """The window used for rankings: the only one for a single run, Validation for a split run."""
    return windows.get("full") or windows.get("Validation") or next(iter(windows.values()), {})


def _stats(run):
    o, ns, ta = run["overview"], run["native_stats"], run["trade_analysis"]
    n = ta.get("trades", 0) if ta.get("available") else 0
    return {"start": run["start"][:10], "end": run["end"][:10], "total_return_pct": o["total_return_pct"], "cagr_pct": o["cagr_pct"], "win_rate_pct": round(100 * ta["winners"] / n, 1) if n else None,
            "n_trades": o["n_trades"], "max_drawdown_pct": o["max_drawdown_pct"], "sharpe": o["sharpe"], "sortino": o["sortino"], "profit_factor": ns.get("Profit Factor"),
            "calmar": ns.get("Calmar Ratio"), "exposure_pct": ns.get("Exposure Time [%]"), "buy_hold_pct": o["buy_hold_return_executable_pct"], "final_equity": o["final_equity"],
            "avg_winner_pct": ta.get("avg_winner_pct"), "avg_loser_pct": ta.get("avg_loser_pct"), "avg_winner_inr": ta.get("avg_winner_inr"), "avg_loser_inr": ta.get("avg_loser_inr"),
            "avg_trade_pct": ns.get("Avg. Trade [%]"), "best_trade_pct": ns.get("Best Trade [%]"), "worst_trade_pct": ns.get("Worst Trade [%]")}


# ------------------------------------------------------------------ strategy pool
def build_pool(pool_cfg, benchmark):
    """The strategies a company can be checked against: presets (and saved strategies). Returns (pool, notes)."""
    pool, notes = [], []
    if pool_cfg.get("presets", True):
        wanted = set(pool_cfg.get("preset_ids") or [])
        for p in PRESETS:
            if wanted and p["id"] not in wanted:
                continue
            if p.get("needs_benchmark") and not benchmark:
                notes.append(f"Skipped '{p['name']}': it needs a benchmark.")
                continue
            pool.append({"name": p["name"], "preset": p["id"], "saved_id": None, "section": p["section"], "template": build_preset(p["id"], {}, {})})
    if pool_cfg.get("saved", True):
        latest = {}
        for r in database.list_strategies():              # newest first: keep only the latest version of each name
            latest.setdefault(r["name"], r)
        for r in latest.values():
            d = database.get_strategy(r["id"])
            pool.append({"name": f"{r['name']} v{r['version']}", "preset": None, "saved_id": r["id"], "section": "Your own", "template": dict(d["definition"])})
    return pool, notes


def _strategy_for(entry, symbol, base):
    s = dict(entry["template"])
    s.update({k: base[k] for k in BASE_KEYS if k in base})
    s["instrument"] = symbol
    return s


# ------------------------------------------------------------------ starting, resuming, cancelling
def start(body):
    base = dict(body.get("base") or {})
    data = dict(body.get("data") or {})
    interval = base.get("timeframe", "1d")
    if interval not in ALLOWED_TIMEFRAMES:
        raise ValueError("The Top 100 run supports daily, weekly and monthly bars.")
    if is_running():
        raise RuntimeError("Another Top 100 run is still going. Wait for it to finish or cancel it.")
    from . import job_manager
    if any(b["status"] in ("queued", "running") for b in job_manager._batches.values()):
        raise RuntimeError("A multi-strategy batch is running. Wait for it to finish so two heavy jobs do not compete.")
    if data.get("provider", "yfinance") == "synthetic_demo":
        raise ValueError("The Top 100 run needs real prices; the synthetic demo provider is random data.")
    if not data.get("start"):
        raise ValueError("Choose a backtest start date.")
    include_today = bool(body.get("include_today"))
    # After 16:00 IST today's session is final and belongs in the scan.
    end = date.today() if (include_today or interval != "1d") else market_calendar.last_completed_session("IN")
    data.update(provider=data.get("provider", "yfinance"), adjusted=data.get("adjusted", True), end=end.isoformat(), refresh=False)
    if pd.Timestamp(data["start"]) >= pd.Timestamp(data["end"]):
        raise ValueError("The start date must be before the end date.")
    pool_cfg = body.get("pool") or {"presets": True, "saved": True}
    pool, notes = build_pool(pool_cfg, base.get("benchmark"))
    if not pool:
        raise ValueError("No strategies to check: select presets or save some strategies first.")
    cfg = {"base": base, "data": data, "evaluation": body.get("evaluation") or {"mode": "single"}, "include_today": include_today, "pool": pool_cfg,
           "max_companies": int(body.get("max_companies") or 100), "max_active_per_company": int(body.get("max_active_per_company") or 0), "refresh_universe": bool(body.get("refresh_universe"))}
    rid = "u" + uuid.uuid4().hex[:11]
    run = {"id": rid, "status": "queued", "created_at": database.now(), "config": cfg, "universe": None, "companies": [], "log": [], "notes": notes, "message": "Queued",
           "elapsed_before": 0, "pool_size": len(pool), "counts": {}, "current": {"company": None, "strategy": None, "active": 0, "done": 0}}
    _runs[rid] = run
    _cancel[rid] = False
    _log(run, f"Run created: {len(pool)} strategies will be checked for each company.")
    _save(run)
    _executor.submit(_work, rid)
    return rid


def resume(rid, retry_failed=False):
    run = _load(rid)
    if not run:
        raise KeyError("Run not found.")
    if run["status"] in ("queued", "running") or is_running():
        raise RuntimeError("A Top 100 run is already going.")
    if run["status"] == "done" and not retry_failed:
        raise ValueError("This run already finished.")
    _runs[rid] = run
    _cancel[rid] = False
    run["_retry_failed"] = bool(retry_failed)
    for c in run["companies"]:                     # a cancelled run can be picked up again
        if c["status"] == "cancelled":
            c["status"] = "queued"
        for st in c["strategies"]:
            if st["status"] == "cancelled":
                st["status"] = "queued"
    run["status"], run["message"] = "queued", "Queued to resume"
    _log(run, "Resuming" + (" and retrying failed items" if retry_failed else "") + ".")
    _save(run)
    _executor.submit(_work, rid)
    return rid


def cancel(rid):
    if rid in _runs and _runs[rid]["status"] in ("queued", "running"):
        _cancel[rid] = True
        return True
    return False


def _load(rid):
    if rid in _runs:
        return _runs[rid]
    return database.get_universe_run(rid)


def get(rid):
    run = _load(rid)
    if not run:
        return None
    out = {k: v for k, v in run.items() if not k.startswith("_")}
    out["counts"] = _counts(run)
    out["elapsed_s"] = round(elapsed(run))
    return out


def recover():
    database.interrupt_universe_runs()


# ------------------------------------------------------------------ the worker
def _work(rid):
    run = _runs[rid]
    run["status"], run["_segment"] = "running", time.monotonic()
    try:
        cfg = run["config"]
        if not run["companies"]:
            _prepare_universe(run, cfg)
        for comp in run["companies"]:
            if _cancel.get(rid):
                break
            if comp["status"] in ("done", "no_active") or (comp["status"] == "failed" and not run.get("_retry_failed")):
                continue
            try:
                _company(run, comp)
            except Exception as exc:                          # a company can never stop the run
                traceback.print_exc()
                comp["status"], comp["error"] = "failed", str(exc)[:300]
                _log(run, f"{comp['name']}: FAILED - {comp['error']}")
            finally:
                run["current"].update(strategy=None)
                gc.collect()                                  # release the price frames and indicator arrays before the next company
                _save(run)
        if _cancel.get(rid):
            for comp in run["companies"]:
                if comp["status"] in ("queued", "scanning", "running"):
                    comp["status"] = "cancelled"
                for s in comp["strategies"]:
                    if s["status"] in ("queued", "running"):
                        s["status"] = "cancelled"
            run["status"], run["message"] = "cancelled", "Cancelled. You can resume it later."
        else:
            run["status"], run["message"] = "done", "Finished"
    except Exception as exc:
        traceback.print_exc()
        run["status"], run["message"] = "failed", f"Run stopped: {exc}"
    run["elapsed_before"] = run.get("elapsed_before", 0) + (time.monotonic() - run["_segment"])
    run["_segment"] = None
    run["current"].update(company=None, strategy=None)
    _log(run, run["message"])
    _save(run)


def _prepare_universe(run, cfg):
    run["message"] = "Selecting the Top 100 companies"
    snap = universe_service.top100()
    if cfg["refresh_universe"] or snap["source"] == "bundled" or snap.get("stale"):
        _log(run, "Refreshing the Top 100 from NSE and Yahoo (this can take a few minutes)")
        snap = universe_service.refresh_live()
    _log(run, f"Universe: {snap['count']} companies, source {snap['source']}, as of {snap.get('as_of')}." + (f" {snap['warning']}" if snap.get("warning") else ""))
    run["universe"] = {k: snap.get(k) for k in ("as_of", "source", "count", "warning", "universe_size", "missing_market_cap")}
    n = cfg["max_companies"]
    run["companies"] = [{"rank": c["rank"], "symbol": c["symbol"], "name": c["name"], "sector": c.get("sector"), "market_cap": c.get("market_cap"), "status": "queued", "error": None,
                         "scan": None, "strategies": []} for c in snap["companies"][:n]]
    _save(run)


def _company(run, comp):
    cfg = run["config"]
    base, data, evaluation = cfg["base"], cfg["data"], cfg["evaluation"]
    interval = base.get("timeframe", "1d")
    run["current"].update(company=comp["name"], strategy=None, active=0, done=0)
    comp["error"] = None
    pool, _ = build_pool(cfg["pool"], base.get("benchmark"))
    if not comp["strategies"] and not comp["scan"]:
        comp["status"] = "scanning"
        run["message"] = f"{comp['name']}: checking which strategies have a buy signal today"
        _scan_company(run, comp, cfg, base, data, interval, pool)
    if comp["status"] == "no_active":
        _log(run, f"{comp['name']}: No Active Strategies")
        return
    todo = [s for s in comp["strategies"] if s["status"] in ("queued", "running") or (s["status"] == "failed" and run.get("_retry_failed"))]
    run["current"].update(active=len(comp["strategies"]), done=sum(s["status"] == "done" for s in comp["strategies"]))
    comp["status"] = "running"
    pool_by_key = {(e["preset"], e["saved_id"]): e for e in pool}
    for s in todo:
        if _cancel.get(run["id"]):
            return
        run["current"]["strategy"] = s["name"]
        run["message"] = f"{comp['name']}: backtesting {s['name']}"
        s["status"], s["error"] = "running", None
        entry = pool_by_key.get((s["preset"], s["saved_id"]))
        if not entry:
            s.update(status="skipped", error="This strategy is no longer available (deleted or renamed).")
            continue
        bid, out_dir = uuid.uuid4().hex[:12], Path(tempfile.mkdtemp(prefix="uni_"))
        try:
            result = execute_backtest({"strategy": _strategy_for(entry, comp["symbol"], base), "data": data, "evaluation": evaluation, "native_chart": False}, bid, out_dir)
            database.save_backtest(bid, f"{s['name']} - {comp['name']}", comp["symbol"], "done", result=result)
            s["windows"] = {r["label"]: _stats(r) for r in result["runs"]}
            s.update(status="done", id=bid)
        except (BacktestError, DataError) as exc:
            database.save_backtest(bid, f"{s['name']} - {comp['name']}", comp["symbol"], "failed", error=str(exc))
            s.update(status="failed", error=str(exc)[:300], id=bid)
        except Exception as exc:
            traceback.print_exc()
            database.save_backtest(bid, f"{s['name']} - {comp['name']}", comp["symbol"], "failed", error=f"Unexpected error: {exc}")
            s.update(status="failed", error=f"Unexpected error: {exc}"[:300], id=bid)
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)        # the interactive native chart is not kept for Top 100 runs: it would fill the disk
        run["current"]["done"] = sum(x["status"] == "done" for x in comp["strategies"])
        _save(run)
    failed = sum(s["status"] == "failed" for s in comp["strategies"])
    comp["status"] = "done"
    _log(run, f"{comp['name']}: {len(comp['strategies'])} active, {sum(s['status'] == 'done' for s in comp['strategies'])} backtested, {failed} failed")


def _scan_company(run, comp, cfg, base, data, interval, pool):
    sym = comp["symbol"]
    fetch_start = warmup_start(data["start"], interval)
    fetch_end = (pd.Timestamp(data["end"]) + timedelta(days=1)).date().isoformat()
    try:
        raw, _ = load_history(sym, fetch_start, fetch_end, interval, data["provider"], data["adjusted"], True)    # fresh once; every backtest below reads the cached copy
        bench = None
        if base.get("benchmark"):
            braw, _ = load_history(base["benchmark"], fetch_start, fetch_end, interval, data["provider"], data["adjusted"], not run.get("_bench_loaded"))
            run["_bench_loaded"] = True
            bench = clean_bt_ohlc(braw)
    except DataError as exc:
        raise BacktestError(str(exc)) from exc
    history = clean_bt_ohlc(raw)
    if interval != "1d":
        history, _ = _drop_unfinished(history, interval, cfg["include_today"])
    if len(history) < 30:
        raise BacktestError(f"Only {len(history)} bars of data, too few to evaluate indicators.")
    entries, invalid = [], 0
    for i, e in enumerate(pool):
        v = validate_strategy(_strategy_for(e, sym, base), benchmark_available=bench is not None)
        if v["valid"]:
            entries.append({"name": e["name"], "section": e["section"], "id": i, "strategy": v["strategy"]})
        else:
            invalid += 1
    rows = scan_rows(history, bench, entries)
    active = [r for r in rows if r["signal"] == "long"]
    cap = cfg["max_active_per_company"]
    if cap:
        active = active[:cap]
    bar = str(history.index[-1])[:10]
    comp["scan"] = {"bar_date": bar, "last_close": round(float(history["Close"].iloc[-1]), 2), "checked": len(entries), "invalid": invalid, "active": len(active), "errors": sum(r["signal"] == "error" for r in rows)}
    comp["strategies"] = [{"name": r["name"], "preset": pool[r["id"]]["preset"], "saved_id": pool[r["id"]]["saved_id"], "section": r["section"], "status": "queued", "error": None, "id": None,
                           "active_since": r.get("active_since"), "limited_history": r.get("limited_history"),
                           "activation": f"ACTIVE: buy conditions true on the {bar} close", "reason": r["summary"], "windows": {}} for r in active]
    comp["status"] = "queued" if active else "no_active"
    _log(run, f"{comp['name']}: {len(entries)} strategies checked, {len(active)} active")
    del history, raw, bench
    _save(run)


# ------------------------------------------------------------------ results
def _num(x):
    return x if isinstance(x, (int, float)) and not (isinstance(x, float) and (np.isnan(x) or np.isinf(x))) else None


def result_rows(run):
    """Flat table: one row per company x strategy that was backtested or failed."""
    rows = []
    mode = run["config"]["evaluation"].get("mode", "single")
    for c in run["companies"]:
        for s in c["strategies"]:
            h = _headline(s.get("windows") or {}, mode)
            rows.append({"company": c["name"], "symbol": c["symbol"], "rank": c["rank"], "sector": c.get("sector"), "strategy": s["name"], "section": s["section"], "status": s["status"],
                         "active_since": s.get("active_since"), "limited_history": s.get("limited_history"),
                         "activation": s["activation"], "error": s.get("error"), "backtest_id": s.get("id"), "bar_date": (c.get("scan") or {}).get("bar_date"),
                         **{k: _num(h.get(k)) if k not in ("start", "end") else h.get(k) for k in ("start", "end", "total_return_pct", "cagr_pct", "win_rate_pct", "n_trades", "max_drawdown_pct", "sharpe",
                                                                                                    "sortino", "profit_factor", "calmar", "avg_winner_pct", "avg_loser_pct", "avg_winner_inr", "avg_loser_inr",
                                                                                                    "avg_trade_pct", "exposure_pct", "buy_hold_pct", "final_equity")}})
    return rows


def summary(run, min_trades=5):
    rows = result_rows(run)
    ok = [r for r in rows if r["status"] == "done"]
    ranked = [r for r in ok if (r["n_trades"] or 0) >= min_trades]
    top = lambda key, rev, n=10: [r for r in sorted([r for r in ranked if r[key] is not None], key=lambda r: r[key], reverse=rev)][:n]
    by = {}
    for r in ranked:
        by.setdefault(r["strategy"], []).append(r)
    med = lambda rs, k: (float(np.median([x[k] for x in rs if x[k] is not None])) if any(x[k] is not None for x in rs) else None)
    cmp_rows = [{"strategy": k, "section": v[0]["section"], "companies": len(v), "median_cagr_pct": med(v, "cagr_pct"), "median_sharpe": med(v, "sharpe"), "median_profit_factor": med(v, "profit_factor"),
                 "median_max_drawdown_pct": med(v, "max_drawdown_pct"), "median_win_rate_pct": med(v, "win_rate_pct"), "median_trades": med(v, "n_trades"),
                 "pct_companies_profitable": round(100 * sum((x["total_return_pct"] or 0) > 0 for x in v) / len(v), 1)} for k, v in by.items()]
    cmp_rows.sort(key=lambda r: (r["median_cagr_pct"] is None, -(r["median_cagr_pct"] or 0)))
    c = _counts(run)
    return {"counts": c, "min_trades": min_trades, "ranked_rows": len(ranked), "best_strategy": cmp_rows[0] if cmp_rows else None, "strategy_comparison": cmp_rows,
            "top_combinations": top("sharpe", True), "rank_cagr": top("cagr_pct", True), "rank_sharpe": top("sharpe", True), "rank_profit_factor": top("profit_factor", True),
            "rank_max_drawdown": sorted([r for r in ranked if r["max_drawdown_pct"] is not None], key=lambda r: abs(r["max_drawdown_pct"]))[:10],
            "no_active": [{"company": x["name"], "symbol": x["symbol"], "rank": x["rank"]} for x in run["companies"] if x["status"] == "no_active"],
            "failed_companies": [{"company": x["name"], "symbol": x["symbol"], "error": x["error"]} for x in run["companies"] if x["status"] == "failed"]}


def export_frames(run, min_trades=5):
    import pandas as pd
    rows = result_rows(run)
    s = summary(run, min_trades)
    companies = [{"Rank": c["rank"], "Company": c["name"], "Symbol": c["symbol"], "Sector": c.get("sector"), "Status": {"no_active": "No Active Strategies"}.get(c["status"], c["status"]),
                  "Strategies checked": (c.get("scan") or {}).get("checked"), "Active": len(c["strategies"]), "Backtested": sum(x["status"] == "done" for x in c["strategies"]),
                  "Failed": sum(x["status"] == "failed" for x in c["strategies"]), "Last bar": (c.get("scan") or {}).get("bar_date"), "Error": c.get("error")} for c in run["companies"]]
    names = {"total_return_pct": "Total return %", "cagr_pct": "CAGR %", "win_rate_pct": "Win rate %", "n_trades": "Trades", "max_drawdown_pct": "Max drawdown %", "sharpe": "Sharpe", "sortino": "Sortino",
             "profit_factor": "Profit factor", "calmar": "Calmar", "avg_winner_pct": "Avg winner %", "avg_loser_pct": "Avg loser %", "avg_winner_inr": "Avg profit per winning trade", "avg_loser_inr": "Avg loss per losing trade",
             "avg_trade_pct": "Avg trade %", "exposure_pct": "Time in market %", "buy_hold_pct": "Buy & hold %", "final_equity": "Final equity", "company": "Company", "symbol": "Symbol", "rank": "Company rank",
             "sector": "Sector", "strategy": "Strategy", "section": "Strategy type", "status": "Status", "activation": "Activation at run time", "error": "Error", "backtest_id": "Backtest ID",
             "active_since": "Entry rules true since (observed)", "limited_history": "Active from first available bar",
             "bar_date": "Signal bar", "start": "Backtest start", "end": "Backtest end"}
    results = pd.DataFrame(rows).rename(columns=names)
    results["Scan ID"] = run["id"]
    results["Universe as of"] = (run.get("universe") or {}).get("as_of")
    results["Evidence"] = ["Low sample" if r.get("n_trades") is not None and r["n_trades"] < 5 else "" for r in rows]
    results["Universe limitation"] = "Current members can introduce survivorship bias."
    comparison = pd.DataFrame(s["strategy_comparison"]).rename(columns={"strategy": "Strategy", "section": "Type", "companies": "Companies", "median_cagr_pct": "Median CAGR %", "median_sharpe": "Median Sharpe",
                                                                         "median_profit_factor": "Median profit factor", "median_max_drawdown_pct": "Median max drawdown %", "median_win_rate_pct": "Median win rate %",
                                                                         "median_trades": "Median trades", "pct_companies_profitable": "% companies profitable"})
    c = s["counts"]
    totals = pd.DataFrame([{"Measure": k, "Value": v} for k, v in [("Companies in the run", c["companies_total"]), ("Companies processed", c["companies_done"]), ("Companies with no active strategies", c["companies_no_active"]),
                                                                    ("Companies failed", c["companies_failed"]), ("Active strategy configurations found", c["active_found"]), ("Successful backtests", c["backtests_ok"]),
                                                                    ("Failed backtests", c["backtests_failed"]), (f"Rankings need at least this many trades", min_trades),
                                                                    ("Universe source", (run.get("universe") or {}).get("source")), ("Universe as of", (run.get("universe") or {}).get("as_of")),
                                                                    ("Backtest window", f"{run['config']['data']['start']} to {run['config']['data']['end']}")]])
    return {"Totals": totals, "Results": results, "Strategy comparison": comparison, "Companies": pd.DataFrame(companies)}
