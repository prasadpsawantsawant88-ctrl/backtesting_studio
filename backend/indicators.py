"""Indicator catalogue and causal indicator calculations.

Every function here uses only data up to and including bar T when it produces
the value for bar T (rolling / ewm / shift(+n) only, never shift(-n)).
Percent-type indicators are returned in percent units (2.0 means 2%).
"""
import numpy as np
import pandas as pd

TRADING_DAYS = 252

# name -> description, params (with defaults), unit, requirements
CATALOG = {
    # --- price fields ---
    "close": {"group": "Price", "desc": "Closing price", "params": {}, "unit": "price"},
    "open": {"group": "Price", "desc": "Opening price", "params": {}, "unit": "price"},
    "high": {"group": "Price", "desc": "High price", "params": {}, "unit": "price"},
    "low": {"group": "Price", "desc": "Low price", "params": {}, "unit": "price"},
    # --- moving averages ---
    "sma": {"group": "Moving averages", "desc": "Simple moving average of close", "params": {"period": 20}, "unit": "price"},
    "ema": {"group": "Moving averages", "desc": "Exponential moving average of close", "params": {"period": 20}, "unit": "price"},
    "wma": {"group": "Moving averages", "desc": "Linearly weighted moving average of close", "params": {"period": 20}, "unit": "price"},
    "vwma": {"group": "Moving averages", "desc": "Volume-weighted moving average", "params": {"period": 20}, "unit": "price", "needs_volume": True},
    # --- momentum ---
    "rsi": {"group": "Momentum", "desc": "Relative Strength Index (Wilder smoothing)", "params": {"period": 14}, "unit": "0-100"},
    "macd_line": {"group": "Momentum", "desc": "MACD line (fast EMA - slow EMA)", "params": {"fast": 12, "slow": 26}, "unit": "price"},
    "macd_signal": {"group": "Momentum", "desc": "MACD signal line", "params": {"fast": 12, "slow": 26, "signal": 9}, "unit": "price"},
    "macd_hist": {"group": "Momentum", "desc": "MACD histogram", "params": {"fast": 12, "slow": 26, "signal": 9}, "unit": "price"},
    "roc": {"group": "Momentum", "desc": "Rate of change of close over N bars", "params": {"period": 10}, "unit": "%"},
    "momentum": {"group": "Momentum", "desc": "Close minus close N bars ago", "params": {"period": 10}, "unit": "price"},
    "stoch_k": {"group": "Momentum", "desc": "Stochastic %K", "params": {"period": 14}, "unit": "0-100"},
    "stoch_d": {"group": "Momentum", "desc": "Stochastic %D (3-bar SMA of %K)", "params": {"period": 14}, "unit": "0-100"},
    "cci": {"group": "Momentum", "desc": "Commodity Channel Index", "params": {"period": 20}, "unit": "index"},
    # --- volatility ---
    "atr": {"group": "Volatility", "desc": "Average True Range (simple mean)", "params": {"period": 14}, "unit": "price"},
    "atr_pct": {"group": "Volatility", "desc": "ATR as % of close", "params": {"period": 14}, "unit": "%"},
    "stdev": {"group": "Volatility", "desc": "Rolling standard deviation of close", "params": {"period": 20}, "unit": "price"},
    "realized_vol": {"group": "Volatility", "desc": "Annualised realised volatility of daily close-to-close returns (x sqrt(252))", "params": {"period": 20}, "unit": "% annualised"},
    "vol_percentile": {"group": "Volatility", "desc": "Percentile rank (0-100) of current realised vol within the last `lookback` bars", "params": {"period": 20, "lookback": 252}, "unit": "0-100"},
    "bb_upper": {"group": "Volatility", "desc": "Bollinger upper band", "params": {"period": 20, "mult": 2.0}, "unit": "price"},
    "bb_mid": {"group": "Volatility", "desc": "Bollinger middle band (SMA)", "params": {"period": 20}, "unit": "price"},
    "bb_lower": {"group": "Volatility", "desc": "Bollinger lower band", "params": {"period": 20, "mult": 2.0}, "unit": "price"},
    "range_pct": {"group": "Volatility", "desc": "Bar range (high-low) as % of close", "params": {}, "unit": "%"},
    # --- volume ---
    "volume": {"group": "Volume", "desc": "Bar volume", "params": {}, "unit": "shares", "needs_volume": True},
    "volume_sma": {"group": "Volume", "desc": "Moving average of volume", "params": {"period": 20}, "unit": "shares", "needs_volume": True},
    "relative_volume": {"group": "Volume", "desc": "Volume divided by its N-bar average", "params": {"period": 20}, "unit": "ratio", "needs_volume": True},
    "volume_change": {"group": "Volume", "desc": "Volume change vs previous bar", "params": {}, "unit": "%", "needs_volume": True},
    "obv": {"group": "Volume", "desc": "On-balance volume", "params": {}, "unit": "shares", "needs_volume": True},
    # --- price structure ---
    "rolling_high": {"group": "Price structure", "desc": "Highest HIGH of the previous N completed bars (excludes current bar)", "params": {"period": 20}, "unit": "price"},
    "rolling_low": {"group": "Price structure", "desc": "Lowest LOW of the previous N completed bars (excludes current bar)", "params": {"period": 20}, "unit": "price"},
    "gap_pct": {"group": "Price structure", "desc": "Open vs previous close, in %", "params": {}, "unit": "%"},
    "dist_from_sma": {"group": "Price structure", "desc": "Close distance from its SMA, in %", "params": {"period": 50}, "unit": "%"},
    "zscore": {"group": "Price structure", "desc": "(Close - rolling mean) / rolling std", "params": {"period": 20}, "unit": "z"},
    "drawdown": {"group": "Price structure", "desc": "Close vs highest close of the last N bars, in % (<= 0)", "params": {"period": 252}, "unit": "%"},
    # --- benchmark relationships (need a benchmark) ---
    "beta": {"group": "Risk / market", "desc": "Rolling beta of daily returns vs the benchmark", "params": {"period": 60}, "unit": "ratio", "needs_benchmark": True},
    "correlation": {"group": "Risk / market", "desc": "Rolling correlation of daily returns vs the benchmark", "params": {"period": 60}, "unit": "-1..1", "needs_benchmark": True},
    "alpha": {"group": "Risk / market", "desc": "Rolling annualised alpha (CAPM, zero risk-free) vs the benchmark", "params": {"period": 60}, "unit": "% annualised", "needs_benchmark": True},
    "rel_strength": {"group": "Risk / market", "desc": "Asset N-bar return minus benchmark N-bar return", "params": {"period": 20}, "unit": "% points", "needs_benchmark": True},
}

