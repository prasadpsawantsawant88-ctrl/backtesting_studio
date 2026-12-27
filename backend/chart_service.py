"""Charts: the interactive backtesting.py HTML chart plus plain data series for the web UI."""
from pathlib import Path

import numpy as np
from bokeh.settings import settings as bokeh_settings

from .indicators import CATALOG, PRICE_FIELDS, compute_indicator
from .metrics_service import jsonable
from .strategy_schema import walk_conditions

# Put BokehJS inside the chart file. The default loads it from cdn.bokeh.org, which leaves a blank page offline.
bokeh_settings.resources = "inline"


def save_native_plot(bt, path):
    """Save backtesting.py's own interactive Bokeh chart. Returns the path or None with a reason."""
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        bt.plot(filename=str(path), open_browser=False, plot_equity=True, plot_return=False,
                plot_pl=True, plot_volume=True, plot_drawdown=True, superimpose=False, resample=True)
        return str(path), None
    except Exception as exc:  # plotting must never break a finished backtest
        return None, f"Native interactive chart could not be generated: {exc}"


def price_series(window):
    return [{"date": str(d), "open": float(r.Open), "high": float(r.High), "low": float(r.Low), "close": float(r.Close), "volume": float(r.Volume)}
            for d, r in window.iterrows()]


def monthly_heatmap(monthly):
    grid = {}
    for row in monthly:
        y, m = row["period"][:4], int(row["period"][5:7])
        grid.setdefault(y, {})[m] = row["return_pct"]
    return grid


# Indicators that share one sub-panel, and reference lines drawn on a panel.
PANEL_FAMILY = {"macd_line": "MACD", "macd_signal": "MACD", "macd_hist": "MACD", "stoch_k": "Stochastic", "stoch_d": "Stochastic",
                "adx": "ADX / DI", "plus_di": "ADX / DI", "minus_di": "ADX / DI", "aroon_up": "Aroon", "aroon_down": "Aroon",
                "fisher": "Fisher", "fisher_signal": "Fisher", "klinger": "Klinger", "klinger_signal": "Klinger", "rvgi": "Relative vigor", "rvgi_signal": "Relative vigor",
                "smi_ergodic": "SMI ergodic", "smi_ergodic_signal": "SMI ergodic", "vortex_plus": "Vortex", "vortex_minus": "Vortex"}
PANEL_LEVELS = {"RSI": [30, 70], "Stochastic": [20, 80], "williams_r": [-80, -20], "mfi": [20, 80], "ADX / DI": [25], "cci": [-100, 100], "stoch_rsi": [20, 80], "cmo": [-50, 50], "connors_rsi": [10, 90], "ultimate_osc": [30, 70], "rvi": [20, 80], "bb_percent_b": [0, 1], "awesome_osc": [0], "balance_of_power": [0], "aroon_osc": [0], "choppiness_index": [38.2, 61.8]}


def _label(name, params):
    vals = ",".join(f"{v:g}" for v in params.values())
    return f"{name.upper() if len(name) <= 5 else name}({vals})" if vals else name


def indicator_layers(strat, history, benchmark, s_idx, e_idx, max_overlays=8, max_panels=3):
    """Every indicator the rules use, calculated on history up to the window end and cut to the window.
    Price-scale indicators become chart overlays; the rest become sub-panels (RSI, MACD ...)."""
    groups = [strat.get("entry_rules"), strat.get("exit_rules"), strat.get("short_entry_rules"), strat.get("short_exit_rules")]
    seen, overlays, panels = set(), [], {}
    visible = history.iloc[:e_idx]
    dates = [str(d) for d in history.index[s_idx:e_idx]]
    for g in groups:
        for cond, _ in (walk_conditions(g) if g else []):
            for side in ("left", "right"):
                op = cond.get(side) or {}
                name = op.get("ind")
                if not name or name in PRICE_FIELDS or name == "volume" or name not in CATALOG:
                    continue
                params = {**CATALOG[name]["params"], **(op.get("params") or {})}
                key = (name, tuple(sorted(params.items())))
                if key in seen:
                    continue
                seen.add(key)
                try:
                    y = compute_indicator(visible, name, params, benchmark).replace([np.inf, -np.inf], np.nan).iloc[s_idx:e_idx]
                except Exception:      # a chart layer must never break a finished run
                    continue
                series = {"name": name, "label": _label(name, params), "y": [None if np.isnan(v) else float(v) for v in y.to_numpy()]}
                if CATALOG[name].get("pattern"):          # candlestick patterns are drawn as markers on the candles
                    series["marker"] = CATALOG[name]["pattern"]
                    if len(overlays) < max_overlays:
                        overlays.append(series)
                elif CATALOG[name].get("overlay"):
                    if len(overlays) < max_overlays:
                        overlays.append(series)
                else:
                    fam = PANEL_FAMILY.get(name) or ("RSI" if name == "rsi" else name)
                    title = fam if fam in PANEL_FAMILY.values() or fam == "RSI" else _label(name, params)
                    panels.setdefault(title, {"title": title, "levels": PANEL_LEVELS.get(fam) or PANEL_LEVELS.get(name) or [], "series": []})["series"].append(series)
    return overlays, list(panels.values())[:max_panels]
