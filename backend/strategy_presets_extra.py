"""More preset strategies: indicator strategies and candlestick-pattern strategies.

Presets are starting points, not claims of profitability. Every one is an ordinary editable rule set.
"""
from .strategy_presets import P, PRICE, cond, grp, ind, val

IND, CDL = "Indicator strategies", "Candlestick strategies"


def pat(name, **kw):
    from .candlestick_patterns import PATTERNS
    known = PATTERNS["" + name][3]
    return cond(ind("cdl_" + name, **{k: v for k, v in kw.items() if k in known}), "eq", val(1))


def ctx(p):
    return {k: p[k] for k in ("trend_bars", "trend_pct") if k in p}


def preset(id, section, family, name, desc, build, params, frequency="any bar size", indicators=(), limits="", mode="long_only", **extra):
    return {"id": id, "section": section, "family": family, "name": name, "desc": desc, "build": build, "mode": mode, "params": params,
            "frequency": frequency, "indicators": list(indicators), "limits": limits or "Whipsaws and false signals are common; test across assets and periods.", **extra}


TREND = [P("trend_bars", 3, 0, 20, 1, "Prior bars that must have moved against the pattern (0 = ignore)"), P("trend_pct", 2, 0, 30, 0.5, "Minimum prior move in %")]
EXIT = [P("stop_pct", 3, 0.5, 20, 0.5, "Stop-loss %"), P("hold_bars", 10, 1, 200, 1, "Maximum bars held")]
LS_LIMIT = "Shorting needs a borrow or futures route in real markets; costs here are only what you set."
PAT_LIMIT = "Candlestick signals are noisy and cluster; test on many instruments and bar sizes before trusting them."


def risk(p):
    return {"stop_loss_pct": p["stop_pct"], "max_holding_bars": p["hold_bars"]}


def long_pattern(*names):
    """Long when any named bullish pattern completes; leave via stop / maximum holding."""
    return lambda p: {"entry_rules": grp("OR", *[pat(n, **ctx(p)) for n in names]), "exit_rules": grp("OR"), "risk": risk(p)}


def long_short_pattern(up, down):
    """Long on a bullish pattern, short on a bearish one; each side closes on the opposite pattern."""
    def build(p):
        return {"entry_rules": grp("AND", pat(up, **ctx(p))), "exit_rules": grp("OR", pat(down, **ctx(p))),
                "short_entry_rules": grp("AND", pat(down, **ctx(p))), "short_exit_rules": grp("OR", pat(up, **ctx(p)))}
    return build


def cross_ls(a, b):
    def build(p):
        A, B = a(p), b(p)
        return {"entry_rules": grp("AND", cond(A, "crosses_above", B)), "exit_rules": grp("OR", cond(A, "crosses_below", B)),
                "short_entry_rules": grp("AND", cond(A, "crosses_below", B)), "short_exit_rules": grp("OR", cond(A, "crosses_above", B))}
    return build


# ---------------- indicator strategies ----------------
def _ema_stack(p):
    f, m, s = (ind("ema", period=p[k]) for k in ("fast", "mid", "slow"))
    return {"entry_rules": grp("AND", cond(f, "gt", m), cond(m, "gt", s), cond(PRICE, "gt", f)), "exit_rules": grp("OR", cond(f, "lt", m))}


def _supertrend(p):
    st = ind("supertrend", period=p["period"], mult=p["mult"])
    return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", st)), "exit_rules": grp("OR", cond(PRICE, "crosses_below", st))}


def _adx_di(p):
    return {"entry_rules": grp("AND", cond(ind("adx", period=14), "gt", val(p["adx_min"])), cond(ind("plus_di", period=14), "crosses_above", ind("minus_di", period=14))),
            "exit_rules": grp("OR", cond(ind("plus_di", period=14), "crosses_below", ind("minus_di", period=14)))}


def _psar(p):
    sar = ind("psar", step=p["step"], max_step=p["max_step"])
    return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", sar)), "exit_rules": grp("OR", cond(PRICE, "crosses_below", sar))}


def _ichimoku(p):
    cloud = [cond(PRICE, "gt", ind("ichimoku_span_a")), cond(PRICE, "gt", ind("ichimoku_span_b"))]
    return {"entry_rules": grp("AND", *cloud, cond(ind("ichimoku_tenkan", period=9), "crosses_above", ind("ichimoku_kijun", period=26))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("ichimoku_kijun", period=26)))}


def _aroon(p):
    return {"entry_rules": grp("AND", cond(ind("aroon_up", period=p["period"]), "crosses_above", ind("aroon_down", period=p["period"]))),
            "exit_rules": grp("OR", cond(ind("aroon_up", period=p["period"]), "crosses_below", ind("aroon_down", period=p["period"])))}


def _price_vs(name, **kw):
    def build(p):
        m = ind(name, **{k: p[k] for k in kw})
        return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", m)), "exit_rules": grp("OR", cond(PRICE, "crosses_below", m))}
    return build


def _vortex(p):
    return {"entry_rules": grp("AND", cond(ind("vortex_plus", period=p["period"]), "crosses_above", ind("vortex_minus", period=p["period"]))),
            "exit_rules": grp("OR", cond(ind("vortex_plus", period=p["period"]), "crosses_below", ind("vortex_minus", period=p["period"])))}


def _zero_cross(name, **kw):
    def build(p):
        i = ind(name, **{k: p[k] for k in kw})
        return {"entry_rules": grp("AND", cond(i, "crosses_above", val(0))), "exit_rules": grp("OR", cond(i, "crosses_below", val(0)))}
    return build


def _alligator(p):
    lips, teeth, jaw = ind("alligator_lips"), ind("alligator_teeth"), ind("alligator_jaw")
    return {"entry_rules": grp("AND", cond(lips, "gt", teeth), cond(teeth, "gt", jaw), cond(PRICE, "gt", lips)), "exit_rules": grp("OR", cond(PRICE, "lt", teeth))}


def _near_52w(p):
    return {"entry_rules": grp("AND", cond(ind("dist_52w_high", period=252), "gt", val(-p["within_pct"]))),
            "exit_rules": grp("OR", cond(ind("dist_52w_high", period=252), "lt", val(-p["exit_pct"])))}


