"""Exports are generated from the SAME stored result the UI shows, never recomputed, so they always agree."""
import io
import json
import zipfile
import pandas as pd
from openpyxl.styles import Alignment


def inr(x, dec=2):
    """Indian digit grouping: 135250 -> ₹1,35,250.00 ; negatives as -₹3,250.00."""
    if x is None:
        return "n/a"
    neg = x < 0
    s = f"{abs(x):.{dec}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return ("-" if neg else "") + "₹" + whole + (("." + frac) if dec else "")


def get_run(result, label=None):
    runs = result["runs"]
    if label is None:
        return runs[0]
    for r in runs:
        if r["label"] == label:
            return r
    raise KeyError(f"No run named '{label}'. Available: {[r['label'] for r in runs]}")


from .evidence import research_note

def frames(result, run):
    cur = result["strategy"]["currency"]
    stats = pd.DataFrame([{"Metric": k, "Value": v, "Note": ("value in " + cur) if "[$]" in k else ""} for k, v in run["native_stats"].items()])
    cfg_rows = [{"Setting": "Backtest ID", "Value": result["id"]}, {"Setting": "Run window", "Value": run["label"]},
                {"Setting": "Evaluation", "Value": result["evaluation"]["label"]}]
    s = result["strategy"]
    cfg_rows.append({"Setting": "Evidence", "Value": research_note(result, run)})
    for k in ("name", "preset", "instrument", "benchmark", "timeframe", "mode", "initial_capital", "currency", "leverage",
              "min_cash_reserve_pct", "lot_size"):
        cfg_rows.append({"Setting": k, "Value": s.get(k)})
    for grp, d in (("position_sizing", s["position_sizing"]), ("risk", s["risk"]), ("costs", s["costs"]), ("execution", s["execution"])):
        for k, v in d.items():
            cfg_rows.append({"Setting": f"{grp}.{k}", "Value": v})
    for k, v in result["assumptions"].items():
        cfg_rows.append({"Setting": f"assumption.{k}", "Value": v})
    cfg_rows.append({"Setting": "plain_english", "Value": result["description"]})
    cfg_rows.append({"Setting": "strategy_json", "Value": json.dumps(s)})
    eq = pd.DataFrame(run["equity"])
    per = run["periodic_returns"]
    periodic = pd.concat([pd.DataFrame(per[k]).assign(frequency=k) for k in ("monthly", "quarterly", "annual")], ignore_index=True)
    q = result["data"]["quality"]
    quality = pd.DataFrame([{"Item": k, "Value": json.dumps(v) if isinstance(v, (list, dict)) else v} for k, v in q.items()])
    bench = run["benchmark"]
    bench_df = pd.DataFrame(bench["equity"]) if bench.get("available") else pd.DataFrame([{"note": "No benchmark selected or available."}])
    return {
        "native_statistics": stats, "strategy_configuration": pd.DataFrame(cfg_rows),
        "trades": pd.DataFrame(run["trades"]), "trade_journal": _journal_frame(run), "equity_curve": eq,
        "drawdown_series": eq[["date", "drawdown_pct"]], "drawdown_episodes": pd.DataFrame(run["drawdown_episodes"]),
        "periodic_returns": periodic, "data_quality": quality, "benchmark_comparison": bench_df,
        "cost_sensitivity": pd.DataFrame(run["cost_sensitivity"]),
    }


def csv_zip(result, run):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, df in frames(result, run).items():
            z.writestr(f"{name}.csv", df.to_csv(index=False))
    return buf.getvalue()


def csv_single(result, run, name):
    f = frames(result, run)
    if name not in f:
        raise KeyError(f"Unknown CSV '{name}'. Available: {list(f)}")
    return f[name].to_csv(index=False).encode()


def _steps(reason):
    """The worked arithmetic of every condition, one line per step, PASS / FAIL marked."""
    lines = []
    for it in reason.get("items", []):
        if it.get("worked"):
            lines.append(f"[{'MET' if it['met'] else 'not met'}] {it['text']}")
            lines += ["   " + w["text"] + ("" if w["ok"] is None else "  -> PASS" if w["ok"] else "  -> FAIL") for w in it["worked"]]
    return "\n".join(lines)


