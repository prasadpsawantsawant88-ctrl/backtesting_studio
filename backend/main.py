"""FastAPI app. Run:  uvicorn backend.main:app --reload   (from the project root)

Research and backtesting only: there is no broker connection and no order routing anywhere in this code base.
"""
import io
import json
import re
import threading
from pathlib import Path

import backtesting
import pandas as pd
from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import universe_run_service, universe_service, batch_report_service, signal_service, database, export_service, job_manager, report_service
from . import market_calendar, monitor_service
from .data_provider import INTERVALS, PROVIDERS, DataError, load_history, warmup_start
from .data_validation import data_quality_report
from .indicators import catalog_for_api
from .strategy_presets import build_preset, presets_for_api
from .strategy_schema import SCHEMA_VERSION, ZERO_OK_PARAMS, validate_strategy

ROOT = Path(__file__).resolve().parent.parent
ASSETS = json.loads((ROOT / "data" / "assets_seed.json").read_text())

app = FastAPI(title="Backtesting Studio", version="0.1.0")
from .workspace_api import router as workspace_router
# Keep local endpoints visible to route audits across FastAPI versions.
app.router.routes.extend(workspace_router.routes)
database.init_db()
universe_run_service.recover()
monitor_service.start_scheduler()       # background monitor refresh; does nothing unless switched on in Preferences


# ---------------- assets & data ----------------
@app.get("/api/health")
def health():
    """Lets launch.py tell this app apart from anything else using the port."""
    return {"app": "backtesting-studio"}


@app.get("/api/assets/search")
def search_assets(q: str = "", type: str = "", sector: str = "", exchange: str = "", market: str = "", live: bool = False):
    ql = q.strip().lower()
    hits = [a for a in ASSETS
            if (not ql or ql in a["symbol"].lower() or ql in a["name"].lower())
            and (not type or a["type"] == type) and (not sector or a["sector"] == sector)
            and (not exchange or a["exchange"] == exchange) and (not market or a["market"] == market)]
    live_hits = []
    if live and len(ql) >= 2:
        try:
            import yfinance as yf
            for r in (yf.Search(q, max_results=15).quotes or []):
                if not any(h["symbol"] == r.get("symbol") for h in hits):
                    live_hits.append({"symbol": r.get("symbol"), "name": r.get("shortname") or r.get("longname") or "", "exchange": r.get("exchDisp", ""),
                                      "type": str(r.get("quoteType", "")).lower(), "sector": r.get("sector", ""), "market": "", "tradable": None,
                                      "note": "Live provider search result; check the instrument type before treating it as tradable."})
        except Exception as exc:
            live_hits = []
            return {"results": hits[:100], "live_error": f"Live search unavailable ({type(exc).__name__}). Showing the built-in list only: you can still type any Yahoo symbol, e.g. NSE stocks end in .NS (TATAMOTORS.NS).", "facets": _facets()}
    return {"results": (hits + live_hits)[:100], "facets": _facets()}


def _facets():
    f = lambda k: sorted({a[k] for a in ASSETS})
    return {"type": f("type"), "sector": f("sector"), "exchange": f("exchange"), "market": f("market")}


@app.get("/api/assets/{symbol:path}/metadata")
def asset_metadata(symbol: str):
    for a in ASSETS:
        if a["symbol"].lower() == symbol.lower():
            return {**a, "in_catalogue": True}
    return {"symbol": symbol, "name": symbol, "in_catalogue": False, "tradable": None,
            "note": "Custom symbol: passed to the data provider as typed. Verify what it represents (stock, index, ETF, futures) before use."}


@app.get("/api/assets/{symbol:path}/history")
def asset_history(symbol: str, start: str | None = None, end: str | None = None, interval: str = "1d",
                  provider: str = "yfinance", adjusted: bool = True, refresh: bool = False):
    try:
        df, meta = load_history(symbol, start, end, interval, provider, adjusted, refresh)
    except DataError as exc:
        raise HTTPException(422, str(exc))
    q = data_quality_report(df, meta, interval, requested_start=start)
    tail = df.tail(1500)
    return {"meta": meta, "quality": q, "rows": [{"date": str(d), "close": float(r.Close)} for d, r in tail.iterrows()],
            "rows_note": f"Showing the last {len(tail)} of {len(df)} bars." if len(df) > len(tail) else ""}


@app.get("/api/indicators/catalog")
def indicators_catalog():
    return catalog_for_api()


