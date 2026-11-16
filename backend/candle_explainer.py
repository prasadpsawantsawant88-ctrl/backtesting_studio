"""Worked, step-by-step arithmetic for a candlestick pattern on one bar.

Each rule the detector applies is repeated here with the real prices, the formula, the threshold and PASS / FAIL, e.g.
  Lower wick = (min(open, close) - low) / range = (106.50 - 100.00) / 10.00 = 65.0%   needs >= 60%   PASS
The checks mirror candlestick_patterns._detect line by line; tests/test_candle_explainer.py asserts that every
check passes on every bar where the detector fires, so the explanation cannot drift from the simulation.
Returned lines are {"text": str, "ok": True | False | None}; None marks plain information.
"""
import numpy as np

from .candlestick_patterns import PATTERNS


def _m(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.2f}"


def _pc(x, d=1):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}%"


def anatomy(df, j):
    r = df.iloc[j]
    o, h, l, c = (float(r[k]) for k in ("Open", "High", "Low", "Close"))
    rng = h - l
    top, bot = max(o, c), min(o, c)
    pct = lambda x: x / rng * 100 if rng > 0 else float("nan")
    return {"date": str(df.index[j]).replace(" 00:00:00", ""), "o": o, "h": h, "l": l, "c": c, "rng": rng, "body": abs(c - o), "top": top, "bot": bot,
            "body_pct": pct(abs(c - o)), "up_pct": pct(h - top), "lo_pct": pct(bot - l), "bull": c > o, "bear": c < o}


def _label(n, k):
    """k = 0 is the signal candle (the one that just closed), larger k is further back."""
    if n == 1:
        return "Signal candle"
    if n == 2:
        return "Signal candle" if k == 0 else "Previous candle"
    if n == 3:
        return ["Third candle (signal)", "Middle candle", "First candle"][k]
    return "Signal candle" if k == 0 else f"Candle {n - k} of {n}"