def _journal_frame(run):
    """One row per trade: what the rules saw at entry and exit, and what the trade earned."""
    ex = run.get("explain") or {}
    rows, cum = [], 0.0
    for t in run["trades"]:
        cum += t["NetPnL"]
        e = (ex.get(str(t["TradeNo"])) or {}).get("entry") or {}
        x = (ex.get(str(t["TradeNo"])) or {}).get("exit") or {}
        rows.append({
            "Trade": t["TradeNo"], "Side": t["Side"], "Entry signal bar": e.get("signal_date"), "Entry date": t["EntryTime"], "Entry price": t["EntryPrice"],
            "Shares": abs(t["Size"]), "Why entered": e.get("summary") or t.get("EntryWhy"),
            "Entry step by step": _steps(e), "Entry conditions (values)": " | ".join(f"{'MET' if i['met'] else 'not met'}: {i['text']} [{i['values']}]" for i in e.get("items", [])),
            "Exit signal bar": x.get("signal_date"), "Exit date": t["ExitTime"], "Exit price": t["ExitPrice"], "Exit type": t["ExitSignal"],
            "Why exited": x.get("summary") or t.get("ExitWhy"),
            "Exit step by step": _steps(x), "Exit conditions (values)": " | ".join(f"{'MET' if i['met'] else 'not met'}: {i['text']} [{i['values']}]" for i in x.get("items", [])),
            "Gross P&L": t["GrossPnL"], "Fees": t["Fees"], "Slippage cost": t["SlippageCost"], "Net P&L": t["NetPnL"], "Return %": t["ReturnPct"],
            "Duration": t["Duration"], "Cumulative net P&L": round(cum, 2),
        })
    return pd.DataFrame(rows)


def xlsx_bytes(result, run):
    buf = io.BytesIO()
    f = frames(result, run)
    o = run["overview"]
    summary = pd.DataFrame([
        ("Instrument", o["instrument"]), ("Strategy", o["strategy"]), ("Window", f"{run['label']}: {run['start'][:10]} to {run['end'][:10]}"),
        ("Starting capital", inr(o["starting_capital"])), ("Final equity", inr(o["final_equity"])), ("Net P&L", inr(o["net_pnl"])),
        ("Total return [%]", o["total_return_pct"]), ("Buy & hold (native, close-to-close) [%]", o["buy_hold_return_native_pct"]),
        ("Buy & hold (executable, same costs) [%]", o["buy_hold_return_executable_pct"]), ("CAGR [%]", o["cagr_pct"]),
        ("Sharpe", o["sharpe"]), ("Sortino", o["sortino"]), ("Max drawdown [%]", o["max_drawdown_pct"]), ("Trades", o["n_trades"]),
        ("Evaluation", result["evaluation"]["label"]), ("Warnings", " | ".join(run["warnings"])),
        ("Run ID", result["id"]), ("Generated", result["created_at"]), ("Evidence", research_note(result, run)),
    ], columns=["Item", "Value"])
    runs_tab = pd.DataFrame([{"window": r["label"], "start": r["start"][:10], "end": r["end"][:10], **{k: r["overview"][k] for k in
                              ("total_return_pct", "cagr_pct", "sharpe", "max_drawdown_pct", "n_trades", "final_equity")}} for r in result["runs"]])
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="Summary", index=False)
        runs_tab.to_excel(w, sheet_name="All windows", index=False)
        for name, sheet in (("native_statistics", "Full native statistics"), ("strategy_configuration", "Strategy & configuration"),
                            ("trades", "Trades"), ("trade_journal", "Trade journal"), ("equity_curve", "Equity curve"), ("drawdown_episodes", "Drawdowns"),
                            ("periodic_returns", "Periodic returns"), ("data_quality", "Data quality"),
                            ("benchmark_comparison", "Benchmark comparison"), ("cost_sensitivity", "Cost sensitivity")):
            f[name].to_excel(w, sheet_name=sheet, index=False)
        for ws in w.book.worksheets:
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 70)
                if str(col[0].value or "").endswith("step by step"):      # worked arithmetic is multi-line text
                    ws.column_dimensions[col[0].column_letter].width = 90
                    for c in col[1:]:
                        c.alignment = Alignment(wrap_text=True, vertical="top")
    return buf.getvalue()


def manifest_json(result):
    """Machine-readable manifest: everything needed to reproduce the run, without price arrays."""
    slim_runs = [{k: v for k, v in r.items() if k not in ("price", "equity", "buy_hold_equity", "trades", "benchmark", "overlays", "panels")}
                 | {"n_trade_rows": len(r["trades"])} for r in result["runs"]]
    return json.dumps({
        "backtest_id": result["id"], "created_at": result["created_at"], "app_version": result["app_version"],
        "strategy": result["strategy"], "plain_english": result["description"], "instrument": result["strategy"]["instrument"],
        "date_range": {"start": result["runs"][0]["start"], "end": result["runs"][-1]["end"]},
        "data_source": result["data"]["meta"], "benchmark_source": result["data"]["benchmark_meta"], "data_quality": result["data"]["quality"],
        "engine": result["engine"], "initial_capital": result["strategy"]["initial_capital"], "costs": result["strategy"]["costs"],
        "evaluation": result["evaluation"], "assumptions": result["assumptions"], "runs": slim_runs,
        "export_files": ["csv (zip)", "xlsx", "pdf", "html (native chart)", "json (this manifest)", "json_full"],
    }, indent=2, default=str).encode()