@app.get("/api/settings")
def settings():
    return {"providers": sorted(PROVIDERS), "intervals": sorted(INTERVALS), "schema_version": SCHEMA_VERSION,
            "backtesting.py": backtesting.__version__, "live_trading": False,
            "notes": ["yfinance is a convenient research source, not an execution-grade feed.",
                      "synthetic_demo is random data for testing the interface only."]}


@app.get("/api/watchlist")
def watchlist():
    return database.watchlist_get()


@app.post("/api/watchlist/{symbol:path}")
def watchlist_add(symbol: str):
    database.watchlist_set(symbol, True)
    return database.watchlist_get()


@app.delete("/api/watchlist/{symbol:path}")
def watchlist_remove(symbol: str):
    database.watchlist_set(symbol, False)
    return database.watchlist_get()


# ---------------- strategies ----------------
@app.get("/api/strategies/presets")
def presets():
    return presets_for_api()


@app.post("/api/strategies/from-preset")
def from_preset(body: dict = Body(...)):
    try:
        strat = build_preset(body["preset"], body.get("params"), body.get("overrides"))
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc))
    return {"strategy": strat, **validate_strategy(strat, benchmark_available=True)}


@app.post("/api/strategies/validate")
def validate(body: dict = Body(...)):
    strat = body.get("strategy", body)
    return validate_strategy(strat, benchmark_available=bool(strat.get("benchmark")))


@app.post("/api/strategies")
def save_strategy(body: dict = Body(...)):
    v = validate_strategy(body, benchmark_available=bool(body.get("benchmark")))
    if not v["valid"]:
        raise HTTPException(422, {"errors": v["errors"]})
    return database.save_strategy(v["strategy"]["name"], v["strategy"])


@app.get("/api/strategies")
def list_strategies():
    return database.list_strategies()


@app.post("/api/strategies/preview")
def preview(body: dict = Body(...)):
    """Run the strategy once on the chosen data and return price, indicators and every buy/sell point. Not saved."""
    from .backtest_service import preview_backtest
    from .backtest_engine import BacktestError
    if len(json.dumps(body)) > 200_000:
        raise HTTPException(413, "Request too large.")
    try:
        return preview_backtest(body)
    except BacktestError as exc:
        raise HTTPException(422, str(exc))


@app.post("/api/indicators/series")
def indicator_series(body: dict = Body(...)):
    """Any catalogue indicator for the chart, calculated on the same data and cut to the chart's date range.
    Uses only bars up to the range end, so nothing after it can influence a value."""
    import pandas as pd
    from datetime import timedelta
    from .backtest_engine import clean_bt_ohlc
    from .indicators import CATALOG, compute_indicator
    ind = body.get("indicator") or {}
    name = ind.get("name")
    if name not in CATALOG:
        raise HTTPException(422, f"Unknown indicator '{name}'.")
    spec = CATALOG[name]
    params = {**spec["params"], **(ind.get("params") or {})}
    for k, v in params.items():
        if k not in spec["params"] or not isinstance(v, (int, float)) or not ((0 < v <= 1000) or (v == 0 and k in ZERO_OK_PARAMS)):
            raise HTTPException(422, f"Parameter '{k}' must be a positive number up to 1000.")
    data, interval = body.get("data") or {}, body.get("timeframe", "1d")
    symbol, start, end = body.get("instrument"), body.get("start"), body.get("end")
    if not symbol or not start or not end:
        raise HTTPException(422, "instrument, start and end are required.")
    # Fetch exactly the range the original run fetched (data.start/end), so values match the prices on screen.
    f_start, f_end = data.get("start") or start, data.get("end") or end
    fetch_start = warmup_start(f_start, interval)
    fetch_end = (pd.Timestamp(f_end) + timedelta(days=1)).date().isoformat()
    try:
        raw, _ = load_history(symbol, fetch_start, fetch_end, interval,
                              data.get("provider", "yfinance"), data.get("adjusted", True), False)
        bench = None
        if spec.get("needs_benchmark"):
            if not body.get("benchmark"):
                raise HTTPException(422, f"'{name}' needs a benchmark. Set one in the strategy first.")
            bench = clean_bt_ohlc(load_history(body["benchmark"], fetch_start, fetch_end, interval,
                                               data.get("provider", "yfinance"), data.get("adjusted", True), False)[0])
    except DataError as exc:
        raise HTTPException(422, str(exc))
    hist = clean_bt_ohlc(raw)
    hist = hist.loc[hist.index <= pd.Timestamp(end) + timedelta(hours=23, minutes=59)]     # nothing after the chart's end is used
    if spec.get("needs_volume") and hist["Volume"].abs().sum() == 0:
        raise HTTPException(422, f"'{name}' needs volume data, which this instrument does not have.")
    try:
        y = compute_indicator(hist, name, params, bench).replace([float("inf"), float("-inf")], float("nan"))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    y = y.loc[(y.index >= pd.Timestamp(start)) & (y.index <= pd.Timestamp(end) + timedelta(hours=23, minutes=59))]
    vals = ",".join(f"{v:g}" for v in params.values())
    return {"name": name, "label": f"{name}({vals})" if vals else name, "overlay": bool(spec.get("overlay") or spec.get("pattern")), "marker": spec.get("pattern"),
            "x": [str(d) for d in y.index], "y": [None if pd.isna(v) else float(v) for v in y.to_numpy()]}