def _rsi50(p):
    return {"entry_rules": grp("AND", cond(ind("rsi", period=p["period"]), "crosses_above", val(50)), cond(PRICE, "gt", ind("sma", period=p["trend"]))),
            "exit_rules": grp("OR", cond(ind("rsi", period=p["period"]), "crosses_below", val(50)))}


def _macd_zero(p):
    m = ind("macd_line", fast=12, slow=26)
    return {"entry_rules": grp("AND", cond(m, "crosses_above", val(0)), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR", cond(m, "crosses_below", val(0)))}


def _tsi(p):
    return {"entry_rules": grp("AND", cond(ind("tsi", long=p["long"], short=p["short"]), "crosses_above", val(0))),
            "exit_rules": grp("OR", cond(ind("tsi", long=p["long"], short=p["short"]), "crosses_below", val(0)))}


def _stoch(p):
    k, d = ind("stoch_k", period=p["period"]), ind("stoch_d", period=p["period"])
    return {"entry_rules": grp("AND", cond(k, "crosses_above", d), cond(k, "lt", val(p["oversold"]))), "exit_rules": grp("OR", cond(k, "gt", val(p["overbought"])))}


def _willr(p):
    w = ind("williams_r", period=p["period"])
    return {"entry_rules": grp("AND", cond(w, "crosses_above", val(-80))), "exit_rules": grp("OR", cond(w, "gt", val(-20)))}


def _cci(p):
    c = ind("cci", period=p["period"])
    return {"entry_rules": grp("AND", cond(c, "crosses_above", val(-100))), "exit_rules": grp("OR", cond(c, "gt", val(100)))}


def _mfi(p):
    m = ind("mfi", period=p["period"])
    return {"entry_rules": grp("AND", cond(m, "lt", val(p["oversold"]))), "exit_rules": grp("OR", cond(m, "gt", val(50)))}


def _connors(p):
    c = ind("connors_rsi")
    return {"entry_rules": grp("AND", cond(c, "lt", val(p["oversold"])), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR", cond(c, "gt", val(p["exit_level"])))}


def _keltner_rev(p):
    return {"entry_rules": grp("AND", cond(PRICE, "lt", ind("keltner_lower", period=p["period"], mult=p["mult"]))), "exit_rules": grp("OR", cond(PRICE, "ge", ind("ema", period=p["period"])))}


def _bb_rsi(p):
    return {"entry_rules": grp("AND", cond(PRICE, "lt", ind("bb_lower", period=20, mult=2.0)), cond(ind("rsi", period=14), "lt", val(p["rsi_max"]))),
            "exit_rules": grp("OR", cond(PRICE, "ge", ind("bb_mid", period=20)))}


def _envelope(p):
    return {"entry_rules": grp("AND", cond(PRICE, "lt", ind("envelope_lower", period=p["period"], pct=p["pct"]))), "exit_rules": grp("OR", cond(PRICE, "ge", ind("sma", period=p["period"])))}


def _fisher(p):
    f, s = ind("fisher", period=p["period"]), ind("fisher_signal", period=p["period"])
    return {"entry_rules": grp("AND", cond(f, "crosses_above", s), cond(f, "lt", val(-1))), "exit_rules": grp("OR", cond(f, "crosses_below", s))}


def _ultimate(p):
    u = ind("ultimate_osc")
    return {"entry_rules": grp("AND", cond(u, "lt", val(p["oversold"]))), "exit_rules": grp("OR", cond(u, "gt", val(p["overbought"])))}


def _bb_break(p):
    return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", ind("bb_upper", period=p["period"], mult=p["mult"]))), "exit_rules": grp("OR", cond(PRICE, "lt", ind("bb_mid", period=p["period"])))}


def _keltner_break(p):
    return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", ind("keltner_upper", period=p["period"], mult=p["mult"]))), "exit_rules": grp("OR", cond(PRICE, "lt", ind("ema", period=p["period"])))}


def _high52_volume(p):
    return {"entry_rules": grp("AND", cond(ind("dist_52w_high", period=252), "gt", val(-1)), cond(ind("relative_volume", period=20), "gt", val(p["rel_volume"]))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("sma", period=p["exit_sma"])))}


def _vwap_trend(p):
    v = ind("vwap", period=p["period"])
    return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", v), cond(ind("rsi", period=14), "gt", val(50))), "exit_rules": grp("OR", cond(PRICE, "crosses_below", v))}


def _vwap_rev(p):
    return {"entry_rules": grp("AND", cond(ind("vwap_dist_pct", period=p["period"]), "lt", val(-p["deviation_pct"]))), "exit_rules": grp("OR", cond(ind("vwap_dist_pct", period=p["period"]), "ge", val(0)))}


def _gap_down(p):
    return {"entry_rules": grp("AND", cond(ind("gap_pct"), "lt", val(-p["gap_pct"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _vol_spike(p):
    return {"entry_rules": grp("AND", cond(ind("relative_volume", period=20), "gt", val(p["rel_volume"])), cond(ind("candle_body_pct"), "gt", val(p["min_body_pct"]))),
            "exit_rules": grp("OR"), "risk": risk(p)}


def _pivot(p):
    return {"entry_rules": grp("AND", cond(PRICE, "crosses_above", ind("pivot_r1", period=p["period"]))), "exit_rules": grp("OR", cond(PRICE, "crosses_below", ind("pivot_pp", period=p["period"])))}


def _cmf_trend(p):
    return {"entry_rules": grp("AND", cond(ind("cmf", period=20), "gt", val(p["cmf_min"])), cond(PRICE, "gt", ind("sma", period=p["trend"]))),
            "exit_rules": grp("OR", cond(ind("cmf", period=20), "lt", val(0)), cond(PRICE, "lt", ind("sma", period=p["trend"])))}


def _obv_rising(p):
    return {"entry_rules": grp("AND", cond(ind("obv"), "rising_for", val(p["bars"])), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR", cond(ind("obv"), "falling_for", val(p["bars"])))}


def _lowvol_uptrend(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", ind("sma", period=p["trend"])), cond(ind("realized_vol", period=20), "lt", val(p["max_vol_pct"]))),
            "exit_rules": grp("OR", cond(PRICE, "lt", ind("sma", period=p["trend"])))}


def _dip_in_uptrend(p):
    return {"entry_rules": grp("AND", cond(PRICE, "gt", ind("sma", period=p["trend"])), cond(PRICE, "pct_change_lte", val(-p["dip_pct"]), {"type": "rolling_high", "period": p["lookback"]})),
            "exit_rules": grp("OR", cond(PRICE, "gt", ind("sma", period=20)))}


def _hma_slope(p):
    return {"entry_rules": grp("AND", cond(ind("hma", period=p["period"]), "rising_for", val(p["bars"]))), "exit_rules": grp("OR", cond(ind("hma", period=p["period"]), "falling_for", val(2)))}


def _golden(p):
    return {"entry_rules": grp("AND", cond(ind("sma", period=p["fast"]), "crosses_above", ind("sma", period=p["slow"]))), "exit_rules": grp("OR", cond(ind("sma", period=p["fast"]), "crosses_below", ind("sma", period=p["slow"])))}


def _rvi(p):
    r = ind("rvi")
    return {"entry_rules": grp("AND", cond(r, "crosses_above", val(50)), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR", cond(r, "crosses_below", val(50)))}


def _ao(p):
    a = ind("awesome_osc")
    return {"entry_rules": grp("AND", cond(a, "crosses_above", val(0))), "exit_rules": grp("OR", cond(a, "crosses_below", val(0)))}


PERIOD = lambda d=14: [P("period", d, 2, 200)]
TREND_P = lambda d=200: P("trend", d, 20, 400, 1, "Trend filter: price must be above this SMA")

INDICATOR_PRESETS = [
    # --- trend following ---
    preset("ema_stack", IND, "Trend following", "Triple EMA alignment", "Long while the fast EMA is above the mid EMA, which is above the slow EMA, and price is above the fast EMA; exit when fast falls below mid.", _ema_stack, [P("fast", 10, 2, 100), P("mid", 20, 5, 200), P("slow", 50, 10, 400)], "daily or slower", ["ema"]),
    preset("supertrend_follow", IND, "Trend following", "SuperTrend follower", "Long when price crosses above the SuperTrend line; exit when it crosses back below.", _supertrend, [P("period", 10, 2, 100), P("mult", 3, 0.5, 10, 0.5)], indicators=["supertrend"]),
    preset("supertrend_ls", IND, "Trend following", "SuperTrend long/short", "Always in the market: long above the SuperTrend line, short below it.", cross_ls(lambda p: PRICE, lambda p: ind("supertrend", period=p["period"], mult=p["mult"])), [P("period", 10, 2, 100), P("mult", 3, 0.5, 10, 0.5)], indicators=["supertrend"], mode="long_short", limits=LS_LIMIT),
    preset("adx_di", IND, "Trend following", "ADX + DI crossover", "Long when +DI crosses above -DI while ADX shows a real trend; exit on the reverse cross.", _adx_di, [P("adx_min", 20, 10, 50)], indicators=["adx", "plus_di", "minus_di"]),
    preset("psar_flip", IND, "Trend following", "Parabolic SAR flip", "Long when price crosses above the SAR dots; exit when it crosses below.", _psar, [P("step", 0.02, 0.005, 0.1, 0.005), P("max_step", 0.2, 0.05, 0.5, 0.05)], indicators=["psar"]),
    preset("ichimoku_cloud", IND, "Trend following", "Ichimoku cloud breakout", "Long when price is above both cloud edges and the conversion line crosses above the base line; exit below the base line.", _ichimoku, [], "daily or slower", ["ichimoku_tenkan", "ichimoku_kijun", "ichimoku_span_a", "ichimoku_span_b"]),
    preset("aroon_cross", IND, "Trend following", "Aroon crossover", "Long when Aroon Up crosses above Aroon Down; exit on the reverse.", _aroon, PERIOD(25), indicators=["aroon_up", "aroon_down"]),
    preset("hma_cross", IND, "Trend following", "Hull MA price cross", "Long when price crosses above the Hull moving average; exit when it crosses below.", _price_vs("hma", period=1), PERIOD(20), indicators=["hma"]),
    preset("kama_cross", IND, "Trend following", "Adaptive MA (KAMA) price cross", "Long when price crosses above Kaufman's adaptive MA, which slows down in choppy markets; exit on the cross below.", _price_vs("kama", period=1), PERIOD(10), indicators=["kama"]),
    preset("vortex_cross", IND, "Trend following", "Vortex crossover", "Long when VI+ crosses above VI-; exit on the reverse.", _vortex, PERIOD(14), indicators=["vortex_plus", "vortex_minus"]),
    preset("trix_zero", IND, "Trend following", "TRIX zero-line cross", "Long when TRIX crosses above zero; exit when it crosses below.", _zero_cross("trix", period=1), PERIOD(15), indicators=["trix"]),
    preset("alligator", IND, "Trend following", "Williams Alligator", "Long when lips > teeth > jaw and price is above the lips (the alligator is 'eating'); exit below the teeth.", _alligator, [], "daily or slower", ["alligator_lips", "alligator_teeth", "alligator_jaw"]),
    preset("golden_cross", IND, "Trend following", "Golden cross (50/200)", "Long when the 50-day SMA crosses above the 200-day SMA; exit on the death cross.", _golden, [P("fast", 50, 5, 200), P("slow", 200, 20, 400)], "daily or slower", ["sma"], limits="Very few trades; very slow to react."),
    preset("lsma_slope", IND, "Trend following", "Hull MA slope", "Long after the Hull MA has risen for N bars in a row; exit after 2 falling bars.", _hma_slope, [P("period", 20, 5, 100), P("bars", 3, 1, 20)], indicators=["hma"]),
    preset("near_52w_high", IND, "Trend following", "Near 52-week high", "Long when price is within X% of its 52-week high; exit when it is more than Y% below it.", _near_52w, [P("within_pct", 3, 0.5, 20, 0.5), P("exit_pct", 12, 2, 40, 1)], "daily", ["dist_52w_high"]),
    # --- momentum ---
    preset("rsi50_trend", IND, "Momentum", "RSI 50 cross in an uptrend", "Long when RSI crosses above 50 while price is above its long SMA; exit when RSI crosses back below 50.", _rsi50, [P("period", 14, 2, 50), TREND_P()], indicators=["rsi", "sma"]),
    preset("macd_zero", IND, "Momentum", "MACD zero-line cross", "Long when the MACD line crosses above zero in an uptrend; exit when it crosses below.", _macd_zero, [TREND_P()], indicators=["macd_line", "sma"]),
    preset("tsi_zero", IND, "Momentum", "True strength index zero cross", "Long when the TSI crosses above zero; exit when it crosses below.", _tsi, [P("long", 25, 5, 60), P("short", 13, 2, 30)], indicators=["tsi"]),
    preset("ao_zero", IND, "Momentum", "Awesome oscillator zero cross", "Long when the Awesome oscillator crosses above zero; exit when it crosses below.", _ao, [], indicators=["awesome_osc"]),
    preset("coppock", IND, "Momentum", "Coppock curve buy", "Long when the Coppock curve crosses above zero; exit when it crosses below.", _zero_cross("coppock"), [], "daily or slower", ["coppock"], limits="Designed for monthly data to catch major bottoms; very few signals."),
    preset("ppo_zero", IND, "Momentum", "Price oscillator (PPO) zero cross", "Long when the percentage price oscillator crosses above zero; exit when it crosses below.", _zero_cross("price_osc"), [], indicators=["price_osc"]),
    preset("rvi_trend", IND, "Momentum", "Relative volatility index 50 cross", "Long when RVI crosses above 50 above the trend SMA; exit when it crosses back below 50.", _rvi, [TREND_P(100)], indicators=["rvi", "sma"]),
    # --- mean reversion ---
    preset("stoch_reversal", IND, "Mean reversion", "Stochastic oversold cross", "Long when %K crosses above %D below the oversold level; exit above the overbought level.", _stoch, [P("period", 14, 3, 50), P("oversold", 20, 5, 40), P("overbought", 80, 60, 95)], indicators=["stoch_k", "stoch_d"]),
    preset("willr_reversal", IND, "Mean reversion", "Williams %R oversold bounce", "Long when %R crosses up through -80; exit above -20.", _willr, PERIOD(14), indicators=["williams_r"]),
    preset("cci_reversal", IND, "Mean reversion", "CCI oversold bounce", "Long when the CCI crosses back above -100; exit above +100.", _cci, PERIOD(20), indicators=["cci"]),
    preset("mfi_reversal", IND, "Mean reversion", "Money flow index oversold", "Long when MFI is below the oversold level; exit above 50.", _mfi, [P("period", 14, 3, 50), P("oversold", 20, 5, 40)], "any bar size (needs volume)", ["mfi"]),
    preset("connors_reversion", IND, "Mean reversion", "Connors RSI pullback", "Long when Connors RSI is very low in an uptrend; exit once it recovers.", _connors, [P("oversold", 10, 2, 30), P("exit_level", 70, 40, 95), TREND_P()], indicators=["connors_rsi", "sma"]),
    preset("keltner_reversion", IND, "Mean reversion", "Keltner channel reversion", "Long when price closes below the lower Keltner band; exit at the middle EMA.", _keltner_rev, [P("period", 20, 5, 100), P("mult", 2, 0.5, 5, 0.5)], indicators=["keltner_lower", "ema"]),
    preset("bb_rsi", IND, "Mean reversion", "Bollinger + RSI double oversold", "Long when price is below the lower Bollinger band and RSI is low; exit at the middle band.", _bb_rsi, [P("rsi_max", 30, 10, 45)], indicators=["bb_lower", "rsi"]),
    preset("envelope_reversion", IND, "Mean reversion", "Envelope reversion", "Long when price closes below the lower percentage envelope of its SMA; exit back at the SMA.", _envelope, [P("period", 20, 5, 100), P("pct", 5, 1, 20, 0.5)], indicators=["envelope_lower", "sma"]),
    preset("fisher_reversal", IND, "Mean reversion", "Fisher transform reversal", "Long when the Fisher transform crosses above its signal below -1; exit on the reverse cross.", _fisher, PERIOD(9), indicators=["fisher", "fisher_signal"]),
    preset("ultimate_reversion", IND, "Mean reversion", "Ultimate oscillator extremes", "Long when the Ultimate oscillator is oversold; exit when it is overbought.", _ultimate, [P("oversold", 30, 10, 45), P("overbought", 70, 55, 90)], indicators=["ultimate_osc"]),
    preset("dip_in_uptrend", IND, "Mean reversion", "Buy the dip in an uptrend", "Long when price is above its long SMA but has dropped X% from its recent high; exit when it recovers above the 20-bar SMA.", _dip_in_uptrend, [P("trend", 200, 20, 400), P("lookback", 50, 10, 250), P("dip_pct", 8, 2, 30, 0.5)], indicators=["sma"]),
    preset("vwap_reversion", IND, "Mean reversion", "VWAP reversion", "Long when price is X% below VWAP; exit when it returns to VWAP. Best on intraday bars (VWAP resets each session).", _vwap_rev, [P("period", 20, 5, 100), P("deviation_pct", 1, 0.2, 10, 0.1)], "intraday", ["vwap_dist_pct"], limits="Needs volume data; intraday positions are not closed at session end."),
    # --- breakout / volatility / volume ---
    preset("bb_breakout", IND, "Breakout", "Bollinger upper-band breakout", "Long when price closes above the upper Bollinger band; exit below the middle band.", _bb_break, [P("period", 20, 5, 100), P("mult", 2, 0.5, 5, 0.5)], indicators=["bb_upper", "bb_mid"]),
    preset("keltner_breakout", IND, "Breakout", "Keltner channel breakout", "Long when price crosses above the upper Keltner band; exit below the EMA.", _keltner_break, [P("period", 20, 5, 100), P("mult", 2, 0.5, 5, 0.5)], indicators=["keltner_upper", "ema"]),
    preset("high52_volume", IND, "Breakout", "52-week high with volume", "Long when price is at its 52-week high on heavy volume; exit below a moving average.", _high52_volume, [P("rel_volume", 1.5, 1, 5, 0.1), P("exit_sma", 50, 5, 200)], "daily", ["dist_52w_high", "relative_volume"]),
    preset("pivot_breakout", IND, "Breakout", "Pivot resistance breakout", "Long when price crosses above the first pivot resistance of the last N bars; exit below the pivot point.", _pivot, [P("period", 5, 1, 60)], indicators=["pivot_r1", "pivot_pp"]),
    preset("vol_spike", IND, "Breakout", "Volume spike on an up candle", "Long after a bar with unusually high volume that closed up by at least X%; exit via the stop or maximum holding time.", _vol_spike, [P("rel_volume", 2, 1, 10, 0.5), P("min_body_pct", 0.5, 0.1, 10, 0.1)] + EXIT, indicators=["relative_volume", "candle_body_pct"]),
    preset("vwap_trend", IND, "Breakout", "VWAP trend (intraday)", "Long when price crosses above VWAP with RSI above 50; exit when it crosses back below. Best on intraday bars.", _vwap_trend, [P("period", 20, 5, 100)], "intraday", ["vwap", "rsi"], limits="Needs volume data; intraday positions are not closed at session end."),
    preset("cmf_trend", IND, "Volume", "Chaikin money flow + trend", "Long when money flow is positive and price is above its SMA; exit when either fails.", _cmf_trend, [P("cmf_min", 0.1, 0, 0.5, 0.05), TREND_P(50)], "any bar size (needs volume)", ["cmf", "sma"]),
    preset("obv_rising", IND, "Volume", "On-balance volume trend", "Long when OBV has risen for N bars while price is above its SMA; exit after N falling OBV bars.", _obv_rising, [P("bars", 5, 2, 30), TREND_P(50)], "any bar size (needs volume)", ["obv", "sma"]),
    preset("gap_down_bounce", IND, "Volatility", "Gap-down bounce", "Long after a gap down of at least X%; exit via the stop or maximum holding time.", _gap_down, [P("gap_pct", 2, 0.5, 10, 0.25)] + EXIT, indicators=["gap_pct"]),
    preset("lowvol_uptrend", IND, "Volatility", "Low-volatility uptrend", "Long when price is above its long SMA and realised volatility is below a ceiling; exit when the trend breaks.", _lowvol_uptrend, [TREND_P(100), P("max_vol_pct", 25, 5, 80)], "daily or slower", ["sma", "realized_vol"]),
]


# ---------------- candlestick strategies ----------------
def _hammer_rsi(p):
    return {"entry_rules": grp("AND", pat("hammer", **ctx(p)), cond(ind("rsi", period=14), "lt", val(p["rsi_max"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _engulf_trend(p):
    return {"entry_rules": grp("AND", pat("bullish_engulfing", trend_bars=0), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR", pat("bearish_engulfing", trend_bars=0)), "risk": risk(p)}


def _engulf_volume(p):
    return {"entry_rules": grp("AND", pat("bullish_engulfing", **ctx(p)), cond(ind("relative_volume", period=20), "gt", val(p["rel_volume"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _star_bb(p):
    return {"entry_rules": grp("AND", pat("morning_star", **ctx(p)), cond(ind("low"), "lt", ind("bb_lower", period=20, mult=2.0))), "exit_rules": grp("OR", cond(PRICE, "ge", ind("bb_mid", period=20))), "risk": risk(p)}


def _pattern_52w_low(p):
    return {"entry_rules": grp("AND", grp("OR", pat("hammer", **ctx(p)), pat("bullish_engulfing", **ctx(p)), pat("morning_star", **ctx(p))), cond(ind("dist_52w_low", period=252), "lt", val(p["within_pct"]))),
            "exit_rules": grp("OR"), "risk": risk(p)}


def _confluence(p):
    return {"entry_rules": grp("AND", cond(ind("cdl_bullish_count"), "ge", val(p["min_patterns"]))), "exit_rules": grp("OR", cond(ind("cdl_bearish_count"), "ge", val(1))), "risk": risk(p)}


def _marubozu(p):
    return {"entry_rules": grp("AND", pat("bullish_marubozu", long_pct=p["body_pct"])), "exit_rules": grp("OR", pat("bearish_marubozu", long_pct=p["body_pct"])), "risk": risk(p)}


def _marubozu_ls(p):
    return {"entry_rules": grp("AND", pat("bullish_marubozu", long_pct=p["body_pct"])), "exit_rules": grp("OR", pat("bearish_marubozu", long_pct=p["body_pct"])),
            "short_entry_rules": grp("AND", pat("bearish_marubozu", long_pct=p["body_pct"])), "short_exit_rules": grp("OR", pat("bullish_marubozu", long_pct=p["body_pct"]))}


def _three_methods(p):
    return {"entry_rules": grp("AND", pat("rising_three_methods"), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR", pat("falling_three_methods")), "risk": risk(p)}


def _inside_bar_trend(p):
    return {"entry_rules": grp("AND", pat("inside_bar"), cond(PRICE, "gt", ind("sma", period=p["trend"])), cond(ind("candle_body_pct"), "gt", val(0))), "exit_rules": grp("OR"), "risk": risk(p)}


def _nr7(p):
    return {"entry_rules": grp("AND", pat("narrow_range", period=p["period"]), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _outside_bull(p):
    return {"entry_rules": grp("AND", pat("outside_bar"), cond(ind("candle_body_pct"), "gt", val(p["min_body_pct"])), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _pct_candle_ls(p):
    return {"entry_rules": grp("AND", cond(ind("cdl_bullish_candle_pct", min_pct=p["min_pct"]), "eq", val(1))), "exit_rules": grp("OR", cond(ind("cdl_bearish_candle_pct", min_pct=p["min_pct"]), "eq", val(1))),
            "short_entry_rules": grp("AND", cond(ind("cdl_bearish_candle_pct", min_pct=p["min_pct"]), "eq", val(1))), "short_exit_rules": grp("OR", cond(ind("cdl_bullish_candle_pct", min_pct=p["min_pct"]), "eq", val(1)))}


def _red_streak(p):
    return {"entry_rules": grp("AND", cond(ind("bear_candle_streak"), "ge", val(p["streak"]))), "exit_rules": grp("OR", cond(ind("candle_body_pct"), "gt", val(0))), "risk": risk(p)}


def _green_streak(p):
    return {"entry_rules": grp("AND", cond(ind("bull_candle_streak"), "ge", val(p["streak"])), cond(PRICE, "gt", ind("sma", period=p["trend"]))), "exit_rules": grp("OR", cond(ind("candle_body_pct"), "lt", val(0))), "risk": risk(p)}


def _big_red_fade(p):
    return {"entry_rules": grp("AND", cond(ind("candle_body_pct"), "lt", val(-p["drop_pct"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _shadow_reject(p):
    return {"entry_rules": grp("AND", cond(ind("candle_lower_shadow_pct"), "gt", val(p["shadow_pct"])), cond(ind("candle_close_location_pct"), "gt", val(70))), "exit_rules": grp("OR"), "risk": risk(p)}


def _close_high(p):
    return {"entry_rules": grp("AND", cond(ind("candle_close_location_pct"), "gt", val(p["location_pct"])), cond(ind("candle_body_pct"), "gt", val(p["min_body_pct"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _gap_hammer(p):
    return {"entry_rules": grp("AND", pat("hammer", **ctx(p)), cond(ind("gap_pct"), "lt", val(-p["gap_pct"]))), "exit_rules": grp("OR"), "risk": risk(p)}


def _vwap_hammer(p):
    return {"entry_rules": grp("AND", grp("OR", pat("hammer", **ctx(p)), pat("bullish_engulfing", **ctx(p))), cond(ind("vwap_dist_pct", period=20), "lt", val(0))), "exit_rules": grp("OR", cond(ind("vwap_dist_pct", period=20), "gt", val(0))), "risk": risk(p)}


def _vwap_engulf_ls(p):
    return {"entry_rules": grp("AND", pat("bullish_engulfing", **ctx(p)), cond(PRICE, "gt", ind("vwap", period=20))), "exit_rules": grp("OR", pat("bearish_engulfing", **ctx(p))),
            "short_entry_rules": grp("AND", pat("bearish_engulfing", **ctx(p)), cond(PRICE, "lt", ind("vwap", period=20))), "short_exit_rules": grp("OR", pat("bullish_engulfing", **ctx(p)))}


def _any_reversal_ls(p):
    up = ["bullish_engulfing", "hammer", "morning_star", "piercing_line", "tweezer_bottom", "bullish_harami"]
    dn = ["bearish_engulfing", "shooting_star", "evening_star", "dark_cloud_cover", "tweezer_top", "bearish_harami"]
    return {"entry_rules": grp("OR", *[pat(n, **ctx(p)) for n in up]), "exit_rules": grp("OR", *[pat(n, **ctx(p)) for n in dn]),
            "short_entry_rules": grp("OR", *[pat(n, **ctx(p)) for n in dn]), "short_exit_rules": grp("OR", *[pat(n, **ctx(p)) for n in up])}


def _soldiers_crows(p):
    return {"entry_rules": grp("AND", pat("three_white_soldiers")), "exit_rules": grp("OR", pat("three_black_crows")), "short_entry_rules": grp("AND", pat("three_black_crows")), "short_exit_rules": grp("OR", pat("three_white_soldiers"))}


MIN_REL = P("rel_volume", 1.5, 1, 5, 0.1, "Volume vs its 20-bar average")
REV, CONT, FILT, PCT, INTRA = "Reversal patterns", "Continuation patterns", "Pattern + indicator filter", "Percent-based candle rules", "Intraday candle strategies"

CANDLE_PRESETS = [
    # --- reversal: long only ---
    preset("cdl_hammer", CDL, REV, "Hammer after a fall", "Long after a hammer that follows a decline; exit via the stop or maximum holding time.", long_pattern("hammer"), TREND + EXIT, indicators=["cdl_hammer"], limits=PAT_LIMIT),
    preset("cdl_morning_star", CDL, REV, "Morning star", "Long after a morning star (long down candle, small gap-down candle, long up candle).", long_pattern("morning_star", "morning_doji_star"), TREND + EXIT, indicators=["cdl_morning_star", "cdl_morning_doji_star"], limits=PAT_LIMIT),
    preset("cdl_piercing", CDL, REV, "Piercing line", "Long after a piercing line that follows a decline.", long_pattern("piercing_line"), TREND + EXIT, indicators=["cdl_piercing_line"], limits=PAT_LIMIT),
    preset("cdl_tweezer_bottom", CDL, REV, "Tweezer bottom", "Long after two candles with the same low at the end of a decline.", long_pattern("tweezer_bottom"), TREND + EXIT, indicators=["cdl_tweezer_bottom"], limits=PAT_LIMIT),
    preset("cdl_harami_long", CDL, REV, "Bullish harami and harami cross", "Long after a bullish harami or harami cross at the end of a decline.", long_pattern("bullish_harami", "bullish_harami_cross"), TREND + EXIT, indicators=["cdl_bullish_harami", "cdl_bullish_harami_cross"], limits=PAT_LIMIT),
    preset("cdl_three_inside_up", CDL, REV, "Three inside up / three outside up", "Long after a confirmed bullish harami or engulfing (the third candle confirms).", long_pattern("three_inside_up", "three_outside_up"), TREND + EXIT, indicators=["cdl_three_inside_up", "cdl_three_outside_up"], limits=PAT_LIMIT),
    preset("cdl_abandoned_baby_long", CDL, REV, "Bullish abandoned baby", "Long after a doji that gaps away from both neighbours, then an up candle.", long_pattern("bullish_abandoned_baby"), TREND + EXIT, indicators=["cdl_bullish_abandoned_baby"], limits=PAT_LIMIT + " True gaps are rare on 24-hour or continuous data."),
    preset("cdl_dragonfly", CDL, REV, "Dragonfly doji", "Long after a dragonfly doji (long lower shadow, no upper shadow) at the end of a decline.", long_pattern("dragonfly_doji"), TREND + EXIT, indicators=["cdl_dragonfly_doji"], limits=PAT_LIMIT),
    preset("cdl_homing_pigeon", CDL, REV, "Homing pigeon / matching low", "Long after a homing pigeon or matching low following a decline.", long_pattern("homing_pigeon", "matching_low"), TREND + EXIT, indicators=["cdl_homing_pigeon", "cdl_matching_low"], limits=PAT_LIMIT),
    preset("cdl_belt_hold_long", CDL, REV, "Bullish belt hold", "Long after a long up candle that opened at its low following a decline.", long_pattern("bullish_belt_hold"), TREND + EXIT, indicators=["cdl_bullish_belt_hold"], limits=PAT_LIMIT),
    preset("cdl_kicker_long", CDL, REV, "Bullish kicker", "Long after a bullish kicker: a down candle followed by an up candle opening at or above its open.", long_pattern("bullish_kicker"), EXIT, indicators=["cdl_bullish_kicker"], limits=PAT_LIMIT),
    preset("cdl_reversal_any", CDL, REV, "Any bullish reversal pattern", "Long on any of six bullish reversal patterns; exit via the stop or maximum holding time.", long_pattern("bullish_engulfing", "hammer", "morning_star", "piercing_line", "tweezer_bottom", "bullish_harami"), TREND + EXIT, indicators=["cdl_bullish_engulfing", "cdl_hammer", "cdl_morning_star"], limits=PAT_LIMIT),
    # --- reversal: long and short ---
    preset("cdl_morning_evening_ls", CDL, REV, "Morning / evening star long-short", "Long on a morning star, short on an evening star; each closes on the opposite star.", long_short_pattern("morning_star", "evening_star"), TREND, indicators=["cdl_morning_star", "cdl_evening_star"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_hammer_star_ls", CDL, REV, "Hammer / shooting star long-short", "Long on a hammer after a fall, short on a shooting star after a rise.", long_short_pattern("hammer", "shooting_star"), TREND, indicators=["cdl_hammer", "cdl_shooting_star"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_piercing_cloud_ls", CDL, REV, "Piercing line / dark cloud long-short", "Long on a piercing line, short on a dark cloud cover.", long_short_pattern("piercing_line", "dark_cloud_cover"), TREND, indicators=["cdl_piercing_line", "cdl_dark_cloud_cover"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_tweezer_ls", CDL, REV, "Tweezer bottom / top long-short", "Long on a tweezer bottom, short on a tweezer top.", long_short_pattern("tweezer_bottom", "tweezer_top"), TREND, indicators=["cdl_tweezer_bottom", "cdl_tweezer_top"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_harami_ls", CDL, REV, "Harami long-short", "Long on a bullish harami, short on a bearish harami.", long_short_pattern("bullish_harami", "bearish_harami"), TREND, indicators=["cdl_bullish_harami", "cdl_bearish_harami"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_harami_cross_ls", CDL, REV, "Harami cross long-short", "Long on a bullish harami cross, short on a bearish harami cross.", long_short_pattern("bullish_harami_cross", "bearish_harami_cross"), TREND, indicators=["cdl_bullish_harami_cross", "cdl_bearish_harami_cross"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_three_inside_ls", CDL, REV, "Three inside up / down long-short", "Long on three inside up, short on three inside down.", long_short_pattern("three_inside_up", "three_inside_down"), TREND, indicators=["cdl_three_inside_up", "cdl_three_inside_down"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_three_outside_ls", CDL, REV, "Three outside up / down long-short", "Long on three outside up, short on three outside down.", long_short_pattern("three_outside_up", "three_outside_down"), TREND, indicators=["cdl_three_outside_up", "cdl_three_outside_down"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_abandoned_baby_ls", CDL, REV, "Abandoned baby long-short", "Long on a bullish abandoned baby, short on a bearish one.", long_short_pattern("bullish_abandoned_baby", "bearish_abandoned_baby"), TREND, indicators=["cdl_bullish_abandoned_baby", "cdl_bearish_abandoned_baby"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_doji_ls", CDL, REV, "Dragonfly / gravestone doji long-short", "Long on a dragonfly doji after a fall, short on a gravestone doji after a rise.", long_short_pattern("dragonfly_doji", "gravestone_doji"), TREND, indicators=["cdl_dragonfly_doji", "cdl_gravestone_doji"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_belt_hold_ls", CDL, REV, "Belt hold long-short", "Long on a bullish belt hold, short on a bearish belt hold.", long_short_pattern("bullish_belt_hold", "bearish_belt_hold"), TREND, indicators=["cdl_bullish_belt_hold", "cdl_bearish_belt_hold"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_kicker_ls", CDL, REV, "Kicker long-short", "Long on a bullish kicker, short on a bearish kicker.", long_short_pattern("bullish_kicker", "bearish_kicker"), [], indicators=["cdl_bullish_kicker", "cdl_bearish_kicker"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_counterattack_ls", CDL, REV, "Counterattack long-short", "Long on a bullish counterattack, short on a bearish counterattack.", long_short_pattern("bullish_counterattack", "bearish_counterattack"), TREND, indicators=["cdl_bullish_counterattack", "cdl_bearish_counterattack"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_any_reversal_ls", CDL, REV, "Any reversal pattern long-short", "Long on any of six bullish reversal patterns, short on any of six bearish ones.", _any_reversal_ls, TREND, indicators=["cdl_bullish_engulfing", "cdl_bearish_engulfing"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    # --- continuation ---
    preset("cdl_soldiers_crows", CDL, CONT, "Three white soldiers / three black crows", "Long after three white soldiers, short after three black crows (momentum continuation).", _soldiers_crows, [], indicators=["cdl_three_white_soldiers", "cdl_three_black_crows"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_soldiers_long", CDL, CONT, "Three white soldiers", "Long after three white soldiers; exit via the stop or maximum holding time.", lambda p: {"entry_rules": grp("AND", pat("three_white_soldiers")), "exit_rules": grp("OR"), "risk": risk(p)}, EXIT, indicators=["cdl_three_white_soldiers"], limits=PAT_LIMIT),
    preset("cdl_three_methods", CDL, CONT, "Rising three methods in an uptrend", "Long on rising three methods above the trend SMA; exit on falling three methods.", _three_methods, [TREND_P(50)] + EXIT, indicators=["cdl_rising_three_methods", "cdl_falling_three_methods"], limits=PAT_LIMIT + " This pattern is rare."),
    preset("cdl_marubozu", CDL, CONT, "Marubozu momentum", "Long after a bullish marubozu (strong candle, almost no shadows); exit on a bearish marubozu.", _marubozu, [P("body_pct", 95, 80, 100, 1, "Body as % of the bar range")] + EXIT, indicators=["cdl_bullish_marubozu", "cdl_bearish_marubozu"], limits=PAT_LIMIT),
    preset("cdl_marubozu_ls", CDL, CONT, "Marubozu momentum long-short", "Long after a bullish marubozu, short after a bearish marubozu.", _marubozu_ls, [P("body_pct", 95, 80, 100, 1)], indicators=["cdl_bullish_marubozu", "cdl_bearish_marubozu"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_separating_lines", CDL, CONT, "Separating lines continuation", "Long on bullish separating lines, short on bearish separating lines.", long_short_pattern("bullish_separating_lines", "bearish_separating_lines"), TREND, indicators=["cdl_bullish_separating_lines", "cdl_bearish_separating_lines"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT),
    preset("cdl_inside_bar_trend", CDL, CONT, "Inside bar in an uptrend", "Long after an up-closing inside bar above the trend SMA; exit via stop or maximum holding time.", _inside_bar_trend, [TREND_P(50)] + EXIT, indicators=["cdl_inside_bar"], limits=PAT_LIMIT),
    preset("cdl_nr7_trend", CDL, CONT, "NR7 narrow range in an uptrend", "Long after the narrowest range of the last N bars above the trend SMA (compression before expansion).", _nr7, [P("period", 7, 3, 30), TREND_P(50)] + EXIT, indicators=["cdl_narrow_range"], limits=PAT_LIMIT),
    preset("cdl_outside_bull", CDL, CONT, "Bullish outside bar in an uptrend", "Long after an up-closing outside bar above the trend SMA.", _outside_bull, [P("min_body_pct", 0.5, 0.1, 10, 0.1), TREND_P(50)] + EXIT, indicators=["cdl_outside_bar"], limits=PAT_LIMIT),
    # --- pattern + indicator filters ---
    preset("cdl_hammer_rsi", CDL, FILT, "Hammer + RSI oversold", "Long on a hammer only when RSI is also oversold.", _hammer_rsi, [P("rsi_max", 35, 10, 50)] + TREND + EXIT, indicators=["cdl_hammer", "rsi"], limits=PAT_LIMIT),
    preset("cdl_engulf_trend", CDL, FILT, "Bullish engulfing above the 200 SMA", "Long on a bullish engulfing candle only when price is above its long SMA; exit on a bearish engulfing.", _engulf_trend, [TREND_P()] + EXIT, indicators=["cdl_bullish_engulfing", "cdl_bearish_engulfing", "sma"], limits=PAT_LIMIT),
    preset("cdl_engulf_volume", CDL, FILT, "Bullish engulfing on high volume", "Long on a bullish engulfing candle with above-average volume.", _engulf_volume, [MIN_REL] + TREND + EXIT, "any bar size (needs volume)", ["cdl_bullish_engulfing", "relative_volume"], limits=PAT_LIMIT),
    preset("cdl_star_bb", CDL, FILT, "Morning star at the lower Bollinger band", "Long on a morning star whose low pierced the lower Bollinger band; exit at the middle band.", _star_bb, TREND + EXIT, indicators=["cdl_morning_star", "bb_lower"], limits=PAT_LIMIT),
    preset("cdl_52w_low", CDL, FILT, "Bullish pattern near the 52-week low", "Long on a hammer, engulfing or morning star when price is within X% of its 52-week low.", _pattern_52w_low, [P("within_pct", 10, 1, 50, 1)] + TREND + EXIT, "daily", ["cdl_hammer", "dist_52w_low"], limits=PAT_LIMIT),
    preset("cdl_confluence", CDL, FILT, "Pattern confluence", "Long when at least N bullish patterns complete on the same bar; exit when any bearish pattern appears.", _confluence, [P("min_patterns", 2, 1, 6)] + EXIT, indicators=["cdl_bullish_count", "cdl_bearish_count"], limits=PAT_LIMIT),
    preset("cdl_gap_hammer", CDL, FILT, "Gap-down hammer", "Long on a hammer that opened with a gap down of at least X%.", _gap_hammer, [P("gap_pct", 1, 0.2, 10, 0.2)] + TREND + EXIT, indicators=["cdl_hammer", "gap_pct"], limits=PAT_LIMIT),
    # --- percent-based candle rules ---
    preset("cdl_pct_ls", CDL, PCT, "Big candle momentum long-short", "Long after a candle closing X% or more above its open, short after one closing X% below.", _pct_candle_ls, [P("min_pct", 1.5, 0.2, 20, 0.1)], indicators=["cdl_bullish_candle_pct", "cdl_bearish_candle_pct"], mode="long_short", limits=LS_LIMIT),
    preset("cdl_red_streak", CDL, PCT, "N red candles in a row (reversal)", "Long after N consecutive down candles; exit on the first up candle or the stop.", _red_streak, [P("streak", 3, 2, 10)] + EXIT, indicators=["bear_candle_streak"], limits="Catching falling prices; the stop matters."),
    preset("cdl_green_streak", CDL, PCT, "N green candles in a row (momentum)", "Long after N consecutive up candles above the trend SMA; exit on the first down candle.", _green_streak, [P("streak", 3, 2, 10), TREND_P(50)] + EXIT, indicators=["bull_candle_streak"]),
    preset("cdl_big_red_fade", CDL, PCT, "Big red candle fade", "Long after a candle that fell at least X% from open to close; exit via the stop or maximum holding time.", _big_red_fade, [P("drop_pct", 3, 0.5, 20, 0.5)] + EXIT, indicators=["candle_body_pct"], limits="Fades can run into real bad news; stops matter."),
    preset("cdl_shadow_reject", CDL, PCT, "Long lower-shadow rejection", "Long after a candle with a lower shadow of at least X% of price that closed in the top 30% of its range.", _shadow_reject, [P("shadow_pct", 1.5, 0.2, 10, 0.1)] + EXIT, indicators=["candle_lower_shadow_pct", "candle_close_location_pct"]),
    preset("cdl_close_high", CDL, PCT, "Close near the high", "Long after an up candle that closed in the top X% of its range with a body of at least Y%.", _close_high, [P("location_pct", 90, 60, 100, 1), P("min_body_pct", 1, 0.2, 10, 0.1)] + EXIT, indicators=["candle_close_location_pct", "candle_body_pct"]),
    # --- intraday ---
    preset("cdl_vwap_reversal", CDL, INTRA, "Hammer / engulfing below VWAP", "Long on a hammer or bullish engulfing while price is below VWAP; exit when it crosses back above VWAP. Use 5m to 1h bars.", _vwap_hammer, TREND + EXIT, "intraday", ["cdl_hammer", "cdl_bullish_engulfing", "vwap_dist_pct"], limits=PAT_LIMIT + " Intraday positions are not closed at session end."),
    preset("cdl_vwap_engulf_ls", CDL, INTRA, "Engulfing with VWAP side filter", "Long on bullish engulfing above VWAP, short on bearish engulfing below VWAP. Use 5m to 1h bars.", _vwap_engulf_ls, TREND, "intraday", ["cdl_bullish_engulfing", "cdl_bearish_engulfing", "vwap"], mode="long_short", limits=PAT_LIMIT + " " + LS_LIMIT + " Intraday positions are not closed at session end."),
]

EXTRA = INDICATOR_PRESETS + CANDLE_PRESETS
