"""Editable, parameterised preset strategies. Presets are starting points, not claims of profitability."""


def ind(name, **params):
    return {"ind": name, "params": params}


def val(x):
    return {"value": x}


def cond(left, op, right, reference=None):
    c = {"left": left, "operator": op, "right": right}
    if reference:
        c["reference"] = reference
    return c


def grp(logic, *conditions):
    return {"logic": logic, "conditions": list(conditions)}


PRICE = ind("close")


def _sma_cross(p):
    return {"entry_rules": grp("AND", cond(ind("sma", period=p["fast"]), "crosses_above", ind("sma", period=p["slow"]))),
            "exit_rules": grp("OR", cond(ind("sma", period=p["fast"]), "crosses_below", ind("sma", period=p["slow"])))}


def _ema_cross(p):
    return {"entry_rules": grp("AND", cond(ind("ema", period=p["fast"]), "crosses_above", ind("ema", period=p["slow"]))),
            "exit_rules": grp("OR", cond(ind("ema", period=p["fast"]), "crosses_below", ind("ema", period=p["slow"])))}


def _macd(p):
    kw = dict(fast=p["fast"], slow=p["slow"], signal=p["signal"])
    return {"entry_rules": grp("AND", cond(ind("macd_line", fast=p["fast"], slow=p["slow"]), "crosses_above", ind("macd_signal", **kw))),
            "exit_rules": grp("OR", cond(ind("macd_line", fast=p["fast"], slow=p["slow"]), "crosses_below", ind("macd_signal", **kw)))}


def _price_ma(p):
    return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", ind("sma", period=p["period"]))),
            "exit_rules": grp("OR", cond(PRICE, "crosses_below", ind("sma", period=p["period"])))}


def _donchian(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", ind("rolling_high", period=p["entry_period"]))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("rolling_low", period=p["exit_period"])))}


def _trend_filter(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", ind("sma", period=p["filter_period"])),
                               cond(ind("sma", period=p["fast"]), "crosses_above", ind("sma", period=p["slow"]))),
            "exit_rules": grp("OR", cond(ind("sma", period=p["fast"]), "crosses_below", ind("sma", period=p["slow"])),
                              cond(PRICE, "lt", ind("sma", period=p["filter_period"])))}


def _momentum(p):
    return {"entry_rules": grp("AND", cond(ind("roc", period=p["lookback"]), "gt", val(p["threshold_pct"]))),
            "exit_rules": grp("OR", cond(ind("roc", period=p["lookback"]), "lt", val(0)))}


def _momentum_vol(p):
    return {"entry_rules": grp("AND", cond(ind("roc", period=p["lookback"]), "gt", val(p["threshold_pct"])),
                               cond(ind("realized_vol", period=20), "lt", val(p["max_vol_pct"]))),
            "exit_rules": grp("OR", cond(ind("roc", period=p["lookback"]), "lt", val(0)),
                              cond(ind("realized_vol", period=20), "gt", val(p["max_vol_pct"] * 1.5)))}


def _rel_strength(p):
    return {"entry_rules": grp("AND", cond(ind("rel_strength", period=p["period"]), "gt", val(p["threshold_pts"])),
                               cond(ind("roc", period=p["period"]), "gt", val(0))),
            "exit_rules": grp("OR", cond(ind("rel_strength", period=p["period"]), "lt", val(0)))}


def _rsi(p):
    out = {"entry_rules": grp("AND", cond(ind("rsi", period=p["period"]), "lt", val(p["oversold"]))),
           "exit_rules": grp("OR", cond(ind("rsi", period=p["period"]), "gt", val(50)))}
    if p.get("allow_short"):
        out["short_entry_rules"] = grp("AND", cond(ind("rsi", period=p["period"]), "gt", val(p["overbought"])))
        out["short_exit_rules"] = grp("OR", cond(ind("rsi", period=p["period"]), "lt", val(50)))
    return out


