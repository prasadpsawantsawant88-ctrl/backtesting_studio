"""Top 100 batch: every Nifty 100 company x the preset strategies switched ON for that company.

How one run works
  1. Read the company list (universe_service) and the ON/OFF switches (database.company_strategies) once, and write
     a plan: one row per company x active strategy, all 'pending'. A company with nothing ON is recorded as
     "No Active Strategies". The switches are only read, never changed, and a later change applies to the next run.
  2. Work through the companies in list order, one at a time. For each company the price history is loaded once
     (the first load downloads it, every strategy after that reads the cached copy). Each active strategy is then
     run by the same execute_backtest() that a single backtest uses, with the run's shared settings (period, capital,
     sizing, costs, benchmark), and saved as an ordinary backtest, so it opens in Backtest Results like any other.
  3. Each row is written as soon as it finishes. A failed strategy or company is recorded with its reason and the
     run moves on. A stopped or crashed run resumes from the rows still pending; finished rows are never re-run.

Sequential by design: backtesting.py is single-threaded CPU work, Yahoo Finance rate-limits parallel downloads, and
the app keeps one SQLite file. Nothing here benefits from a GPU.
"""
import gc
import io
import json
import logging
import statistics
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import database, job_manager, universe_service
from .backtest_engine import BacktestError
from .backtest_service import MAX_YEARS, execute_backtest, fetch_range
from .batch_report_service import MIN_TRADES
from .data_provider import DataError, load_history
from .strategy_presets import PRESET_MAP, PRESETS, build_preset
from .strategy_schema import validate_strategy
from .validation_service import EVAL_LABELS

log = logging.getLogger("backtesting_studio.top100")
_executor = ThreadPoolExecutor(max_workers=1)
_start_lock = threading.Lock()
_live = {}               # run id -> progress of the run this process is executing right now
PRESET_ORDER = {p["id"]: i for i, p in enumerate(PRESETS)}
TOP = 10
STATUS_LABELS = {"pending": "Not run yet", "running": "Running", "done": "Done", "failed": "Failed", "skipped": "Skipped",
                 "no_active": "No Active Strategies"}


# ------------------------------------------------------------------ the company list and its switches
def universe_payload():
    companies = universe_service.load()
    on = database.activation_all()
    return {"info": universe_service.info(), "n_presets": len(PRESETS),
            "companies": [{**c, "active": sorted((p for p in on.get(c["symbol"], []) if p in PRESET_MAP), key=PRESET_ORDER.get)} for c in companies]}


def set_activation(body):
    """body = {symbols: [..] | "all", presets: [..], active: bool, exclusive: bool}. exclusive: exactly these presets ON for those companies."""
    known = {c["symbol"] for c in universe_service.load()}
    symbols = sorted(known) if body.get("symbols") == "all" else list(body.get("symbols") or [])
    presets = list(body.get("presets") or [])
    if not symbols:
        raise ValueError("Choose at least one company.")
    bad_s = [s for s in symbols if s not in known]
    bad_p = [p for p in presets if p not in PRESET_MAP]
    if bad_s:
        raise ValueError(f"Not in the {universe_service.NAME} list: {', '.join(bad_s[:5])}.")
    if bad_p:
        raise ValueError(f"Unknown preset(s): {', '.join(bad_p[:5])}.")
    database.activation_set(symbols, presets, bool(body.get("active", True)), bool(body.get("exclusive", False)))
    return universe_payload()


