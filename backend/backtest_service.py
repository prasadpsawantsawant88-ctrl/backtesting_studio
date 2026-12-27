"""Orchestrates one backtest request end to end and returns a JSON-safe result dict."""
import copy
import platform
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import backtesting
import numpy as np
import pandas as pd

from . import market_calendar
from .backtest_engine import BacktestError, clean_bt_ohlc, run_buy_hold, run_window
from .chart_service import indicator_layers, monthly_heatmap, price_series, save_native_plot
from .data_provider import DataError, load_history, warmup_start
from .data_validation import data_quality_report
from .metrics_service import (benchmark_compare, drawdown_episodes, equity_frame, jsonable,
                              native_stats_dict, periodic_returns, risk_analysis, trade_analysis)
from .strategy_schema import validate_strategy
from .trade_explainer import attach_explanations
from .validation_service import EVAL_LABELS, run_warnings, split_windows

APP_VERSION = "0.1.0"
MAX_YEARS = 30
COST_MULTIPLIERS = [0, 1, 2, 4]
TRADE_COLUMNS = ["TradeNo", "Side", "EntryTime", "ExitTime", "EntryBar", "ExitBar", "Size", "EntryPrice", "ExitPrice",
                 "PositionValue", "GrossPnL", "Fees", "SlippageCost", "NetPnL", "ReturnPct", "Duration",
                 "EntrySignal", "ExitSignal", "SL", "TP", "Status", "EntryWhy", "ExitWhy"]


def _trades_records(trades):
    if trades is None or len(trades) == 0:
        return []
    t = trades[TRADE_COLUMNS].copy()
    t["Duration"] = t["Duration"].astype(str)
    t["EntryTime"] = t["EntryTime"].astype(str)
    t["ExitTime"] = t["ExitTime"].astype(str)
    return jsonable(t.to_dict("records"))


def _overview(strat, native, bh_stats, window):
    return {
        "instrument": strat["instrument"], "strategy": strat["name"], "currency": strat["currency"],
        "start": native.get("Start"), "end": native.get("End"), "bars": len(window),
        "starting_capital": strat["initial_capital"], "final_equity": native.get("Equity Final [$]"),
        "net_pnl": (native.get("Equity Final [$]") or 0) - strat["initial_capital"],
        "total_return_pct": native.get("Return [%]"),
        "buy_hold_return_native_pct": native.get("Buy & Hold Return [%]"),
        "buy_hold_return_executable_pct": jsonable(bh_stats["Return [%]"]),
        "annualized_return_pct": native.get("Return (Ann.) [%]"), "cagr_pct": native.get("CAGR [%]"),
        "sharpe": native.get("Sharpe Ratio"), "sortino": native.get("Sortino Ratio"),
        "max_drawdown_pct": native.get("Max. Drawdown [%]"), "n_trades": native.get("# Trades"),
    }


def _cost_sensitivity(strat, history, benchmark, s_idx, e_idx, cancelled):
    rows = []
    for m in COST_MULTIPLIERS:
        if cancelled():
            raise BacktestError("Cancelled by the user.")
        s2 = copy.deepcopy(strat)
        s2["costs"]["commission_rate"] = strat["costs"]["commission_rate"] * m
        s2["costs"]["slippage_rate"] = strat["costs"]["slippage_rate"] * m
        try:
            st = run_window(s2, history, benchmark, s_idx, e_idx)["stats"]
            rows.append(jsonable({"cost_multiplier": m, "commission_rate": s2["costs"]["commission_rate"],
                                  "slippage_rate": s2["costs"]["slippage_rate"], "return_pct": st["Return [%]"],
                                  "sharpe": st["Sharpe Ratio"], "final_equity": st["Equity Final [$]"], "n_trades": st["# Trades"]}))
        except BacktestError as exc:
            rows.append({"cost_multiplier": m, "error": str(exc)})
    return rows