@app.get("/api/strategies/{sid}")
def get_strategy(sid: int):
    s = database.get_strategy(sid)
    if not s:
        raise HTTPException(404, "Strategy not found.")
    return s


# ---------------- backtests ----------------
@app.post("/api/backtests")
def start_backtest(body: dict = Body(...)):
    if "strategy" not in body:
        raise HTTPException(422, "Body must contain 'strategy'.")
    if len(json.dumps(body)) > 200_000:
        raise HTTPException(413, "Request too large.")
    try:
        return {"id": job_manager.submit(body)}
    except RuntimeError as exc:
        raise HTTPException(429, str(exc))


@app.post("/api/backtests/batch")
def start_batch(body: dict = Body(...)):
    """Run many strategies on the same asset, period, capital and costs. Each one becomes its own saved backtest."""
    if len(json.dumps(body)) > 2_000_000:
        raise HTTPException(413, "Request too large.")
    try:
        return {"id": job_manager.submit_batch(body)}
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(429, str(exc))


@app.get("/api/batches/{bid}")
def batch_status(bid: str):
    b = job_manager.batch_status(bid)
    if not b:
        raise HTTPException(404, "Batch not found (batches of synthetic-data runs are not kept after a restart).")
    return b


@app.post("/api/batches/{bid}/cancel")
def batch_cancel(bid: str):
    return {"cancelled": job_manager.cancel_batch(bid)}


# ---------------- Top 100 universe run ----------------
@app.get("/api/universe/top100")
def universe_top100():
    """The current Top 100 list (cache or bundled; never blocks on the network)."""
    return {**universe_service.top100(), "refresh": universe_service.status()}


@app.post("/api/universe/refresh")
def universe_refresh():
    """Start a live refresh (NSE Nifty 500 list + Yahoo market caps) in the background; poll /api/universe/top100 for its status."""
    if universe_service.status()["state"] == "running":
        raise HTTPException(409, "A refresh is already running.")
    threading.Thread(target=universe_service.refresh_live, daemon=True).start()
    return universe_service.status()


@app.post("/api/universe/runs")
def universe_start(body: dict):
    try:
        return {"id": universe_run_service.start(body)}
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc.args[0]))
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))


@app.get("/api/universe/runs")
def universe_list():
    return database.list_universe_runs()


@app.get("/api/universe/runs/{rid}")
def universe_get(rid: str):
    r = universe_run_service.get(rid)
    if not r:
        raise HTTPException(404, "Run not found.")
    return r


@app.post("/api/universe/runs/{rid}/cancel")
def universe_cancel(rid: str):
    return {"cancelled": universe_run_service.cancel(rid)}


@app.post("/api/universe/runs/{rid}/resume")
def universe_resume(rid: str, retry_failed: bool = False):
    try:
        return {"id": universe_run_service.resume(rid, retry_failed)}
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0]))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))


@app.get("/api/universe/runs/{rid}/results")
def universe_results(rid: str, min_trades: int = 5):
    run = universe_run_service.get(rid)
    if not run:
        raise HTTPException(404, "Run not found.")
    return {"rows": universe_run_service.result_rows(run), "summary": universe_run_service.summary(run, min_trades)}


