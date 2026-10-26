"""Charts: the interactive backtesting.py HTML chart plus plain data series for the web UI."""
from pathlib import Path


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
