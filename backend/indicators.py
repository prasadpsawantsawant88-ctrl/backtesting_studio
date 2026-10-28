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
    "sma": {"group": "Moving averages", "desc": "Simple moving average of close", "params": {"period": 20}, "unit": "price", "overlay": True},
    "ema": {"group": "Moving averages", "desc": "Exponential moving average of close", "params": {"period": 20}, "unit": "price", "overlay": True},
    "wma": {"group": "Moving averages", "desc": "Linearly weighted moving average of close", "params": {"period": 20}, "unit": "price", "overlay": True},
    "vwma": {"group": "Moving averages", "desc": "Volume-weighted moving average", "params": {"period": 20}, "unit": "price", "needs_volume": True, "overlay": True},
    "hma": {"group": "Moving averages", "desc": "Hull moving average (fast, low lag)", "params": {"period": 20}, "unit": "price", "overlay": True},
    "dema": {"group": "Moving averages", "desc": "Double exponential moving average", "params": {"period": 20}, "unit": "price", "overlay": True},
    "tema": {"group": "Moving averages", "desc": "Triple exponential moving average", "params": {"period": 20}, "unit": "price", "overlay": True},
    "vwap": {"group": "Volume", "desc": "Volume-weighted average price. On intraday bars it restarts every session; on daily or weekly bars it is the rolling N-bar VWAP of the typical price (high+low+close)/3", "params": {"period": 20}, "unit": "price", "needs_volume": True, "overlay": True},
    "vwap_dist_pct": {"group": "Volume", "desc": "Close distance from VWAP, in %", "params": {"period": 20}, "unit": "%", "needs_volume": True},
    "mfi": {"group": "Volume", "desc": "Money Flow Index (volume-weighted RSI)", "params": {"period": 14}, "unit": "0-100", "needs_volume": True},
    "cmf": {"group": "Volume", "desc": "Chaikin Money Flow", "params": {"period": 20}, "unit": "-1..1", "needs_volume": True},
    # --- trend strength ---
    "adx": {"group": "Trend", "desc": "Average Directional Index: trend strength, not direction (above about 25 is often read as trending)", "params": {"period": 14}, "unit": "0-100"},
    "plus_di": {"group": "Trend", "desc": "Positive directional indicator (+DI)", "params": {"period": 14}, "unit": "0-100"},
    "minus_di": {"group": "Trend", "desc": "Negative directional indicator (-DI)", "params": {"period": 14}, "unit": "0-100"},
    "aroon_up": {"group": "Trend", "desc": "Aroon Up: how recently the highest high of the last N bars occurred", "params": {"period": 25}, "unit": "0-100"},
    "aroon_down": {"group": "Trend", "desc": "Aroon Down: how recently the lowest low of the last N bars occurred", "params": {"period": 25}, "unit": "0-100"},
    "supertrend": {"group": "Trend", "desc": "Supertrend line (ATR-based trailing band). Close above it = uptrend, below it = downtrend", "params": {"period": 10, "mult": 3.0}, "unit": "price", "overlay": True},
    "trix": {"group": "Trend", "desc": "TRIX: 1-bar % change of a triple-smoothed EMA", "params": {"period": 15}, "unit": "%"},
    # --- momentum ---
    "rsi": {"group": "Momentum", "desc": "Relative Strength Index (Wilder smoothing)", "params": {"period": 14}, "unit": "0-100"},
    "macd_line": {"group": "Momentum", "desc": "MACD line (fast EMA - slow EMA)", "params": {"fast": 12, "slow": 26}, "unit": "price"},
    "macd_signal": {"group": "Momentum", "desc": "MACD signal line", "params": {"fast": 12, "slow": 26, "signal": 9}, "unit": "price"},
    "macd_hist": {"group": "Momentum", "desc": "MACD histogram", "params": {"fast": 12, "slow": 26, "signal": 9}, "unit": "price"},
    "roc": {"group": "Momentum", "desc": "Rate of change of close over N bars", "params": {"period": 10}, "unit": "%"},
    "momentum": {"group": "Momentum", "desc": "Close minus close N bars ago", "params": {"period": 10}, "unit": "price"},
    "stoch_k": {"group": "Momentum", "desc": "Stochastic %K", "params": {"period": 14}, "unit": "0-100"},
    "stoch_d": {"group": "Momentum", "desc": "Stochastic %D (3-bar SMA of %K)", "params": {"period": 14}, "unit": "0-100"},
    "williams_r": {"group": "Momentum", "desc": "Williams %R (-100 to 0; below -80 is often read as oversold)", "params": {"period": 14}, "unit": "-100..0"},
    "stoch_rsi": {"group": "Momentum", "desc": "Stochastic of RSI", "params": {"period": 14}, "unit": "0-100"},
    "cci": {"group": "Momentum", "desc": "Commodity Channel Index", "params": {"period": 20}, "unit": "index"},
    # --- volatility ---
    "atr": {"group": "Volatility", "desc": "Average True Range (simple mean)", "params": {"period": 14}, "unit": "price"},
    "atr_pct": {"group": "Volatility", "desc": "ATR as % of close", "params": {"period": 14}, "unit": "%"},
    "stdev": {"group": "Volatility", "desc": "Rolling standard deviation of close", "params": {"period": 20}, "unit": "price"},
    "realized_vol": {"group": "Volatility", "desc": "Annualised realised volatility of daily close-to-close returns (x sqrt(252))", "params": {"period": 20}, "unit": "% annualised"},
    "vol_percentile": {"group": "Volatility", "desc": "Percentile rank (0-100) of current realised vol within the last `lookback` bars", "params": {"period": 20, "lookback": 252}, "unit": "0-100"},
    "bb_upper": {"group": "Volatility", "desc": "Bollinger upper band", "params": {"period": 20, "mult": 2.0}, "unit": "price", "overlay": True},
    "bb_mid": {"group": "Volatility", "desc": "Bollinger middle band (SMA)", "params": {"period": 20}, "unit": "price", "overlay": True},
    "bb_lower": {"group": "Volatility", "desc": "Bollinger lower band", "params": {"period": 20, "mult": 2.0}, "unit": "price", "overlay": True},
    "donchian_upper": {"group": "Volatility", "desc": "Donchian channel upper: highest high of the last N bars including the current bar", "params": {"period": 20}, "unit": "price", "overlay": True},
    "donchian_lower": {"group": "Volatility", "desc": "Donchian channel lower: lowest low of the last N bars including the current bar", "params": {"period": 20}, "unit": "price", "overlay": True},
    "donchian_mid": {"group": "Volatility", "desc": "Donchian channel midline", "params": {"period": 20}, "unit": "price", "overlay": True},
    "keltner_upper": {"group": "Volatility", "desc": "Keltner channel upper: EMA + mult x ATR", "params": {"period": 20, "mult": 2.0}, "unit": "price", "overlay": True},
    "keltner_lower": {"group": "Volatility", "desc": "Keltner channel lower: EMA - mult x ATR", "params": {"period": 20, "mult": 2.0}, "unit": "price", "overlay": True},
    "range_pct": {"group": "Volatility", "desc": "Bar range (high-low) as % of close", "params": {}, "unit": "%"},
    # --- volume ---
    "volume": {"group": "Volume", "desc": "Bar volume", "params": {}, "unit": "shares", "needs_volume": True},
    "volume_sma": {"group": "Volume", "desc": "Moving average of volume", "params": {"period": 20}, "unit": "shares", "needs_volume": True},
    "relative_volume": {"group": "Volume", "desc": "Volume divided by its N-bar average", "params": {"period": 20}, "unit": "ratio", "needs_volume": True},
    "volume_change": {"group": "Volume", "desc": "Volume change vs previous bar", "params": {}, "unit": "%", "needs_volume": True},
    "obv": {"group": "Volume", "desc": "On-balance volume", "params": {}, "unit": "shares", "needs_volume": True},
    # --- price structure ---
    "rolling_high": {"group": "Price structure", "desc": "Highest HIGH of the previous N completed bars (excludes current bar)", "params": {"period": 20}, "unit": "price", "overlay": True},
    "rolling_low": {"group": "Price structure", "desc": "Lowest LOW of the previous N completed bars (excludes current bar)", "params": {"period": 20}, "unit": "price", "overlay": True},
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