def _build_run(run, strat, history, benchmark, s_idx, e_idx, out_dir, eval_mode, quality, cancelled, native_chart=True):
    stats, window, trades = run["stats"], run["data"], run["trades"]
    explain = attach_explanations(strat, history, benchmark, s_idx, e_idx, trades)
    native = native_stats_dict(stats)
    eq = equity_frame(stats)
    bh = run_buy_hold(strat, window)
    bh_eq = bh["_equity_curve"]["Equity"]
    bench = benchmark_compare(window, benchmark, strat["initial_capital"], eq.index)
    per = periodic_returns(eq, strat["initial_capital"])
    html_path, html_note = save_native_plot(run["bt"], Path(out_dir) / f"native_{run['label']}.html") if native_chart else (
        None, "The interactive native chart is not kept for Top 100 scan runs. Run it again from New backtest to see it.")
    notes = list(run["notes"]) + ([html_note] if html_note else [])
    tf = strat["timeframe"]
    if tf in ("1wk", "1mo"):
        notes.append("Weekly/monthly bars: Sharpe, Sortino and other annualised figures from the native engine assume daily bars (252 per year), so treat them as approximate. The risk section here uses 52 / 12 periods per year.")
    if tf in ("1h", "30m", "15m", "5m", "1m"):
        notes.append("Intraday bars: positions are NOT closed automatically at the end of the session and can be held overnight (with the opening gap). Add an exit rule or a maximum holding period if you want day-trade behaviour.")
    n_trades = int(native.get("# Trades") or 0)
    layers = indicator_layers(strat, history, benchmark, s_idx, e_idx)
    return {
        "label": run["label"], "start": str(window.index[0]), "end": str(window.index[-1]), "bars": len(window),
        "overview": _overview(strat, native, bh, window),
        "native_stats": native,
        "equity": [{"date": str(d), "equity": float(r.Equity), "drawdown_pct": float(r.DrawdownPct)} for d, r in eq.iterrows()],
        "buy_hold_equity": [{"date": str(d), "equity": float(v)} for d, v in bh_eq.items()],
        "benchmark": jsonable(bench),
        "trades": _trades_records(trades),
        "periodic_returns": per, "monthly_heatmap": monthly_heatmap(per["monthly"]),
        "drawdown_episodes": drawdown_episodes(eq),
        "trade_analysis": jsonable(trade_analysis(trades)),
        "risk": jsonable(risk_analysis(eq, trades, stats, strat["initial_capital"], strat["timeframe"])),
        "cost_sensitivity": _cost_sensitivity(strat, history, benchmark, s_idx, e_idx, cancelled),
        "price": price_series(window),
        "overlays": layers[0], "panels": layers[1], "explain": explain,
        "indicators_used": run["nodes_info"]["indicators_used"], "warmup_bars": run["nodes_info"]["warmup_bars"],
        "engine_counters": run["counters"], "notes": notes,
        "warnings": run_warnings(native, n_trades, eval_mode, quality),
        "native_html_path": html_path,
    }


def _prepare(req, progress, force_single=False):
    v = validate_strategy(req["strategy"], benchmark_available=bool(req["strategy"].get("benchmark")))
    if not v["valid"]:
        raise BacktestError("Invalid strategy: " + " | ".join(v["errors"]))
    strat = v["strategy"]
    data_cfg = req.get("data", {})
    eval_cfg = req.get("evaluation", {"mode": "single"})
    eval_mode = "single" if force_single else eval_cfg.get("mode", "single")
    if eval_mode not in EVAL_LABELS:
        raise BacktestError(f"Unknown evaluation mode '{eval_mode}'. Supported now: {sorted(EVAL_LABELS)} (walk-forward comes in a later phase).")
    interval, provider = strat["timeframe"], data_cfg.get("provider", "yfinance")
    start, end = data_cfg.get("start"), data_cfg.get("end")
    if start and end and (pd.Timestamp(end) - pd.Timestamp(start)).days > MAX_YEARS * 366:
        raise BacktestError(f"Date range is limited to {MAX_YEARS} years.")
    if start and end and pd.Timestamp(end) <= pd.Timestamp(start):
        raise BacktestError("End date must be after the start date.")

    progress(5, "Loading price history")
    # Extra history before `start` is used only to warm up indicators; it is never part of the reported results.
    fetch_start = warmup_start(start, interval)
    fetch_end = (pd.Timestamp(end) + timedelta(days=1)).date().isoformat() if end else None
    try:
        raw, meta = load_history(strat["instrument"], fetch_start, fetch_end, interval, provider,
                                 data_cfg.get("adjusted", True), data_cfg.get("refresh", False))
        benchmark = None
        bench_meta = None
        if strat.get("benchmark"):
            benchmark, bench_meta = load_history(strat["benchmark"], fetch_start, fetch_end, interval, provider,
                                                 data_cfg.get("adjusted", True), data_cfg.get("refresh", False))
            benchmark = clean_bt_ohlc(benchmark)
    except DataError as exc:
        raise BacktestError(str(exc)) from exc

    quality = data_quality_report(raw, meta, interval, requested_start=fetch_start)
    history = clean_bt_ohlc(raw)
    if provider == "yfinance" and market_calendar.market_for(strat["instrument"]):
        if len(history) and not market_calendar.bar_is_complete(strat["instrument"], interval, history.index[-1]):
            quality["warnings"].append(f"The bar of {str(history.index[-1])[:10]} was still forming and was left out.")
            history = history.iloc[:-1]
    if end:
        history = history.loc[history.index <= pd.Timestamp(end) + timedelta(hours=23, minutes=59)]
    s_idx = int(history.index.searchsorted(pd.Timestamp(start))) if start else 0
    e_idx = len(history)
    if e_idx - s_idx < 30:
        raise BacktestError(f"Only {e_idx - s_idx} bars fall inside the requested window; at least 30 are needed.")
    if start and (history.index[s_idx] - pd.Timestamp(start)).days > 7:
        quality["warnings"].append(f"Requested start {start} but the first bar in range is {history.index[s_idx].date()}.")

    return dict(v=v, strat=strat, data_cfg=data_cfg, eval_cfg=eval_cfg, eval_mode=eval_mode, meta=meta, bench_meta=bench_meta,
                benchmark=benchmark, quality=quality, history=history, s_idx=s_idx, e_idx=e_idx, fetch_start=fetch_start)