# ------------------------------------------------------------------ starting, stopping, resuming
def start(body):
    """body = {base: shared settings (timeframe, capital, sizing, costs, leverage, lot size, benchmark), data: {provider, start, end, adjusted, refresh}, evaluation}"""
    base = {k: v for k, v in (body.get("base") or {}).items() if k in job_manager.BASE_KEYS and k != "instrument"}
    data = {k: v for k, v in (body.get("data") or {}).items() if k in ("provider", "start", "end", "adjusted", "refresh")}
    evaluation = body.get("evaluation") or {"mode": "single"}
    if not data.get("start") or not data.get("end"):
        raise ValueError("Choose a start and an end date.")
    if pd.Timestamp(data["end"]) <= pd.Timestamp(data["start"]):
        raise ValueError("The end date must be after the start date.")
    if (pd.Timestamp(data["end"]) - pd.Timestamp(data["start"])).days > MAX_YEARS * 366:
        raise ValueError(f"The date range is limited to {MAX_YEARS} years.")
    if evaluation.get("mode", "single") not in EVAL_LABELS:
        raise ValueError(f"Unknown evaluation mode '{evaluation.get('mode')}'.")
    companies = universe_service.load()
    probe = build_preset("sma_crossover", {}, {})      # check the shared settings once here, not 300 times later
    probe.update(base)
    probe["instrument"] = companies[0]["symbol"]
    v = validate_strategy(probe, benchmark_available=bool(probe.get("benchmark")))
    if not v["valid"]:
        raise ValueError("These settings are not valid: " + " | ".join(v["errors"]))
    on = database.activation_all()
    plan_companies, plan_items = [], []
    for c in companies:
        active = sorted((p for p in on.get(c["symbol"], []) if p in PRESET_MAP), key=PRESET_ORDER.get)
        plan_companies.append({**c, "n_active": len(active)})
        plan_items += [{"symbol": c["symbol"], "preset": p, "seq": k + 1, "strategy": PRESET_MAP[p]["name"]} for k, p in enumerate(active)]
    if not plan_items:
        raise ValueError("No company has a strategy switched ON yet. Tick at least one strategy for at least one company first.")
    with _start_lock:
        _check_idle()
        run_id = "u" + uuid.uuid4().hex[:11]
        config = {"base": base, "data": data, "evaluation": evaluation, "universe": universe_service.info()}
        database.urun_create(run_id, config, data.get("provider") == "synthetic_demo", plan_companies, plan_items)
        _submit(run_id)
    return run_id


def resume(run_id, retry_failed=False):
    with _start_lock:
        run = database.urun_get(run_id)
        if not run:
            raise KeyError("Run not found.")
        _check_idle()
        n = database.urun_reset_for_resume(run_id, retry_failed)
        if n == 0:
            failed = sum(1 for i in database.urun_items(run_id) if i["status"] == "failed")
            raise ValueError("Nothing is left to run: every backtest in this batch has finished." + (f" {failed} failed; use 'Retry failed' to run them again." if failed and not retry_failed else ""))
        database.urun_update(run_id, status="queued", message=f"Resuming: {n} backtests left")
        _submit(run_id)
    return n


def stop(run_id):
    if run_id in _live:
        _live[run_id]["cancel"] = True
        return True
    return False


def _check_idle():
    if _live:
        raise RuntimeError("A Top 100 batch is already running. Wait for it to finish, or stop it first.")
    if any(b["status"] in ("queued", "running") for b in job_manager._batches.values()):
        raise RuntimeError("A multi-strategy batch is running. Wait for it to finish, so two heavy jobs do not run at the same time.")


def _submit(run_id):
    _live[run_id] = {"cancel": False, "symbol": None, "company": None, "seq": None, "strategy": None, "active_found": 0, "completed_in_company": 0,
                     "segment_start": time.monotonic()}
    _executor.submit(_run, run_id)


# ------------------------------------------------------------------ the worker
class _RunError(RuntimeError):
    """Stops the whole run (for example the benchmark cannot be loaded, so every backtest would fail)."""


def _run(run_id):
    live = _live[run_id]
    live["segment_start"] = time.monotonic()
    status, message = "done", "Finished"
    try:
        run = database.urun_get(run_id)
        cfg = run["config"]
        database.urun_update(run_id, status="running", message="Running")
        _load_benchmark(cfg)
        for c in database.urun_companies(run_id):
            if live["cancel"]:
                break
            if c["counts"].get("pending", 0) == 0:          # finished earlier, or No Active Strategies
                continue
            _run_company(run_id, live, cfg, run["synthetic"], c)
            _save_elapsed(run_id, live)
            gc.collect()                                     # release the company's data before the next one
        if live["cancel"]:
            status, message = "stopped", "Stopped. Resume to continue where it left off; finished backtests are kept."
        else:
            n = {}
            for i in database.urun_items(run_id):
                n[i["status"]] = n.get(i["status"], 0) + 1
            message = f"Finished: {n.get('done', 0)} backtests done" + "".join(f", {n[k]} {k}" for k in ("failed", "skipped") if n.get(k))
    except _RunError as exc:
        status, message = "failed", str(exc)
        log.error("Top 100 run %s stopped: %s", run_id, exc)
    except Exception as exc:  # unexpected: keep the traceback in the log; finished rows are safe and the run can resume
        traceback.print_exc()
        status, message = "failed", f"Unexpected error: {exc}. Finished backtests are kept; resume to continue."
    finally:
        try:
            _save_elapsed(run_id, live)
            database.urun_update(run_id, status=status, message=message)
        finally:
            _live.pop(run_id, None)