def _bollinger(p):
    return {"entry_rules": grp("AND", cond(PRICE, "lt", ind("bb_lower", period=p["period"], mult=p["mult"]))),
            "exit_rules": grp("OR", cond(PRICE, "ge", ind("bb_mid", period=p["period"])))}


def _dist_ma(p):
    return {"entry_rules": grp("AND", cond(ind("dist_from_sma", period=p["period"]), "lt", val(-p["deviation_pct"]))),
            "exit_rules": grp("OR", cond(ind("dist_from_sma", period=p["period"]), "ge", val(0)))}


def _zscore(p):
    return {"entry_rules": grp("AND", cond(ind("zscore", period=p["period"]), "lt", val(-p["z"]))),
            "exit_rules": grp("OR", cond(ind("zscore", period=p["period"]), "ge", val(0)))}


def _high_breakout(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", ind("rolling_high", period=p["period"]))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("sma", period=p["exit_sma"])))}


def _vol_expansion(p):
    return {"entry_rules": grp("AND", cond(ind("atr_pct", period=14), "gt", val(p["atr_pct"])),
                               cond(PRICE, "gt", ind("rolling_high", period=p["period"]))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("sma", period=p["exit_sma"])))}


def _volume_breakout(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", ind("rolling_high", period=p["period"])),
                               cond(ind("relative_volume", period=20), "gt", val(p["rel_volume"]))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("sma", period=p["exit_sma"])))}


def _price_pct(p):
    return {"entry_rules": grp("AND", cond(PRICE, "pct_change_gte", val(p["rise_pct"]), {"type": "bars_ago", "bars": 1})),
            "exit_rules": grp("OR", cond(PRICE, "pct_change_lte", val(-p["loss_from_entry_pct"]), {"type": "entry_price"}))}


def _price_level(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", val(p["entry_level"]))),
            "exit_rules": grp("OR", cond(PRICE, "lt", val(p["exit_level"])))}


def _vol_threshold(p):
    return {"entry_rules": grp("AND", cond(ind("realized_vol", period=p["period"]), "gt", val(p["enter_above_pct"]))),
            "exit_rules": grp("OR", cond(ind("realized_vol", period=p["period"]), "lt", val(p["exit_below_pct"])))}


def _beta_filter(p):
    return {"entry_rules": grp("AND", cond(ind("sma", period=p["fast"]), "crosses_above", ind("sma", period=p["slow"])),
                               cond(ind("beta", period=p["beta_period"]), "lt", val(p["max_beta"]))),
            "exit_rules": grp("OR", cond(ind("sma", period=p["fast"]), "crosses_below", ind("sma", period=p["slow"])))}


def _gap(p):
    return {"entry_rules": grp("AND", cond(ind("gap_pct"), "gt", val(p["gap_pct"]))),
            "exit_rules": grp("OR"), "risk": {"max_holding_bars": p["hold_bars"]}}


def _multi(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", ind("sma", period=p["trend_period"])),
                               grp("AND", cond(ind("rsi", period=14), "gt", val(50)), cond(ind("rsi", period=14), "lt", val(p["max_rsi"]))),
                               cond(ind("relative_volume", period=20), "gt", val(1.0))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("sma", period=p["trend_period"])), cond(ind("rsi", period=14), "gt", val(80)))}


def _pat(name, **kw):
    return cond(ind("cdl_" + name, **kw), "eq", val(1))


def _candle_reversal(p):
    ctx = dict(trend_bars=p["trend_bars"], trend_pct=p["trend_pct"])
    return {"entry_rules": grp("OR", _pat("bullish_engulfing", **ctx), _pat("hammer", **ctx), _pat("morning_star", **ctx), _pat("piercing_line", **ctx)),
            "exit_rules": grp("OR", _pat("bearish_engulfing", **ctx), _pat("shooting_star", **ctx), _pat("evening_star", **ctx), _pat("dark_cloud_cover", **ctx)),
            "risk": {"stop_loss_pct": p["stop_pct"], "max_holding_bars": p["hold_bars"]}}