@app.get("/api/universe/runs/{rid}/export")
def universe_export(rid: str, format: str = "xlsx", min_trades: int = 5):
    run = universe_run_service.get(rid)
    if not run:
        raise HTTPException(404, "Run not found.")
    frames = universe_run_service.export_frames(run, min_trades)
    if format == "csv":
        return Response(frames["Results"].to_csv(index=False), media_type="text/csv", headers=_cd(f"top100_{rid}_results.csv"))
    if format == "xlsx":
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            for name, df in frames.items():
                df.to_excel(xw, sheet_name=name, index=False)
                ws = xw.sheets[name]
                ws.freeze_panes = "A2"
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value)) if c.value is not None else 0 for c in col[:200]) + 2))
        return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=_cd(f"top100_{rid}.xlsx"))
    raise HTTPException(422, "format must be csv or xlsx.")


@app.get("/api/batches/{bid}/signals")
def batch_signals(bid: str, include_today: bool = False):
    """Which strategies of this batch have an entry signal on the latest completed bar (fresh data, same rules)."""
    try:
        return signal_service.scan(bid, include_today)
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0]))
    except (ValueError, DataError) as exc:
        raise HTTPException(422, str(exc))


@app.get("/api/batches/{bid}/report")
def batch_report(bid: str, format: str = "pdf", window: str | None = None):
    """Multi-strategy report: overall, best, worst and every strategy in detail (pdf), or the same numbers and all trades (xlsx)."""
    if not job_manager.batch_status(bid):
        raise HTTPException(404, "Batch not found.")
    try:
        if format == "pdf":
            return Response(batch_report_service.pdf_bytes(bid, window), media_type="application/pdf", headers=_cd(f"batch_{bid}_report.pdf"))
        if format == "xlsx":
            return Response(batch_report_service.xlsx_bytes(bid, window), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=_cd(f"batch_{bid}.xlsx"))
    except KeyError as exc:
        raise HTTPException(422, str(exc.args[0]))
    raise HTTPException(422, "format must be pdf or xlsx.")


@app.get("/api/backtests")
def list_backtests():
    return database.list_backtests()


@app.get("/api/backtests/{bid}/status")
def backtest_status(bid: str):
    s = job_manager.status(bid)
    if not s:
        raise HTTPException(404, "Backtest not found.")
    return s


@app.post("/api/backtests/{bid}/cancel")
def backtest_cancel(bid: str):
    return {"cancel_requested": job_manager.cancel(bid)}


def _result(bid):
    row = database.get_backtest(bid)
    if not row:
        raise HTTPException(404, "Backtest not found.")
    if row["status"] != "done":
        raise HTTPException(409, f"Backtest status is '{row['status']}'" + (f": {row['error']}" if row["error"] else "."))
    return row["result"]


def _run(result, label):
    try:
        return export_service.get_run(result, label)
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0]))


@app.get("/api/backtests/{bid}/results")
def backtest_results(bid: str):
    return _result(bid)


@app.get("/api/backtests/{bid}/trades")
def backtest_trades(bid: str, run: str | None = None, side: str = "", outcome: str = "", sort: str = "TradeNo", desc: bool = False):
    trades = list(_run(_result(bid), run)["trades"])
    if side:
        trades = [t for t in trades if t["Side"].lower() == side.lower()]
    if outcome == "winners":
        trades = [t for t in trades if t["NetPnL"] > 0]
    elif outcome == "losers":
        trades = [t for t in trades if t["NetPnL"] < 0]
    if trades and sort in trades[0]:
        trades.sort(key=lambda t: (t[sort] is None, t[sort]), reverse=desc)
    return trades


@app.get("/api/backtests/{bid}/equity")
def backtest_equity(bid: str, run: str | None = None):
    r = _run(_result(bid), run)
    return {"equity": r["equity"], "buy_hold": r["buy_hold_equity"], "benchmark": r["benchmark"]}


@app.get("/api/backtests/{bid}/charts")
def backtest_charts(bid: str, run: str | None = None):
    r = _run(_result(bid), run)
    return {"native_html_available": bool(r["native_html_path"]), "native_html_url": f"/api/reports/{bid}/download?format=html&run={r['label']}",
            "price": r["price"], "monthly_heatmap": r["monthly_heatmap"], "trade_histogram": r["trade_analysis"].get("histogram"),
            "cumulative_pnl": r["trade_analysis"].get("cumulative_pnl")}


@app.delete("/api/backtests")
def clear_backtests():
    """Clear all saved research (every backtest and batch summary). Saved strategies are not touched."""
    return {"deleted": database.clear_backtests()}