def _save_elapsed(run_id, live):
    t = time.monotonic()
    run = database.urun_get(run_id)
    if run:
        database.urun_update(run_id, elapsed_s=round((run["elapsed_s"] or 0) + t - live["segment_start"], 1))
    live["segment_start"] = t


def _history(symbol, cfg, refresh):
    base, data = cfg["base"], cfg["data"]
    tf = base.get("timeframe") or "1d"
    return load_history(symbol, *fetch_range(data["start"], data["end"], tf), tf, data.get("provider", "yfinance"), data.get("adjusted", True), refresh)


def _load_benchmark(cfg):
    bench = cfg["base"].get("benchmark")
    if bench:
        try:
            _history(bench, cfg, cfg["data"].get("refresh", False))
        except DataError as exc:
            raise _RunError(f"The benchmark {bench} could not be loaded, so every backtest would fail: {exc} Start a new run with another benchmark, or none.") from exc


def _run_company(run_id, live, cfg, synthetic, c):
    sym = c["symbol"]
    items = [i for i in database.urun_items(run_id, sym) if i["status"] == "pending"]
    live.update(symbol=sym, company=c["name"], seq=c["seq"], strategy=None, active_found=c["n_active"], completed_in_company=c["n_active"] - len(items))
    try:        # prices once per company: this load downloads them, every strategy below reads the cached copy
        _history(sym, cfg, cfg["data"].get("refresh", False))
    except DataError as exc:
        msg = f"Price data could not be loaded: {exc}"
        log.warning("Top 100 run %s, %s: %s", run_id, sym, msg)
        database.urun_company_update(run_id, sym, error=msg)
        for it in items:
            database.urun_item_update(run_id, sym, it["preset"], status="failed", error=msg, finished_at=database.now())
        return
    data = {**cfg["data"], "refresh": False}
    for it in items:
        if live["cancel"]:
            return
        live["strategy"] = it["strategy"]
        _run_item(run_id, live, sym, it, cfg["base"], data, cfg["evaluation"], synthetic)
        live["completed_in_company"] += 1
    live["strategy"] = None


def _run_item(run_id, live, sym, it, base, data, evaluation, synthetic):
    preset = PRESET_MAP.get(it["preset"])
    upd = lambda **f: database.urun_item_update(run_id, sym, it["preset"], **f)
    upd(status="running", started_at=database.now())
    if not preset:
        upd(status="failed", error="This preset no longer exists in the app.", finished_at=database.now())
        return
    if preset.get("needs_benchmark") and not base.get("benchmark"):
        upd(status="skipped", error="Needs a benchmark (for example ^NSEI); set one in the run settings.", finished_at=database.now())
        return
    strat = build_preset(it["preset"], {}, {})
    strat.update(base)                      # the run's period, capital and costs apply to every strategy, as in a multi-strategy batch
    strat["instrument"] = sym
    bid = uuid.uuid4().hex[:12]
    try:
        result = execute_backtest({"strategy": strat, "data": data, "evaluation": evaluation}, bid, job_manager.OUTPUT_ROOT / bid, cancelled=lambda: live["cancel"])
        database.save_backtest(bid, strat["name"], sym, "done", result=result, synthetic=synthetic)
        upd(status="done", backtest_id=bid, windows_json=json.dumps({r["label"]: metrics(r) for r in result["runs"]}), finished_at=database.now())
    except BacktestError as exc:
        if live["cancel"] and "Cancelled" in str(exc):
            upd(status="pending", started_at=None)          # stopped mid-way: runs again on resume
            return
        log.warning("Top 100 run %s, %s / %s failed: %s", run_id, sym, it["preset"], exc)
        upd(status="failed", error=str(exc), finished_at=database.now())
    except Exception as exc:
        traceback.print_exc()
        upd(status="failed", error=f"Unexpected error: {exc}", finished_at=database.now())