def _candle_engulfing_ls(p):
    ctx = dict(trend_bars=p["trend_bars"], trend_pct=p["trend_pct"])
    return {"entry_rules": grp("AND", _pat("bullish_engulfing", **ctx)), "exit_rules": grp("OR", _pat("bearish_engulfing", **ctx)),
            "short_entry_rules": grp("AND", _pat("bearish_engulfing", **ctx)), "short_exit_rules": grp("OR", _pat("bullish_engulfing", **ctx))}


def _candle_strong_bar(p):
    return {"entry_rules": grp("AND", cond(ind("cdl_bullish_candle_pct", min_pct=p["min_body_pct"]), "eq", val(1))),
            "exit_rules": grp("OR"), "risk": {"max_holding_bars": p["hold_bars"], "stop_loss_pct": p["stop_pct"]}}


def P(name, default, lo, hi, step=1, desc=""):
    return {"name": name, "default": default, "min": lo, "max": hi, "step": step, "desc": desc}


PRESETS = [
    {"id": "sma_crossover", "family": "Trend following", "name": "SMA crossover", "build": _sma_cross, "mode": "long_only",
     "desc": "Long when the fast SMA crosses above the slow SMA; exit on the opposite cross.",
     "params": [P("fast", 20, 2, 200), P("slow", 50, 5, 400)], "frequency": "daily or slower", "indicators": ["sma"],
     "limits": "Whipsaws in sideways markets; lags turning points."},
    {"id": "ema_crossover", "family": "Trend following", "name": "EMA crossover", "build": _ema_cross, "mode": "long_only",
     "desc": "Long when the fast EMA crosses above the slow EMA; exit on the opposite cross.",
     "params": [P("fast", 12, 2, 200), P("slow", 26, 5, 400)], "frequency": "daily or slower", "indicators": ["ema"],
     "limits": "Same whipsaw risk as SMA crossovers; more reactive to recent prices."},
    {"id": "macd_crossover", "family": "Trend following", "name": "MACD crossover", "build": _macd, "mode": "long_only",
     "desc": "Long when the MACD line crosses above its signal line; exit on the opposite cross.",
     "params": [P("fast", 12, 2, 100), P("slow", 26, 5, 200), P("signal", 9, 2, 50)], "frequency": "daily", "indicators": ["macd_line", "macd_signal"],
     "limits": "Frequent signals in range-bound markets; costs matter."},
    {"id": "price_above_ma", "family": "Trend following", "name": "Price crosses moving average", "build": _price_ma, "mode": "long_only",
     "desc": "Long when the close crosses above its SMA; exit when it crosses back below.",
     "params": [P("period", 200, 5, 400)], "frequency": "daily", "indicators": ["sma"], "limits": "Needs a long warm-up for long averages."},
    {"id": "donchian_breakout", "family": "Trend following", "name": "Donchian breakout", "build": _donchian, "mode": "long_only",
     "desc": "Long when the close exceeds the highest high of the previous N bars; exit below the lowest low of the previous M bars.",
     "params": [P("entry_period", 20, 5, 250), P("exit_period", 10, 3, 250)], "frequency": "daily", "indicators": ["rolling_high", "rolling_low"],
     "limits": "False breakouts are common; gaps can fill far from the channel."},
    {"id": "trend_filter", "family": "Trend following", "name": "Moving-average trend filter", "build": _trend_filter, "mode": "long_only",
     "desc": "SMA crossover entries allowed only while the close is above a long-term SMA.",
     "params": [P("fast", 20, 2, 100), P("slow", 50, 5, 200), P("filter_period", 200, 50, 400)], "frequency": "daily", "indicators": ["sma"],
     "limits": "Fewer trades, so statistics are weaker."},
    {"id": "fixed_momentum", "family": "Momentum", "name": "Fixed-period momentum", "build": _momentum, "mode": "long_only",
     "desc": "Long while the N-bar rate of change is above a threshold; exit when it turns negative.",
     "params": [P("lookback", 60, 5, 250), P("threshold_pct", 5, 0, 100, 0.5)], "frequency": "daily", "indicators": ["roc"],
     "limits": "Momentum can reverse sharply; sensitive to the lookback."},
    {"id": "momentum_vol_filter", "family": "Momentum", "name": "Momentum with volatility filter", "build": _momentum_vol, "mode": "long_only",
     "desc": "Momentum entry only when annualised 20-bar volatility is below a cap; exits on weak momentum or volatility spikes.",
     "params": [P("lookback", 60, 5, 250), P("threshold_pct", 5, 0, 100, 0.5), P("max_vol_pct", 30, 5, 150)], "frequency": "daily", "indicators": ["roc", "realized_vol"],
     "limits": "Filters may remove most trades."},
    {"id": "relative_strength", "family": "Momentum", "name": "Relative strength vs benchmark", "build": _rel_strength, "mode": "long_only", "needs_benchmark": True,
     "desc": "Long when the N-bar return beats the benchmark by a margin and is positive; exit when it lags the benchmark.",
     "params": [P("period", 60, 5, 250), P("threshold_pts", 2, 0, 50, 0.5)], "frequency": "daily", "indicators": ["rel_strength", "roc"],
     "limits": "Requires a benchmark with matching dates."},
    {"id": "rsi_reversion", "family": "Mean reversion", "name": "RSI oversold / overbought", "build": _rsi, "mode": "long_only",
     "desc": "Long when RSI is below the oversold level; exit when RSI is back above 50. Optional short side.",
     "params": [P("period", 14, 2, 50), P("oversold", 30, 5, 50), P("overbought", 70, 50, 95), P("allow_short", False, 0, 1)], "frequency": "daily", "indicators": ["rsi"],
     "limits": "Can buy persistent downtrends; use a stop-loss."},
    {"id": "bollinger_reversion", "family": "Mean reversion", "name": "Bollinger Band reversion", "build": _bollinger, "mode": "long_only",
     "desc": "Long when the close is below the lower band; exit at the middle band.",
     "params": [P("period", 20, 5, 100), P("mult", 2.0, 0.5, 4, 0.1)], "frequency": "daily", "indicators": ["bb_lower", "bb_mid"],
     "limits": "Bands widen in crashes, so losses can accumulate."},
    {"id": "dist_from_ma", "family": "Mean reversion", "name": "Deviation from moving average", "build": _dist_ma, "mode": "long_only",
     "desc": "Long when the close is more than X% below its SMA; exit when it returns to the SMA.",
     "params": [P("period", 50, 5, 250), P("deviation_pct", 5, 0.5, 40, 0.5)], "frequency": "daily", "indicators": ["dist_from_sma"], "limits": "Falling knives."},
    {"id": "zscore_reversion", "family": "Mean reversion", "name": "Z-score mean reversion", "build": _zscore, "mode": "long_only",
     "desc": "Long when the rolling z-score of the close is below -z; exit when it returns to 0.",
     "params": [P("period", 20, 5, 250), P("z", 2.0, 0.5, 4, 0.1)], "frequency": "daily", "indicators": ["zscore"], "limits": "Assumes stationarity that prices may not have."},
    {"id": "rolling_high_breakout", "family": "Breakout", "name": "Rolling high breakout", "build": _high_breakout, "mode": "long_only",
     "desc": "Long on a close above the previous N-bar high; exit below an SMA.",
     "params": [P("period", 55, 5, 250), P("exit_sma", 20, 3, 100)], "frequency": "daily", "indicators": ["rolling_high", "sma"], "limits": "False breakouts."},
    {"id": "volatility_expansion", "family": "Breakout", "name": "Volatility expansion breakout", "build": _vol_expansion, "mode": "long_only",
     "desc": "Breakout entries only when ATR% exceeds a threshold.",
     "params": [P("atr_pct", 2.5, 0.5, 15, 0.1), P("period", 20, 5, 250), P("exit_sma", 20, 3, 100)], "frequency": "daily", "indicators": ["atr_pct", "rolling_high"], "limits": "High-volatility regimes carry large gaps."},
    {"id": "volume_breakout", "family": "Breakout", "name": "Volume-confirmed breakout", "build": _volume_breakout, "mode": "long_only",
     "desc": "Breakout entries only when relative volume exceeds a multiple of its 20-bar average.",
     "params": [P("period", 20, 5, 250), P("rel_volume", 1.5, 1, 5, 0.1), P("exit_sma", 20, 3, 100)], "frequency": "daily", "indicators": ["rolling_high", "relative_volume"],
     "limits": "Needs reliable volume (not available for most indices)."},
    {"id": "price_pct_rule", "family": "User-defined", "name": "Price percentage rule", "build": _price_pct, "mode": "long_only",
     "desc": "Long after a close at least X% above the previous close; exit when the price is Y% below the trade's entry price.",
     "params": [P("rise_pct", 2, 0.1, 20, 0.1), P("loss_from_entry_pct", 3, 0.1, 50, 0.1)], "frequency": "daily", "indicators": ["close"],
     "limits": "Single-day jumps often partly reverse."},
    {"id": "price_level_rule", "family": "User-defined", "name": "Price level rule", "build": _price_level, "mode": "long_only",
     "desc": "Long when the close is above a fixed price; exit when it falls below another.",
     "params": [P("entry_level", 1000, 0.01, 1000000, 1), P("exit_level", 900, 0.01, 1000000, 1)], "frequency": "any", "indicators": ["close"],
     "limits": "Fixed levels do not adapt to long-term price changes; choose levels using only past data."},
    {"id": "volatility_threshold", "family": "User-defined", "name": "Volatility threshold rule", "build": _vol_threshold, "mode": "long_only",
     "desc": "Long when annualised realised volatility exceeds a level; exit when it falls below another.",
     "params": [P("period", 20, 5, 250), P("enter_above_pct", 25, 5, 200), P("exit_below_pct", 15, 1, 200)], "frequency": "daily", "indicators": ["realized_vol"],
     "limits": "Volatility is not direction; being long in high volatility is not inherently rewarded."},
    {"id": "beta_filter", "family": "User-defined", "name": "Beta filter on SMA crossover", "build": _beta_filter, "mode": "long_only", "needs_benchmark": True,
     "desc": "SMA crossover entries allowed only when rolling beta to the benchmark is below a maximum.",
     "params": [P("fast", 20, 2, 100), P("slow", 50, 5, 200), P("beta_period", 60, 20, 250), P("max_beta", 1.2, 0.1, 3, 0.1)], "frequency": "daily", "indicators": ["sma", "beta"],
     "limits": "Rolling beta estimates are noisy."},
    {"id": "gap_up", "family": "User-defined", "name": "Gap-up with timed exit", "build": _gap, "mode": "long_only",
     "desc": "Long after an open at least X% above the previous close; exit after N bars.",
     "params": [P("gap_pct", 2, 0.1, 20, 0.1), P("hold_bars", 5, 1, 60)], "frequency": "daily", "indicators": ["gap_pct"], "limits": "Entry is the next open, after the gap has already happened."},
    {"id": "candle_reversal", "family": "Candlestick patterns", "name": "Bullish candlestick reversal", "build": _candle_reversal, "mode": "long_only",
     "desc": "Long after a bullish reversal pattern (engulfing, hammer, morning star or piercing line) that follows a fall; exit on a bearish reversal pattern, the stop or a maximum holding time.",
     "params": [P("trend_bars", 3, 0, 20, 1, "Prior bars that must have moved against the pattern (0 = ignore)"), P("trend_pct", 2, 0, 30, 0.5, "Minimum prior move in %"), P("stop_pct", 3, 0.5, 20, 0.5), P("hold_bars", 10, 1, 100)],
     "frequency": "any bar size", "indicators": ["cdl_bullish_engulfing", "cdl_hammer", "cdl_morning_star", "cdl_piercing_line"],
     "limits": "Pattern signals are noisy and often fire in clusters; test across many instruments and bar sizes before trusting them."},
    {"id": "candle_engulfing_ls", "family": "Candlestick patterns", "name": "Engulfing pattern long/short", "build": _candle_engulfing_ls, "mode": "long_short",
     "desc": "Long on a bullish engulfing after a fall, short on a bearish engulfing after a rise; each closes on the opposite pattern.",
     "params": [P("trend_bars", 3, 0, 20), P("trend_pct", 2, 0, 30, 0.5)], "frequency": "any bar size", "indicators": ["cdl_bullish_engulfing", "cdl_bearish_engulfing"],
     "limits": "Shorting needs a borrow/futures route in real markets; costs here are only what you set."},
    {"id": "candle_strong_bar", "family": "Candlestick patterns", "name": "Strong bullish candle momentum", "build": _candle_strong_bar, "mode": "long_only",
     "desc": "Long after a candle whose close is at least X% above its open; exit after N bars or at the stop.",
     "params": [P("min_body_pct", 2, 0.2, 20, 0.1), P("hold_bars", 5, 1, 60), P("stop_pct", 3, 0.5, 20, 0.5)], "frequency": "any bar size", "indicators": ["cdl_bullish_candle_pct"],
     "limits": "Entry is the next open, after the strong candle has already happened."},
    {"id": "multi_condition", "family": "User-defined", "name": "Multi-condition trend + RSI + volume", "build": _multi, "mode": "long_only",
     "desc": "Long when price is above its SMA, RSI is between 50 and a cap, and volume exceeds average; nested groups demonstrate AND logic.",
     "params": [P("trend_period", 50, 10, 250), P("max_rsi", 70, 55, 90)], "frequency": "daily", "indicators": ["sma", "rsi", "relative_volume"], "limits": "Many conditions mean few trades."},
]
from .strategy_presets_extra import EXTRA  # noqa: E402  (imports the helpers defined above)