@app.delete("/api/backtests/{bid}")
def backtest_delete(bid: str):
    database.delete_backtest(bid)
    return {"deleted": bid}


@app.post("/api/backtests/compare")
def backtest_compare(body: dict = Body(...)):
    """Side-by-side table of saved backtests. It ranks nothing and picks no winner: choosing a winner on the
    same period you report is in-sample selection; use validation/test windows for that."""
    rows = []
    for bid in body.get("ids", [])[:20]:
        res = _result(bid)
        for r in res["runs"]:
            o, ta = r["overview"], r["trade_analysis"]
            sc = {c["cost_multiplier"]: c for c in r["cost_sensitivity"]}
            rows.append({"id": bid, "strategy": o["strategy"], "instrument": o["instrument"], "window": r["label"],
                         "evaluation": res["evaluation"]["mode"], "start": r["start"][:10], "end": r["end"][:10],
                         "total_return_pct": o["total_return_pct"], "cagr_pct": o["cagr_pct"], "sharpe": o["sharpe"],
                         "sortino": o["sortino"], "max_drawdown_pct": o["max_drawdown_pct"], "n_trades": o["n_trades"],
                         "profit_factor": r["native_stats"].get("Profit Factor"), "exposure_pct": r["native_stats"].get("Exposure Time [%]"),
                         "fees_inr": ta.get("total_fees_inr") if ta.get("available") else 0,
                         "benchmark_return_pct": r["benchmark"].get("return_pct") if r["benchmark"].get("available") else None,
                         "buy_hold_executable_pct": o["buy_hold_return_executable_pct"],
                         "return_at_2x_costs_pct": sc.get(2, {}).get("return_pct")})
    return {"rows": rows, "note": "Rows are not ranked. Compare like-for-like windows, and do not pick a winner using the test window."}


@app.post("/api/backtests/optimize")
def backtest_optimize(body: dict = Body(...)):
    raise HTTPException(501, "Parameter optimisation arrives in Phase 3 (bounded grid, random search, walk-forward). "
                             "Until then, compare saved backtests manually and keep the test window untouched.")


@app.get("/api/backtests/{bid}/reports")
def report_list(bid: str):
    res = _result(bid)
    return {"runs": [r["label"] for r in res["runs"]],
            "formats": ["pdf", "xlsx", "csv_zip", "csv", "json", "json_full", "html"],
            "csv_files": list(export_service.frames(res, res["runs"][0]).keys())}


@app.get("/api/reports/{bid}/download")
def report_download(bid: str, format: str = "pdf", run: str | None = None, file: str = "trades"):
    res = _result(bid)
    r = _run(res, run)
    stem = f"backtest_{bid}_{r['label']}"
    try:
        if format == "pdf":
            return Response(report_service.pdf_bytes(res, r), media_type="application/pdf", headers=_cd(f"{stem}.pdf"))
        if format == "xlsx":
            return Response(export_service.xlsx_bytes(res, r), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=_cd(f"{stem}.xlsx"))
        if format == "csv_zip":
            return Response(export_service.csv_zip(res, r), media_type="application/zip", headers=_cd(f"{stem}_csv.zip"))
        if format == "csv":
            safe = re.sub(r"[^a-z_]", "", file)
            return Response(export_service.csv_single(res, r, safe), media_type="text/csv", headers=_cd(f"{stem}_{safe}.csv"))
        if format == "json":
            return Response(export_service.manifest_json(res), media_type="application/json", headers=_cd(f"{stem}_manifest.json"))
        if format == "json_full":
            return Response(json.dumps(res).encode(), media_type="application/json", headers=_cd(f"{stem}_full.json"))
        if format == "html":
            path = r.get("native_html_path")
            if not path or not Path(path).exists():
                raise HTTPException(404, "The native interactive chart was not generated for this run.")
            return FileResponse(path, media_type="text/html")
    except KeyError as exc:
        raise HTTPException(422, str(exc.args[0]))
    raise HTTPException(422, "format must be one of pdf, xlsx, csv_zip, csv, json, json_full, html.")


def _cd(name):
    return {"Content-Disposition": f'attachment; filename="{name}"'}