def metrics(run):
    """Headline numbers of one window: the multi-strategy batch's set plus the trade averages."""
    m = job_manager._window_stats(run)
    o, ns, ta, bench = run["overview"], run["native_stats"], run["trade_analysis"], run["benchmark"]
    t = ta if ta.get("available") else {}
    m.update(start=run["start"][:10], end=run["end"][:10], sortino=o["sortino"], calmar=ns.get("Calmar Ratio"), volatility_pct=ns.get("Volatility (Ann.) [%]"),
             final_equity=o["final_equity"], net_pnl=o["net_pnl"], avg_trade_pct=ns.get("Avg. Trade [%]"), best_trade_pct=ns.get("Best Trade [%]"),
             worst_trade_pct=ns.get("Worst Trade [%]"), expectancy_pct=ns.get("Expectancy [%]"), avg_win_pct=t.get("avg_winner_pct"), avg_loss_pct=t.get("avg_loser_pct"),
             avg_win_inr=t.get("avg_winner_inr"), avg_loss_inr=t.get("avg_loser_inr"), payoff_ratio=t.get("payoff_ratio"), fees_inr=t.get("total_fees_inr"),
             benchmark_return_pct=bench.get("return_pct") if bench.get("available") else None)
    return m


# ------------------------------------------------------------------ progress
def _company_status(c, live, frontier):
    k = c["counts"]
    if c["n_active"] == 0:          # counts as processed once the run, going down the list in order, has passed it
        return "no_active" if frontier is None or c["seq"] < frontier else "pending"
    if live and live.get("symbol") == c["symbol"]:
        return "running"
    if k.get("pending") or k.get("running"):
        return "pending"
    n, failed = sum(k.values()), k.get("failed", 0)
    return "failed" if failed == n else "partial" if failed else "done"


def status(run_id):
    run = database.urun_get(run_id)
    if not run:
        return None
    live = _live.get(run_id)
    st = run["status"]
    if st in ("queued", "running") and not live:
        st = "interrupted"                           # the app was restarted while this run was going
    comps = database.urun_companies(run_id)
    unfinished = [c["seq"] for c in comps if c["counts"].get("pending") or c["counts"].get("running")]
    frontier = min(unfinished) if unfinished else None          # the first company in list order the run has not finished
    t = {k: 0 for k in ("pending", "running", "done", "failed", "skipped")}
    rows = []
    for c in comps:
        for k, n in c["counts"].items():
            t[k] = t.get(k, 0) + n
        rows.append({"seq": c["seq"], "symbol": c["symbol"], "name": c["name"], "industry": c["industry"], "n_active": c["n_active"], "error": c["error"],
                     "status": _company_status(c, live, frontier), **{k: c["counts"].get(k, 0) for k in ("done", "failed", "skipped")}})
    total = sum(t.values())
    processed = t["done"] + t["failed"] + t["skipped"]
    completed = sum(1 for r in rows if r["status"] in ("done", "partial", "failed", "no_active"))
    cur = None
    if live and live["symbol"]:
        cur = {k: live[k] for k in ("symbol", "company", "seq", "strategy", "active_found", "completed_in_company")}
    return {"id": run_id, "created_at": run["created_at"], "status": st, "message": run["message"], "synthetic": run["synthetic"], "config": run["config"],
            "elapsed_s": round((run["elapsed_s"] or 0) + (time.monotonic() - live["segment_start"] if live else 0), 1),
            "percent": round(100 * processed / total, 1) if total else 100.0, "current": cur, "stop_requested": bool(live and live["cancel"]),
            "totals": {"companies": len(rows), "companies_completed": completed, "companies_remaining": len(rows) - completed,
                       "no_active": sum(1 for r in rows if r["status"] == "no_active"), "active_configs": total, "processed": processed,
                       "done": t["done"], "failed": t["failed"], "skipped": t["skipped"], "pending": t["pending"] + t["running"]},
            "resumable": st in ("stopped", "interrupted", "failed") and t["pending"] + t["running"] > 0,
            "retryable": st not in ("queued", "running") and t["failed"] > 0, "companies": rows}