PRESETS.extend(EXTRA)
# every preset belongs to a section shown separately in the library
for _p in PRESETS:
    _p.setdefault("section", "Candlestick strategies" if _p["family"] == "Candlestick patterns" else "Rule templates" if _p["family"] == "User-defined" else "Indicator strategies")
    if _p["family"] == "Candlestick patterns":
        _p["family"] = "Reversal patterns" if _p["id"] != "candle_strong_bar" else "Percent-based candle rules"
PRESET_MAP = {p["id"]: p for p in PRESETS}


def presets_for_api():
    return [{k: v for k, v in p.items() if k != "build"} for p in PRESETS]


def build_preset(preset_id, params=None, overrides=None):
    """Return a strategy dict (rules + defaults) for the preset with the given parameters."""
    if preset_id not in PRESET_MAP:
        raise KeyError(f"Unknown preset '{preset_id}'.")
    p = PRESET_MAP[preset_id]
    merged = {x["name"]: x["default"] for x in p["params"]}
    for k, v in (params or {}).items():
        if k not in merged:
            raise ValueError(f"Preset '{preset_id}' has no parameter '{k}'.")
        merged[k] = v
    rules = p["build"](merged)
    strat = {"name": p["name"], "preset": preset_id, "description": p["desc"],
             "mode": "long_short" if rules.get("short_entry_rules") else p["mode"],
             "entry_rules": rules["entry_rules"], "exit_rules": rules["exit_rules"]}
    for k in ("short_entry_rules", "short_exit_rules", "risk"):
        if k in rules:
            strat[k] = rules[k]
    overrides = dict(overrides or {})
    if "risk" in overrides and "risk" in strat:
        overrides["risk"] = {**strat["risk"], **overrides["risk"]}
    strat.update(overrides)
    return strat