PRICE_FIELDS = {"close", "open", "high", "low"}


def _p(spec, name, default=None):
    return spec.get("params", {}).get(name, default)


def _tr(df):
    prev = df["Close"].shift(1)
    return pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1).max(axis=1)


def _rsi(close, n):
    d = close.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    out[(loss == 0) & (gain > 0)] = 100.0
    return out


def _realized_vol(close, n):
    return close.pct_change().rolling(n).std() * np.sqrt(TRADING_DAYS) * 100


def compute_indicator(df, name, params, benchmark=None):
    """Return a float Series aligned to df.index for one indicator."""
    spec = {"params": params}
    c, o, h, l = df["Close"], df["Open"], df["High"], df["Low"]
    v = df["Volume"] if "Volume" in df.columns else pd.Series(np.nan, index=df.index)
    n = int(_p(spec, "period", 20) or 20)

    if name in PRICE_FIELDS:
        return df[name.capitalize()].astype(float)
    if name == "sma":
        return c.rolling(n).mean()
    if name == "ema":
        return c.ewm(span=n, adjust=False, min_periods=n).mean()
    if name == "wma":
        w = np.arange(1, n + 1)
        return c.rolling(n).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)
    if name == "vwma":
        return (c * v).rolling(n).sum() / v.rolling(n).sum()
    if name == "rsi":
        return _rsi(c, n)
    if name in ("macd_line", "macd_signal", "macd_hist"):
        fast, slow, sig = int(_p(spec, "fast", 12)), int(_p(spec, "slow", 26)), int(_p(spec, "signal", 9))
        line = c.ewm(span=fast, adjust=False, min_periods=fast).mean() - c.ewm(span=slow, adjust=False, min_periods=slow).mean()
        signal = line.ewm(span=sig, adjust=False, min_periods=sig).mean()
        return {"macd_line": line, "macd_signal": signal, "macd_hist": line - signal}[name]
    if name == "roc":
        return (c / c.shift(n) - 1) * 100
    if name == "momentum":
        return c - c.shift(n)
    if name in ("stoch_k", "stoch_d"):
        ll, hh = l.rolling(n).min(), h.rolling(n).max()
        k = 100 * (c - ll) / (hh - ll).replace(0, np.nan)
        return k if name == "stoch_k" else k.rolling(3).mean()
    if name == "cci":
        tp = (h + l + c) / 3
        sma = tp.rolling(n).mean()
        mad = tp.rolling(n).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
        return (tp - sma) / (0.015 * mad.replace(0, np.nan))
    if name == "atr":
        return _tr(df).rolling(n).mean()
    if name == "atr_pct":
        return _tr(df).rolling(n).mean() / c * 100
    if name == "stdev":
        return c.rolling(n).std()
    if name == "realized_vol":
        return _realized_vol(c, n)
    if name == "vol_percentile":
        look = int(_p(spec, "lookback", 252))
        rv = _realized_vol(c, n)
        return rv.rolling(look).apply(lambda x: (x[:-1] < x[-1]).mean() * 100, raw=True)
    if name in ("bb_upper", "bb_mid", "bb_lower"):
        mid, sd, mult = c.rolling(n).mean(), c.rolling(n).std(), float(_p(spec, "mult", 2.0))
        return {"bb_upper": mid + mult * sd, "bb_mid": mid, "bb_lower": mid - mult * sd}[name]
    if name == "range_pct":
        return (h - l) / c * 100
    if name == "volume":
        return v.astype(float)
    if name == "volume_sma":
        return v.rolling(n).mean()
    if name == "relative_volume":
        return v / v.rolling(n).mean()
    if name == "volume_change":
        return v.pct_change(fill_method=None) * 100
    if name == "obv":
        return (np.sign(c.diff()).fillna(0) * v).cumsum()
    if name == "rolling_high":
        return h.shift(1).rolling(n).max()
    if name == "rolling_low":
        return l.shift(1).rolling(n).min()
    if name == "gap_pct":
        return (o / c.shift(1) - 1) * 100
    if name == "dist_from_sma":
        return (c / c.rolling(n).mean() - 1) * 100
    if name == "zscore":
        return (c - c.rolling(n).mean()) / c.rolling(n).std().replace(0, np.nan)
    if name == "drawdown":
        return (c / c.rolling(n, min_periods=1).max() - 1) * 100

    if name in ("beta", "correlation", "alpha", "rel_strength"):
        if benchmark is None or len(benchmark) == 0:
            raise ValueError(f"Indicator '{name}' needs a benchmark but none was loaded.")
        b = benchmark["Close"].reindex(df.index)  # no forward fill: missing benchmark bars stay NaN
        ra, rb = c.pct_change(), b.pct_change()
        if name == "beta":
            return ra.rolling(n).cov(rb) / rb.rolling(n).var()
        if name == "correlation":
            return ra.rolling(n).corr(rb)
        if name == "alpha":
            beta = ra.rolling(n).cov(rb) / rb.rolling(n).var()
            return (ra.rolling(n).mean() - beta * rb.rolling(n).mean()) * TRADING_DAYS * 100
        return ((c / c.shift(n) - 1) - (b / b.shift(n) - 1)) * 100
    raise ValueError(f"Unknown indicator '{name}'.")


def catalog_for_api():
    return [{"name": k, **v} for k, v in CATALOG.items()]