def list_runs():
    out = []
    for r in database.urun_list():
        if r["status"] in ("queued", "running") and r["id"] not in _live:
            r["status"] = "interrupted"
        out.append(r)
    return out


# ------------------------------------------------------------------ results, rankings and summary
def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def result_rows(run_id, window=None):
    """-> (run, rows, window, windows). One row per company x strategy; companies with nothing ON give one 'no_active' row."""
    run = database.urun_get(run_id)
    if not run:
        raise KeyError("Run not found.")
    items = database.urun_items(run_id)
    labels = list(dict.fromkeys(lab for it in items for lab in it["windows"]))
    default = "Validation" if "Validation" in labels else (labels[0] if labels else None)
    window = window if window in labels else default
    by_sym = {}
    for it in items:
        by_sym.setdefault(it["symbol"], []).append(it)
    rows = []
    for c in database.urun_companies(run_id):
        head = {"seq": c["seq"], "symbol": c["symbol"], "company": c["name"], "industry": c["industry"]}
        if c["n_active"] == 0:
            rows.append({**head, "preset": None, "strategy": None, "section": None, "status": "no_active", "active_at_run": None, "backtest_id": None, "error": "No Active Strategies"})
            continue
        for it in sorted(by_sym.get(c["symbol"], []), key=lambda i: i["seq"]):
            m = it["windows"].get(window) or {}
            rows.append({**head, "preset": it["preset"], "strategy": it["strategy"], "section": PRESET_MAP.get(it["preset"], {}).get("section"), "status": it["status"],
                         "active_at_run": it["active_at_run"], "backtest_id": it["backtest_id"], "error": it["error"], "window": window if m else None, **m})
    return run, rows, window, labels


def _float(f, k):
    v = f.get(k)
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ValueError(f"Filter '{k}' must be a number.")


def filter_rows(rows, f):
    """Filters: company (text in name or symbol), strategy (preset id), status, min_cagr, min_sharpe, min_win_rate, max_drawdown (largest allowed, as a positive %)."""
    q = (f.get("company") or "").strip().lower()
    preset, st = f.get("strategy") or "", f.get("status") or ""
    lo = {"cagr_pct": _float(f, "min_cagr"), "sharpe": _float(f, "min_sharpe"), "win_rate_pct": _float(f, "min_win_rate")}
    max_dd = _float(f, "max_drawdown")
    out = []
    for r in rows:
        if q and q not in r["symbol"].lower() and q not in r["company"].lower():
            continue
        if (preset and r["preset"] != preset) or (st and r["status"] != st):
            continue
        if any(v is not None and not (_num(r.get(k)) and r[k] >= v) for k, v in lo.items()):
            continue
        if max_dd is not None and not (_num(r.get("max_drawdown_pct")) and abs(r["max_drawdown_pct"]) <= max_dd):
            continue
        out.append(r)
    return out


def _top(pool, key, desc=True, n=TOP, absval=False):
    val = (lambda r: abs(r[key])) if absval else (lambda r: r[key])
    return sorted([r for r in pool if _num(r.get(key))], key=val, reverse=desc)[:n]


def _median(vals):
    v = [x for x in vals if _num(x)]
    return round(statistics.median(v), 2) if v else None


def strategy_comparison(rows):
    by = {}
    for r in rows:
        if r["preset"]:
            by.setdefault(r["preset"], []).append(r)
    out = []
    for p, rs in by.items():
        done = [r for r in rs if r["status"] == "done" and r.get("window")]
        traded = [r for r in done if (r.get("n_trades") or 0) > 0]
        prof = [r for r in traded if _num(r.get("total_return_pct")) and r["total_return_pct"] > 0]
        wr = [r["win_rate_pct"] for r in traded if _num(r.get("win_rate_pct"))]
        out.append({"preset": p, "strategy": rs[0]["strategy"], "section": rs[0]["section"], "companies": len(rs), "backtested": len(done), "traded": len(traded),
                    "failed": sum(1 for r in rs if r["status"] == "failed"), "profitable": len(prof), "profitable_pct": round(100 * len(prof) / len(traded), 1) if traded else None,
                    "median_cagr_pct": _median(r.get("cagr_pct") for r in traded), "median_sharpe": _median(r.get("sharpe") for r in traded),
                    "median_profit_factor": _median(r.get("profit_factor") for r in traded),
                    "median_max_drawdown_pct": _median(abs(r["max_drawdown_pct"]) for r in traded if _num(r.get("max_drawdown_pct"))),
                    "avg_win_rate_pct": round(sum(wr) / len(wr), 1) if wr else None})
    out.sort(key=lambda s: (s["median_cagr_pct"] is None, -(s["median_cagr_pct"] or 0)))
    return out