def execute_backtest(req, backtest_id, out_dir, progress=lambda p, m: None, cancelled=lambda: False):
    P = _prepare(req, progress)
    v, strat, data_cfg, eval_cfg, eval_mode, meta, bench_meta = P["v"], P["strat"], P["data_cfg"], P["eval_cfg"], P["eval_mode"], P["meta"], P["bench_meta"]
    benchmark, quality, history, s_idx, e_idx, fetch_start = P["benchmark"], P["quality"], P["history"], P["s_idx"], P["e_idx"], P["fetch_start"]
    windows = [("full", s_idx, e_idx)] if eval_mode == "single" else split_windows(s_idx, e_idx, eval_cfg.get("train", 0.6), eval_cfg.get("val", 0.2))
    runs = []
    for k, (label, a, b) in enumerate(windows):
        if cancelled():
            raise BacktestError("Cancelled by the user.")
        progress(15 + int(75 * k / len(windows)), f"Running {label} window")
        run = run_window(strat, history, benchmark, a, b, label)
        runs.append(_build_run(run, strat, history, benchmark, a, b, out_dir, eval_mode, quality, cancelled,
                               req.get("native_chart", True)))

    progress(95, "Saving results")
    result = {
        "id": backtest_id, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "app_version": APP_VERSION,
        "strategy": strat, "description": v["description"], "strategy_warnings": v["warnings"],
        "request": {"data": data_cfg, "evaluation": eval_cfg},
        "evaluation": {"mode": eval_mode, "label": EVAL_LABELS[eval_mode]},
        "data": {"meta": meta, "benchmark_meta": bench_meta, "quality": quality, "warmup_fetch_start": fetch_start},
        "engine": {"backtesting.py": backtesting.__version__, "pandas": pd.__version__, "numpy": np.__version__,
                   "python": sys.version.split()[0], "platform": platform.platform()},
        "assumptions": {
            "signal_timing": "after completed bar", "fill_timing": "next bar open",
            "commission_rate_per_side": strat["costs"]["commission_rate"], "slippage_rate_per_side": strat["costs"]["slippage_rate"],
            "whole_shares_only": True, "leverage": strat["leverage"], "tick_level_execution": "not modelled (OHLC bars only)",
            "stop_target_note": "Stops/targets are checked against bar high/low; if both fall in one bar the stop is assumed first.",
            "configurations_tested": 1,
        },
        "runs": runs,
    }
    return jsonable(result)


def preview_backtest(req):
    """Quick single-window run for the strategy builder: price, indicators and every buy/sell point.
    Nothing is saved, and none of the heavy extras (cost sensitivity, native chart) are computed."""
    P = _prepare(req, lambda p, m: None, force_single=True)
    strat, history, s_idx, e_idx = P["strat"], P["history"], P["s_idx"], P["e_idx"]
    run = run_window(strat, history, P["benchmark"], s_idx, e_idx, "full")
    native = native_stats_dict(run["stats"])
    explain = attach_explanations(strat, history, P["benchmark"], s_idx, e_idx, run["trades"])
    layers = indicator_layers(strat, history, P["benchmark"], s_idx, e_idx)
    n_trades = int(native.get("# Trades") or 0)
    return jsonable({
        "label": "full", "start": str(run["data"].index[0]), "end": str(run["data"].index[-1]), "bars": len(run["data"]),
        "price": price_series(run["data"]), "overlays": layers[0], "panels": layers[1], "explain": explain, "trades": _trades_records(run["trades"]),
        "overview": {"n_trades": n_trades, "total_return_pct": native.get("Return [%]"), "max_drawdown_pct": native.get("Max. Drawdown [%]"),
                     "win_rate_pct": native.get("Win Rate [%]")},
        "notes": run["notes"], "warnings": run_warnings(native, n_trades, "single", P["quality"]),
        "description": P["v"]["description"], "data_quality_warnings": P["quality"]["warnings"],
        "synthetic": P["meta"].get("provider") == "synthetic_demo",
    })
