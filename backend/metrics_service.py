"""Derived analytics. Native backtesting.py statistics are kept untouched; everything computed
here (periodic returns, drawdown episodes, trade analytics, risk, benchmark) is a separate section."""
import math
import numpy as np
import pandas as pd

TRADING_DAYS = 252


def jsonable(x):
    """Recursively convert numpy/pandas values to JSON-safe Python (NaN/inf -> None)."""
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (pd.Timestamp,)):
        return x.isoformat()
    if isinstance(x, pd.Timedelta):
        return str(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if (math.isnan(x) or math.isinf(x)) else float(x)
    if isinstance(x, np.bool_):
        return bool(x)
    if x is pd.NaT:
        return None
    return x


def native_stats_dict(stats):
    """Every scalar field of backtesting.py's stats, with original labels, in original order."""
    out = {}
    for k, v in stats.items():
        if str(k).startswith("_"):
            continue
        out[str(k)] = jsonable(v)
    return out


def equity_frame(stats):
    eq = stats["_equity_curve"].copy()
    eq["DrawdownPct"] = eq["DrawdownPct"] * 100.0
    return eq


def periodic_returns(equity, initial_capital):
    """Calendar-period returns from the equity curve; the first period starts from initial capital."""
    e = equity["Equity"]
    out = {}
    for name, rule in (("monthly", "ME"), ("quarterly", "QE"), ("annual", "YE")):
        last = e.resample(rule).last().dropna()
        series = pd.concat([pd.Series([initial_capital]), last.reset_index(drop=True)]).reset_index(drop=True)
        rets = (series.pct_change().iloc[1:] * 100).to_numpy()
        out[name] = [{"period": str(d.date()), "return_pct": float(r)} for d, r in zip(last.index, rets)]
    return out


def drawdown_episodes(equity, top=10):
    e = equity["Equity"]
    peak, peak_date, episodes = e.iloc[0], e.index[0], []
    cur = None
    for d, v in e.items():
        if v >= peak:
            if cur:
                cur["recovery_date"] = d
                episodes.append(cur)
                cur = None
            peak, peak_date = v, d
        else:
            dd = (v / peak - 1) * 100
            if cur is None:
                cur = {"peak_date": peak_date, "peak_equity": peak, "trough_date": d, "depth_pct": dd, "recovery_date": None}
            elif dd < cur["depth_pct"]:
                cur["trough_date"], cur["depth_pct"] = d, dd
    if cur:
        episodes.append(cur)
    end = e.index[-1]
    rows = []
    for ep in episodes:
        stop = ep["recovery_date"] or end
        rows.append({
            "start": str(ep["peak_date"].date()), "trough": str(ep["trough_date"].date()),
            "recovery": str(ep["recovery_date"].date()) if ep["recovery_date"] is not None else None,
            "depth_pct": float(ep["depth_pct"]), "duration_days": int((stop - ep["peak_date"]).days),
            "peak_to_trough_days": int((ep["trough_date"] - ep["peak_date"]).days),
            "recovered": ep["recovery_date"] is not None,
        })
    rows.sort(key=lambda r: r["depth_pct"])
    return rows[:top]


def _max_streak(flags):
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def trade_analysis(trades):
    if trades is None or len(trades) == 0:
        return {"available": False, "reason": "The strategy produced no completed trades in this window."}
    pnl, pct = trades["NetPnL"], trades["ReturnPct"]
    wins, losses = pnl > 0, pnl < 0
    gp, gl = float(pnl[wins].sum()), float(pnl[losses].sum())
    hist_counts, edges = np.histogram(pct, bins=min(20, max(5, len(pct) // 3)))
    return {
        "available": True, "trades": int(len(trades)), "winners": int(wins.sum()), "losers": int(losses.sum()),
        "gross_profit_inr": gp, "gross_loss_inr": gl, "net_pnl_inr": float(pnl.sum()),
        "avg_winner_pct": float(pct[wins].mean()) if wins.any() else None,
        "avg_loser_pct": float(pct[losses].mean()) if losses.any() else None,
        "avg_winner_inr": float(pnl[wins].mean()) if wins.any() else None,
        "avg_loser_inr": float(pnl[losses].mean()) if losses.any() else None,
        "payoff_ratio": float(pnl[wins].mean() / abs(pnl[losses].mean())) if wins.any() and losses.any() else None,
        "max_consecutive_wins": _max_streak(wins.tolist()), "max_consecutive_losses": _max_streak(losses.tolist()),
        "total_fees_inr": float(trades["Fees"].sum()), "total_slippage_cost_inr": float(trades["SlippageCost"].sum()),
        "exit_reasons": trades["ExitSignal"].value_counts().to_dict(),
        "histogram": {"edges": [float(x) for x in edges], "counts": [int(c) for c in hist_counts]},
        "cumulative_pnl": [{"trade": int(n), "cum_pnl": float(c)} for n, c in zip(trades["TradeNo"], pnl.cumsum())],
    }


def risk_analysis(equity, trades, stats, initial_capital, interval="1d"):
    e = equity["Equity"]
    if interval in ("1h", "30m", "15m", "5m", "1m"):
        e = e.resample("D").last().dropna()          # intraday: measure risk on end-of-day equity, annualised with 252 days
    per_year = {"1wk": 52, "1mo": 12}.get(interval, TRADING_DAYS)
    unit = {"1wk": "week", "1mo": "month"}.get(interval, "day")
    r = e.pct_change().dropna()
    out = {"observations": int(len(r)), "return_period": unit,
           "note": "Historical measures from this simulation only; they are not forecasts of future risk."
                   + (f" With {unit}ly bars, 'day' labels mean one {unit}." if unit != "day" else "")}
    if len(r) < 2:
        return {**out, "available": False}
    neg = r.clip(upper=0)
    out.update({
        "available": True,
        "annualized_volatility_pct": float(r.std() * math.sqrt(per_year) * 100),
        "downside_deviation_pct": float(math.sqrt((neg ** 2).mean()) * math.sqrt(per_year) * 100),
        "worst_day_pct": float(r.min() * 100), "best_day_pct": float(r.max() * 100),
    })
    if len(r) >= 250:
        var = float(np.percentile(r, 5) * 100)
        out["var_95_daily_pct"] = var
        out["cvar_95_daily_pct"] = float(r[r <= np.percentile(r, 5)].mean() * 100)
    else:
        out["var_95_daily_pct"] = out["cvar_95_daily_pct"] = None
        out["tail_note"] = "Fewer than 250 daily observations: tail-loss metrics would not be statistically meaningful."
    out["exposure_pct"] = float(stats.get("Exposure Time [%]")) if pd.notna(stats.get("Exposure Time [%]")) else None
    if trades is not None and len(trades):
        out["avg_position_value_inr"] = float(trades["PositionValue"].mean())
        traded = float((trades["PositionValue"] + trades["Size"].abs() * trades["ExitPrice"]).sum())
        out["turnover_x_avg_equity"] = traded / float(equity["Equity"].mean())
    return out


def benchmark_compare(window, benchmark, initial_capital, equity_index):
    """Benchmark buy-and-hold over exactly the same dates (no forward-fill; missing days are reported)."""
    if benchmark is None or len(benchmark) == 0:
        return {"available": False}
    b = benchmark["Close"].reindex(window.index)
    covered = int(b.notna().sum())
    b = b.dropna()
    if len(b) < 2:
        return {"available": False, "reason": "Benchmark has fewer than 2 bars on the strategy's dates."}
    ret = (b.iloc[-1] / b.iloc[0] - 1) * 100
    scaled = b / b.iloc[0] * initial_capital
    return {
        "available": True, "return_pct": float(ret), "coverage_pct": covered / len(window) * 100,
        "start": str(b.index[0].date()), "end": str(b.index[-1].date()),
        "equity": [{"date": str(d.date()), "equity": float(v)} for d, v in scaled.items()],
    }