def summary(run_id, window=None, filters=None):
    """Everything the results screen shows. `totals` always covers the whole run; rankings, comparison and rows follow the filters."""
    st = status(run_id)
    if not st:
        raise KeyError("Run not found.")
    run, rows, window, windows = result_rows(run_id, window)
    shown = filter_rows(rows, filters or {})
    traded = [r for r in shown if r["status"] == "done" and r.get("window") and (r.get("n_trades") or 0) > 0]
    comparison = strategy_comparison(shown)
    best = next((s for s in comparison if s["traded"] and s["median_cagr_pct"] is not None), None)
    return {"run": {k: st[k] for k in ("id", "status", "message", "synthetic", "created_at", "config", "elapsed_s")}, "window": window, "windows": windows,
            "totals": {**st["totals"], "companies_processed": st["totals"]["companies_completed"]},
            "rows": shown, "n_rows": len(rows), "min_trades": MIN_TRADES, "best_strategy": best,
            "strategies": sorted({(r["preset"], r["strategy"]) for r in rows if r["preset"]}, key=lambda x: PRESET_ORDER.get(x[0], 9999)),
            "best_combos": _top([r for r in traded if r["n_trades"] >= MIN_TRADES], "cagr_pct"),
            "rankings": {"cagr": _top(traded, "cagr_pct"), "sharpe": _top(traded, "sharpe"), "profit_factor": _top(traded, "profit_factor"),
                         "max_drawdown": _top(traded, "max_drawdown_pct", desc=False, absval=True)},
            "strategy_comparison": comparison,
            "notes": [f"Rankings use only backtests that made at least one trade; 'best combinations' also need at least {MIN_TRADES} trades.",
                      f"You tested {len([r for r in rows if r['preset']])} company x strategy pairs on the same period, so the best ones are partly luck (selection bias). "
                      "Check them on a later period before trusting them. Historical research only, not investment advice."]}


# ------------------------------------------------------------------ export (CSV and Excel)
EXPORT_COLS = [("seq", "#"), ("company", "Company"), ("symbol", "Symbol"), ("industry", "Industry"), ("strategy", "Strategy"), ("preset", "Preset ID"), ("section", "Type"),
               ("status", "Status"), ("active_at_run", "Active when run"), ("window", "Window"), ("start", "Backtest start"), ("end", "Backtest end"),
               ("total_return_pct", "Total return %"), ("cagr_pct", "CAGR %"), ("win_rate_pct", "Win rate %"), ("n_trades", "Trades"), ("max_drawdown_pct", "Max drawdown %"),
               ("sharpe", "Sharpe"), ("sortino", "Sortino"), ("calmar", "Calmar"), ("profit_factor", "Profit factor"),
               ("avg_win_inr", "Avg profit per winning trade (INR)"), ("avg_loss_inr", "Avg loss per losing trade (INR)"), ("avg_win_pct", "Avg winning trade %"),
               ("avg_loss_pct", "Avg losing trade %"), ("avg_trade_pct", "Avg trade %"), ("best_trade_pct", "Best trade %"), ("worst_trade_pct", "Worst trade %"),
               ("expectancy_pct", "Expectancy %"), ("payoff_ratio", "Payoff ratio"), ("exposure_pct", "Time in market %"), ("volatility_pct", "Volatility (ann.) %"),
               ("buy_hold_pct", "Buy & hold, same costs %"), ("benchmark_return_pct", "Benchmark return %"), ("final_equity", "Final equity (INR)"), ("net_pnl", "Net P&L (INR)"),
               ("fees_inr", "Fees (INR)"), ("backtest_id", "Backtest ID"), ("error", "Reason, if not run")]