def _wma(x, n):
    w = np.arange(1, n + 1)
    return x.rolling(n).apply(lambda a: np.dot(a, w) / w.sum(), raw=True)


def _wilder(x, n):
    return x.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def _directional(df, n):
    """Wilder +DI, -DI and ADX."""
    h, l = df["High"], df["Low"]
    up, down = h.diff(), -l.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    atr = _wilder(_tr(df), n)
    plus_di = 100 * _wilder(plus_dm, n) / atr
    minus_di = 100 * _wilder(minus_dm, n) / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return plus_di, minus_di, _wilder(dx.fillna(0).where(plus_di.notna()), n)


def _vwap(df, n):
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    v = df["Volume"].replace(0, np.nan)
    pv = tp * v
    idx = df.index
    intraday = hasattr(idx, "normalize") and len(idx) > 1 and bool((idx != idx.normalize()).any())
    if intraday:                                    # session VWAP: restarts every calendar day
        day = idx.normalize()
        return pv.groupby(day).cumsum() / v.groupby(day).cumsum()
    return pv.rolling(n, min_periods=n).sum() / v.rolling(n, min_periods=n).sum()


def _supertrend(df, n, mult):
    h, l, c = df["High"].to_numpy(), df["Low"].to_numpy(), df["Close"].to_numpy()
    atr = _wilder(_tr(df), n).to_numpy()
    hl2 = (h + l) / 2
    upper, lower = hl2 + mult * atr, hl2 - mult * atr
    out = np.full(len(c), np.nan)
    fu, fl, trend = np.nan, np.nan, 1
    for i in range(len(c)):
        if np.isnan(atr[i]):
            continue
        if np.isnan(fu):
            fu, fl = upper[i], lower[i]
        else:
            fu = upper[i] if (upper[i] < fu or c[i - 1] > fu) else fu
            fl = lower[i] if (lower[i] > fl or c[i - 1] < fl) else fl
        if trend == 1 and c[i] < fl:
            trend = -1
        elif trend == -1 and c[i] > fu:
            trend = 1
        out[i] = fl if trend == 1 else fu
    return pd.Series(out, index=df.index)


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
    if name == "hma":
        return _wma(2 * _wma(c, max(n // 2, 1)) - _wma(c, n), max(int(round(n ** 0.5)), 1))
    if name in ("dema", "tema"):
        e1 = c.ewm(span=n, adjust=False, min_periods=n).mean()
        e2 = e1.ewm(span=n, adjust=False, min_periods=n).mean()
        if name == "dema":
            return 2 * e1 - e2
        e3 = e2.ewm(span=n, adjust=False, min_periods=n).mean()
        return 3 * e1 - 3 * e2 + e3
    if name == "vwap":
        return _vwap(df, n)
    if name == "vwap_dist_pct":
        return (c / _vwap(df, n) - 1) * 100
    if name in ("mfi", "cmf"):
        tp = (h + l + c) / 3
        if name == "mfi":
            flow = tp * v
            pos = flow.where(tp.diff() > 0, 0.0).rolling(n).sum()
            neg = flow.where(tp.diff() < 0, 0.0).rolling(n).sum()
            return 100 - 100 / (1 + pos / neg.replace(0, np.nan))
        mfv = ((c - l) - (h - c)) / (h - l).replace(0, np.nan) * v
        return mfv.rolling(n).sum() / v.rolling(n).sum()
    if name in ("adx", "plus_di", "minus_di"):
        pdi, mdi, adx = _directional(df, n)
        return {"adx": adx, "plus_di": pdi, "minus_di": mdi}[name]
    if name in ("aroon_up", "aroon_down"):
        src, pick = (h, np.argmax) if name == "aroon_up" else (l, np.argmin)
        return src.rolling(n + 1).apply(lambda a: 100.0 * pick(a) / n, raw=True)
    if name == "supertrend":
        return _supertrend(df, n, float(_p(spec, "mult", 3.0)))
    if name == "trix":
        e = c.ewm(span=n, adjust=False, min_periods=n).mean()
        e = e.ewm(span=n, adjust=False, min_periods=n).mean().ewm(span=n, adjust=False, min_periods=n).mean()
        return e.pct_change(fill_method=None) * 100
    if name == "williams_r":
        hh, ll = h.rolling(n).max(), l.rolling(n).min()
        return -100 * (hh - c) / (hh - ll).replace(0, np.nan)
    if name == "stoch_rsi":
        r = _rsi(c, n)
        lo, hi = r.rolling(n).min(), r.rolling(n).max()
        return 100 * (r - lo) / (hi - lo).replace(0, np.nan)
    if name in ("donchian_upper", "donchian_lower", "donchian_mid"):
        hh, ll = h.rolling(n).max(), l.rolling(n).min()
        return {"donchian_upper": hh, "donchian_lower": ll, "donchian_mid": (hh + ll) / 2}[name]
    if name in ("keltner_upper", "keltner_lower"):
        mid, band = c.ewm(span=n, adjust=False, min_periods=n).mean(), _tr(df).rolling(n).mean() * float(_p(spec, "mult", 2.0))
        return mid + band if name == "keltner_upper" else mid - band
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