# ---------------- Currently Using Strategies (monitoring; research only, never places orders) ----------------
def _monitor_call(fn, *a, **k):
    try:
        return fn(*a, **k)
    except monitor_service.Conflict as exc:
        raise HTTPException(409, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0]) if exc.args else "Not found.")
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@app.get("/api/monitors")
def monitors_list(status: str = "active"):
    """Monitored strategies as dashboard rows. status: active | closed | archived | all."""
    st = ("active", "closed", "archived") if status == "all" else tuple(x for x in status.split(",") if x in ("active", "closed", "archived")) or ("active",)
    return monitor_service.rows(st)


@app.get("/api/monitors/summary")
def monitors_summary():
    return monitor_service.summary()


@app.get("/api/monitors/index")
def monitors_index():
    """Active monitors in brief (instrument, preset, strategy hash), so other screens can show 'already monitored'."""
    return monitor_service.index()


@app.get("/api/monitors/journal")
def monitors_journal():
    """Closed and archived strategies: actual exit against the strategy's own exit."""
    return monitor_service.journal()


@app.get("/api/monitors/signals")
def monitors_signals(limit: int = 500):
    from . import database as _db
    return _db.monitor_signals(None, min(max(limit, 1), 2000))


@app.post("/api/monitors/prefill")
def monitors_prefill(body: dict = Body(...)):
    """What the 'Start using strategy' form can fill in by itself: {type: backtest|preset|saved|strategy, backtest_id|preset|saved_id|strategy, instrument}."""
    return _monitor_call(monitor_service.prefill, body)


@app.post("/api/monitors/refresh")
def monitors_refresh(body: dict = Body(default={})):
    """Evaluate all active monitors (or body.ids) on the latest available prices."""
    return monitor_service.refresh(body.get("ids") or None)


@app.post("/api/monitors")
def monitors_create(body: dict = Body(...)):
    if len(json.dumps(body)) > 200_000:
        raise HTTPException(413, "Request too large.")
    return _monitor_call(monitor_service.create, body)


@app.get("/api/monitors/{mid}")
def monitors_detail(mid: str, chart: bool = True):
    return _monitor_call(monitor_service.detail, mid, chart)


@app.patch("/api/monitors/{mid}")
def monitors_update(mid: str, body: dict = Body(...)):
    return _monitor_call(monitor_service.update, mid, body)


@app.post("/api/monitors/{mid}/transactions")
def monitors_transaction(mid: str, body: dict = Body(...)):
    """Change quantity: {kind: add|exit, date, price, quantity, costs, notes}."""
    return _monitor_call(monitor_service.add_transaction, mid, body)


@app.post("/api/monitors/{mid}/close")
def monitors_close(mid: str, body: dict = Body(...)):
    """Record your exit (all or part): {exit_date, exit_price, quantity, reason, costs, followed_signal, notes}. Places no order."""
    return _monitor_call(monitor_service.close, mid, body)


@app.post("/api/monitors/{mid}/archive")
def monitors_archive(mid: str):
    return _monitor_call(monitor_service.archive, mid)


@app.post("/api/monitors/{mid}/restore")
def monitors_restore(mid: str):
    return _monitor_call(monitor_service.archive, mid, True)


@app.get("/api/notifications")
def notifications_list(unread: bool = False):
    return database.notifications_list(unread)


@app.get("/api/notifications/count")
def notifications_count():
    return {"unread": database.notifications_unread()}


@app.post("/api/notifications/read")
def notifications_read(body: dict = Body(default={})):
    """{ids: [..]} marks those read; {} marks all read; {read: false} marks unread."""
    database.notifications_mark(body.get("ids"), bool(body.get("read", True)))
    return {"unread": database.notifications_unread()}


@app.get("/api/preferences")
def preferences_get():
    return monitor_service.preferences()


@app.put("/api/preferences")
def preferences_put(body: dict = Body(...)):
    return _monitor_call(monitor_service.set_preferences, body)


@app.get("/api/market/status")
def market_status(symbol: str = "^NSEI"):
    """Exchange session (open / closed / holiday) in IST. Prices from Yahoo are delayed, never live."""
    return market_calendar.session_state(symbol)


# ---------------- frontend (static export of the Next.js app: cd frontend && npm run build) ----------------
OUT = ROOT / "frontend" / "out"
if OUT.exists():
    app.mount("/", StaticFiles(directory=OUT, html=True), name="frontend")
else:
    @app.get("/")
    def not_built():
        return JSONResponse({"message": "The frontend is not built yet. Run 'cd frontend && npm install && npm run build', "
                                        "or use 'npm run dev' (port 3000) while this API runs on port 8000.", "api_docs": "/docs"})