def _frame(rows, cols=EXPORT_COLS):
    recs = [{label: (STATUS_LABELS.get(r.get(k), r.get(k)) if k == "status" else r.get(k)) for k, label in cols} for r in rows]
    return pd.DataFrame(recs, columns=[label for _, label in cols])


def export(run_id, fmt="csv", window=None, filters=None):
    """-> (bytes, media type, file name). Rows follow the filters, like the results table."""
    s = summary(run_id, window, filters)
    stem = f"top100_{run_id}" + (f"_{s['window']}" if s["window"] and s["window"] != "full" else "")
    if fmt == "csv":
        return _frame(s["rows"]).to_csv(index=False).encode("utf-8-sig"), "text/csv", f"{stem}.csv"
    if fmt != "xlsx":
        raise ValueError("format must be csv or xlsx.")
    rank = [{"Ranking": label, "Rank": i, "Company": r["company"], "Symbol": r["symbol"], "Strategy": r["strategy"], "CAGR %": r.get("cagr_pct"), "Sharpe": r.get("sharpe"),
             "Profit factor": r.get("profit_factor"), "Max drawdown %": r.get("max_drawdown_pct"), "Trades": r.get("n_trades"), "Backtest ID": r["backtest_id"]}
            for key, label in (("cagr", "By CAGR"), ("sharpe", "By Sharpe ratio"), ("profit_factor", "By profit factor"), ("max_drawdown", "By max drawdown (smallest first)"))
            for i, r in enumerate(s["rankings"][key], 1)]
    comp = [{"Strategy": c["strategy"], "Type": c["section"], "Companies": c["companies"], "Backtested": c["backtested"], "Made trades": c["traded"], "Failed": c["failed"],
             "Profitable": c["profitable"], "Profitable %": c["profitable_pct"], "Median CAGR %": c["median_cagr_pct"], "Median Sharpe": c["median_sharpe"],
             "Median profit factor": c["median_profit_factor"], "Median max drawdown %": c["median_max_drawdown_pct"], "Average win rate %": c["avg_win_rate_pct"]} for c in s["strategy_comparison"]]
    not_run = [r for r in s["rows"] if r["status"] != "done"]
    cfg, t = s["run"]["config"], s["totals"]
    setting = [("Run ID", run_id), ("Created", s["run"]["created_at"]), ("Status", s["run"]["status"]), ("Companies", f"{cfg['universe']['name']} ({t['companies']}), list file updated {cfg['universe']['updated_at']}"),
               ("Period", f"{cfg['data']['start']} to {cfg['data']['end']}"), ("Bar size", cfg["base"].get("timeframe") or "1d"), ("Data provider", cfg["data"].get("provider", "yfinance")),
               ("Evaluation", cfg["evaluation"].get("mode", "single") + (f" (results shown for the '{s['window']}' window)" if s["window"] else "")),
               ("Starting capital", cfg["base"].get("initial_capital", "app default")), ("Costs per side", json.dumps(cfg["base"].get("costs", "app default"))),
               ("Position sizing", json.dumps(cfg["base"].get("position_sizing", "app default"))), ("Benchmark", cfg["base"].get("benchmark") or "none"),
               ("Active strategy configurations", t["active_configs"]), ("Backtests done", t["done"]), ("Failed", t["failed"]), ("Skipped", t["skipped"]),
               ("Not run yet", t["pending"]), ("Companies with No Active Strategies", t["no_active"]), ("Note", s["notes"][1])]
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        sheets = (("Results", _frame(s["rows"])), ("Strategy comparison", pd.DataFrame(comp)), ("Rankings", pd.DataFrame(rank)),
                  ("Not run", _frame(not_run, [c for c in EXPORT_COLS if c[0] in ("seq", "company", "symbol", "strategy", "status", "error")])),
                  ("Run settings", pd.DataFrame(setting, columns=["Setting", "Value"])))
        for name, df in sheets:
            (df if len(df) else pd.DataFrame([{"note": "nothing to show"}])).to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            ws.freeze_panes = "A2"
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value)) if c.value is not None else 0 for c in col[:200]) + 2))
    return out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{stem}.xlsx"