def explain_pattern(df, name, params, g):
    """-> {"candles": [str], "checks": [{"text", "ok"}], "passed": bool}. g is the index of the signal bar."""
    bias, n, desc, defaults = PATTERNS[name]
    P = {**defaults, **(params or {})}
    v = lambda k, d: float(P.get(k, d))
    A = [anatomy(df, g - k) for k in range(n)] if g - n + 1 >= 0 else []
    if not A:
        return {"candles": [], "checks": [{"text": "Not enough earlier bars to show this pattern.", "ok": None}], "passed": False}
    L = lambda k: _label(n, k)
    out = []

    def add(text, ok):
        out.append({"text": text, "ok": bool(ok)})

    # ---- reusable checks ----
    def pct(k, kind, op, thr, word=None):
        a = A[k]
        f = {"body": ("Real body", "|close - open| / range", f"|{_m(a['c'])} - {_m(a['o'])}| / {_m(a['rng'])}", a["body_pct"]),
             "up": ("Upper wick", "(high - max(open, close)) / range", f"({_m(a['h'])} - {_m(a['top'])}) / {_m(a['rng'])}", a["up_pct"]),
             "lo": ("Lower wick", "(min(open, close) - low) / range", f"({_m(a['bot'])} - {_m(a['l'])}) / {_m(a['rng'])}", a["lo_pct"])}[kind]
        val = f[3]
        ok = (val >= thr) if op == ">=" else (val <= thr)
        add(f"{L(k)}: {word or f[0]} = {f[1]} = {f[2]} = {_pc(val)}; needs {op} {thr:g}%", ok)

    def direction(k, bull):
        a = A[k]
        add(f"{L(k)} is {'bullish (an up candle)' if bull else 'bearish (a down candle)'}: close {_m(a['c'])} is {'above' if bull else 'below'} open {_m(a['o'])}", a["bull"] if bull else a["bear"])

    def cmp(text_l, lv, op, text_r, rv, extra=""):
        ok = {"<": lv < rv, "<=": lv <= rv, ">": lv > rv, ">=": lv >= rv}[op]
        words = {"<": "below", "<=": "at or below", ">": "above", ">=": "at or above"}[op]
        add(f"{text_l} {_m(lv)} is {words} {text_r} {_m(rv)}{extra}", ok)

    def near(text_l, lv, text_r, rv):
        tol, c = v("tol_pct", 0.1), A[0]["c"]
        diff, lim = abs(lv - rv), tol / 100 * c
        add(f"{text_l} {_m(lv)} is within {tol:g}% of the close ({_m(lim)}) of {text_r} {_m(rv)}: difference {_m(diff)}", diff <= lim)

    def trend(fall, shift=None):
        tb = int(v("trend_bars", 0))
        if tb <= 0:
            add("Prior-trend filter is off (trend_bars = 0), so the direction before the pattern is not checked.", True)
            return
        s = n if shift is None else shift
        a, b = g - s, g - s - tb
        if b < 0:
            add("Not enough earlier bars for the prior-trend check.", False)
            return
        c1, c0 = float(df["Close"].iloc[a]), float(df["Close"].iloc[b])
        move, thr = (c1 / c0 - 1) * 100, v("trend_pct", 1)
        if shift is None:
            add(f"Prior {'fall' if fall else 'rise'}: close just before the pattern {_m(c1)} vs close {tb} bars earlier {_m(c0)} = {move:+.2f}%; needs {'<= -' if fall else '>= +'}{thr:g}%", move <= -thr if fall else move >= thr)
        else:
            add(f"Prior {'uptrend' if not fall else 'downtrend'}: close {_m(c1)} vs {tb} bars earlier {_m(c0)} = {move:+.2f}%; needs {'<= -' if fall else '>= +'}{thr:g}%", move <= -thr if fall else move >= thr)

    doji = lambda k: pct(k, "body", "<=", v("doji_pct", 5), "Real body (must be a doji)")
    small = lambda k: pct(k, "body", "<=", v("small_pct", 30), "Real body (must be small)")
    long_ = lambda k: pct(k, "body", ">=", v("long_pct", 60), "Real body (must be long)")

    # ---- pattern by pattern, in the same order as the detector ----
    if name == "doji": doji(0)
    elif name == "long_legged_doji": doji(0); pct(0, "up", ">=", v("shadow_pct", 30)); pct(0, "lo", ">=", v("shadow_pct", 30))
    elif name == "dragonfly_doji": doji(0); pct(0, "lo", ">=", v("shadow_pct", 60)); pct(0, "up", "<=", v("tiny_pct", 10)); trend(True)
    elif name == "gravestone_doji": doji(0); pct(0, "up", ">=", v("shadow_pct", 60)); pct(0, "lo", "<=", v("tiny_pct", 10)); trend(False)
    elif name in ("hammer", "hanging_man"):
        small(0); pct(0, "lo", ">=", v("shadow_pct", 60)); pct(0, "up", "<=", v("tiny_pct", 10)); trend(name == "hammer")
    elif name in ("inverted_hammer", "shooting_star"):
        small(0); pct(0, "up", ">=", v("shadow_pct", 60)); pct(0, "lo", "<=", v("tiny_pct", 10)); trend(name == "inverted_hammer")
    elif name == "bullish_marubozu": direction(0, True); pct(0, "body", ">=", v("long_pct", 95), "Real body (must fill the range)")
    elif name == "bearish_marubozu": direction(0, False); pct(0, "body", ">=", v("long_pct", 95), "Real body (must fill the range)")
    elif name == "long_bullish_candle": direction(0, True); long_(0)
    elif name == "long_bearish_candle": direction(0, False); long_(0)
    elif name in ("bullish_candle_pct", "bearish_candle_pct"):
        a, thr = A[0], v("min_pct", 1)
        mv = (a["c"] / a["o"] - 1) * 100 if name.startswith("bullish") else (1 - a["c"] / a["o"]) * 100
        add(f"Candle move = {'(close / open - 1)' if name.startswith('bullish') else '(1 - close / open)'} = {'(' + _m(a['c']) + ' / ' + _m(a['o']) + ' - 1)' if name.startswith('bullish') else '(1 - ' + _m(a['c']) + ' / ' + _m(a['o']) + ')'} = {mv:.2f}%; needs >= {thr:g}%", mv >= thr)
    elif name == "spinning_top":
        small(0)
        add(f"{L(0)}: Real body {_pc(A[0]['body_pct'])} is above the doji limit {v('doji_pct', 5):g}%, so it is not a doji", not (A[0]["body_pct"] <= v("doji_pct", 5)))
        pct(0, "up", ">=", v("shadow_pct", 25)); pct(0, "lo", ">=", v("shadow_pct", 25))
    elif name == "bullish_belt_hold": direction(0, True); long_(0); pct(0, "lo", "<=", v("tiny_pct", 5)); trend(True)
    elif name == "bearish_belt_hold": direction(0, False); long_(0); pct(0, "up", "<=", v("tiny_pct", 5)); trend(False)
    elif name in ("bullish_engulfing", "bearish_engulfing"):
        bu = name.startswith("bullish")
        direction(1, not bu); direction(0, bu)
        if bu: cmp("Signal open", A[0]["o"], "<=", "previous close", A[1]["c"]); cmp("Signal close", A[0]["c"], ">=", "previous open", A[1]["o"])
        else: cmp("Signal open", A[0]["o"], ">=", "previous close", A[1]["c"]); cmp("Signal close", A[0]["c"], "<=", "previous open", A[1]["o"])
        e = v("engulf_pct", 100)
        add(f"Signal body {_m(A[0]['body'])} is at least {e:g}% of the previous body {_m(A[1]['body'])} (= {_m(A[1]['body'] * e / 100)})", A[0]["body"] >= A[1]["body"] * e / 100)
        trend(bu)
    elif name in ("bullish_harami", "bearish_harami"):
        bu = name.startswith("bullish")
        direction(1, not bu); long_(1); direction(0, bu)
        if bu: cmp("Signal open", A[0]["o"], ">", "previous close", A[1]["c"]); cmp("Signal close", A[0]["c"], "<", "previous open", A[1]["o"])
        else: cmp("Signal open", A[0]["o"], "<", "previous close", A[1]["c"]); cmp("Signal close", A[0]["c"], ">", "previous open", A[1]["o"])
        trend(bu)
    elif name in ("bullish_harami_cross", "bearish_harami_cross"):
        bu = name.startswith("bullish")
        direction(1, not bu); long_(1); doji(0)
        cmp("Signal body top", A[0]["top"], "<", "previous body top", A[1]["top"]); cmp("Signal body bottom", A[0]["bot"], ">", "previous body bottom", A[1]["bot"])
        trend(bu)
    elif name in ("piercing_line", "dark_cloud_cover"):
        bu, gap, pp = name == "piercing_line", v("gap_pct", 0) / 100, v("pierce_pct", 50)
        direction(1, not bu); long_(1); direction(0, bu)
        if bu:
            lim = A[1]["c"] * (1 - gap); cmp("Signal open", A[0]["o"], "<=", f"previous close less the {v('gap_pct', 0):g}% gap", lim)
            mid = A[1]["c"] + (A[1]["o"] - A[1]["c"]) * pp / 100; cmp("Signal close", A[0]["c"], ">", f"the {pp:g}% point of the previous body", mid)
            cmp("Signal close", A[0]["c"], "<", "previous open", A[1]["o"])
        else:
            lim = A[1]["c"] * (1 + gap); cmp("Signal open", A[0]["o"], ">=", f"previous close plus the {v('gap_pct', 0):g}% gap", lim)
            mid = A[1]["c"] - (A[1]["c"] - A[1]["o"]) * pp / 100; cmp("Signal close", A[0]["c"], "<", f"the {pp:g}% point of the previous body", mid)
            cmp("Signal close", A[0]["c"], ">", "previous open", A[1]["o"])
        trend(bu)
    elif name == "tweezer_bottom": direction(1, False); direction(0, True); near("Signal low", A[0]["l"], "previous low", A[1]["l"]); trend(True)
    elif name == "tweezer_top": direction(1, True); direction(0, False); near("Signal high", A[0]["h"], "previous high", A[1]["h"]); trend(False)
    elif name == "bullish_kicker": direction(1, False); long_(1); direction(0, True); long_(0); cmp("Signal open", A[0]["o"], ">=", "previous open", A[1]["o"])
    elif name == "bearish_kicker": direction(1, True); long_(1); direction(0, False); long_(0); cmp("Signal open", A[0]["o"], "<=", "previous open", A[1]["o"])
    elif name == "bullish_counterattack": direction(1, False); long_(1); direction(0, True); long_(0); cmp("Signal open", A[0]["o"], "<", "previous close", A[1]["c"]); near("Signal close", A[0]["c"], "previous close", A[1]["c"]); trend(True)
    elif name == "bearish_counterattack": direction(1, True); long_(1); direction(0, False); long_(0); cmp("Signal open", A[0]["o"], ">", "previous close", A[1]["c"]); near("Signal close", A[0]["c"], "previous close", A[1]["c"]); trend(False)
    elif name == "matching_low": direction(1, False); direction(0, False); near("Signal close", A[0]["c"], "previous close", A[1]["c"]); trend(True)
    elif name == "matching_high": direction(1, True); direction(0, True); near("Signal close", A[0]["c"], "previous close", A[1]["c"]); trend(False)
    elif name == "homing_pigeon":
        direction(1, False); direction(0, False); cmp("Signal open", A[0]["o"], "<", "previous open", A[1]["o"]); cmp("Signal close", A[0]["c"], ">", "previous close", A[1]["c"]); trend(True)
    elif name in ("bullish_separating_lines", "bearish_separating_lines"):
        bu = name.startswith("bullish")
        direction(1, not bu); long_(1); direction(0, bu); long_(0); near("Signal open", A[0]["o"], "previous open", A[1]["o"]); trend(not bu, shift=2)
    elif name == "on_neck":
        direction(1, False); long_(1); direction(0, True); cmp("Signal open", A[0]["o"], "<", "previous low", A[1]["l"]); near("Signal close", A[0]["c"], "previous low", A[1]["l"])
    elif name == "inside_bar": cmp("Signal high", A[0]["h"], "<", "previous high", A[1]["h"]); cmp("Signal low", A[0]["l"], ">", "previous low", A[1]["l"])
    elif name == "outside_bar": cmp("Signal high", A[0]["h"], ">", "previous high", A[1]["h"]); cmp("Signal low", A[0]["l"], "<", "previous low", A[1]["l"])
    elif name == "narrow_range":
        k = int(v("period", 7))
        rngs = (df["High"].astype(float) - df["Low"].astype(float)).iloc[max(0, g - k + 1): g + 1]
        add(f"Signal range {_m(A[0]['rng'])} is the narrowest (at or below {_m(float(rngs.min()))}) of the last {k} bars", A[0]["rng"] <= float(rngs.min()) + 1e-12)
    elif name in ("morning_star", "morning_doji_star", "evening_star", "evening_doji_star"):
        bu, dj, gap, rp = name.startswith("morning"), name.endswith("doji_star"), v("gap_pct", 0) / 100, v("recover_pct", 50)
        direction(2, not bu); long_(2)
        doji(1) if dj else small(1)
        if bu: cmp("Middle body top", A[1]["top"], "<", "first close less the gap", A[2]["c"] * (1 - gap))
        else: cmp("Middle body bottom", A[1]["bot"], ">", "first close plus the gap", A[2]["c"] * (1 + gap))
        direction(0, bu); long_(0)
        if bu: cmp("Signal close", A[0]["c"], ">", f"the {rp:g}% point of the first body", A[2]["c"] + (A[2]["o"] - A[2]["c"]) * rp / 100)
        else: cmp("Signal close", A[0]["c"], "<", f"the {rp:g}% point of the first body", A[2]["c"] - (A[2]["c"] - A[2]["o"]) * rp / 100)
        trend(bu)
    elif name in ("bullish_abandoned_baby", "bearish_abandoned_baby"):
        bu = name.startswith("bullish")
        direction(2, not bu); doji(1)
        if bu: cmp("Middle high", A[1]["h"], "<", "first low", A[2]["l"]); cmp("Middle high", A[1]["h"], "<", "signal low", A[0]["l"])
        else: cmp("Middle low", A[1]["l"], ">", "first high", A[2]["h"]); cmp("Middle low", A[1]["l"], ">", "signal high", A[0]["h"])
        direction(0, bu); trend(bu)
    elif name in ("three_white_soldiers", "three_black_crows"):
        bu, t = name == "three_white_soldiers", v("tiny_pct", 25)
        for k in (2, 1, 0): direction(k, bu); long_(k)
        if bu:
            cmp("Second close", A[1]["c"], ">", "first close", A[2]["c"]); cmp("Third close", A[0]["c"], ">", "second close", A[1]["c"])
            cmp("Second open", A[1]["o"], ">", "first open", A[2]["o"]); cmp("Second open", A[1]["o"], "<", "first close", A[2]["c"])
            cmp("Third open", A[0]["o"], ">", "second open", A[1]["o"]); cmp("Third open", A[0]["o"], "<", "second close", A[1]["c"])
            for k in (2, 1, 0): pct(k, "up", "<=", t)
        else:
            cmp("Second close", A[1]["c"], "<", "first close", A[2]["c"]); cmp("Third close", A[0]["c"], "<", "second close", A[1]["c"])
            cmp("Second open", A[1]["o"], "<", "first open", A[2]["o"]); cmp("Second open", A[1]["o"], ">", "first close", A[2]["c"])
            cmp("Third open", A[0]["o"], "<", "second open", A[1]["o"]); cmp("Third open", A[0]["o"], ">", "second close", A[1]["c"])
            for k in (2, 1, 0): pct(k, "lo", "<=", t)
    elif name in ("three_inside_up", "three_inside_down"):
        bu = name.endswith("up")
        direction(2, not bu); long_(2); direction(1, bu)
        if bu: cmp("Second open", A[1]["o"], ">", "first close", A[2]["c"]); cmp("Second close", A[1]["c"], "<", "first open", A[2]["o"]); direction(0, True); cmp("Signal close", A[0]["c"], ">", "first open", A[2]["o"])
        else: cmp("Second open", A[1]["o"], "<", "first close", A[2]["c"]); cmp("Second close", A[1]["c"], ">", "first open", A[2]["o"]); direction(0, False); cmp("Signal close", A[0]["c"], "<", "first open", A[2]["o"])
        trend(bu)
    elif name in ("three_outside_up", "three_outside_down"):
        bu = name.endswith("up")
        direction(2, not bu); direction(1, bu)
        if bu: cmp("Second open", A[1]["o"], "<=", "first close", A[2]["c"]); cmp("Second close", A[1]["c"], ">=", "first open", A[2]["o"]); direction(0, True); cmp("Signal close", A[0]["c"], ">", "second close", A[1]["c"])
        else: cmp("Second open", A[1]["o"], ">=", "first close", A[2]["c"]); cmp("Second close", A[1]["c"], "<=", "first open", A[2]["o"]); direction(0, False); cmp("Signal close", A[0]["c"], "<", "second close", A[1]["c"])
        trend(bu)
    elif name in ("rising_three_methods", "falling_three_methods"):
        bu = name.startswith("rising")
        direction(4, bu); long_(4)
        for k in (3, 2, 1):
            direction(k, not bu); small(k)
            cmp(f"{L(k)} high", A[k]["h"], "<=", "first candle high", A[4]["h"]); cmp(f"{L(k)} low", A[k]["l"], ">=", "first candle low", A[4]["l"])
        direction(0, bu)
        cmp("Signal close", A[0]["c"], ">" if bu else "<", "first candle close", A[4]["c"])
    else:
        add(f"Pattern '{name}' has no step-by-step breakdown.", True)
    mr = v("min_range_pct", 0)
    if mr > 0 and name not in ("bullish_candle_pct", "bearish_candle_pct", "narrow_range"):
        a = A[0]; val = a["rng"] / a["c"] * 100
        add(f"Noise filter: signal range {_m(a['rng'])} / close {_m(a['c'])} = {val:.2f}%; needs >= {mr:g}%", val >= mr)

    # ---- candle table, oldest first ----
    candles = []
    for k in range(n - 1, -1, -1):
        a = A[k]
        kind = "bullish" if a["bull"] else "bearish" if a["bear"] else "flat (open = close)"
        candles.append(f"{L(k)} ({a['date']}): Open {_m(a['o'])}, High {_m(a['h'])}, Low {_m(a['l'])}, Close {_m(a['c'])}. Range = High - Low = {_m(a['h'])} - {_m(a['l'])} = {_m(a['rng'])}. "
                       f"Body {_pc(a['body_pct'])}, upper wick {_pc(a['up_pct'])}, lower wick {_pc(a['lo_pct'])} of the range; {kind}.")
    if name in ("hammer", "hanging_man") and A[0]["body"] > 0 and A[0]["rng"] > 0:
        out.append({"text": f"Lower wick {_m(A[0]['bot'] - A[0]['l'])} is {(A[0]['bot'] - A[0]['l']) / A[0]['body']:.1f} times the real body {_m(A[0]['body'])}, which is what gives the long-tail shape.", "ok": None})
    if name in ("inverted_hammer", "shooting_star") and A[0]["body"] > 0 and A[0]["rng"] > 0:
        out.append({"text": f"Upper wick {_m(A[0]['h'] - A[0]['top'])} is {(A[0]['h'] - A[0]['top']) / A[0]['body']:.1f} times the real body {_m(A[0]['body'])}.", "ok": None})
    graded = [c for c in out if c["ok"] is not None]
    return {"candles": candles, "checks": out, "passed": all(c["ok"] for c in graded)}
