"""PDF research report built with reportlab from the stored result (same numbers as the UI)."""
import io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .export_service import inr
from .indicators import CATALOG, PRICE_FIELDS
from .strategy_schema import _condition_text, _is_group, walk_conditions

# reportlab's built-in fonts have no Rupee glyph, so the PDF writes "INR " instead of the symbol.
def _money(x):
    return inr(x).replace("₹", "INR ")


def _chart(run, kind, dpi=130):
    fig, ax = plt.subplots(figsize=(8, 3))
    eq = pd.DataFrame(run["equity"]); eq["date"] = pd.to_datetime(eq["date"])
    if kind == "equity":
        ax.plot(eq["date"], eq["equity"], label="Strategy", color="#1f6feb")
        bh = pd.DataFrame(run["buy_hold_equity"]); bh["date"] = pd.to_datetime(bh["date"])
        ax.plot(bh["date"], bh["equity"], label="Buy & hold (same costs)", color="#8b949e")
        if run["benchmark"].get("available"):
            b = pd.DataFrame(run["benchmark"]["equity"]); b["date"] = pd.to_datetime(b["date"])
            ax.plot(b["date"], b["equity"], label="Benchmark", color="#d29922", linestyle="--")
        ax.legend(fontsize=7); ax.set_title("Equity curve (INR)", fontsize=9)
    else:
        ax.fill_between(eq["date"], eq["drawdown_pct"], 0, color="#cf222e", alpha=0.5)
        ax.set_title("Drawdown (%)", fontsize=9)
    ax.tick_params(labelsize=7); ax.grid(alpha=0.25)
    buf = io.BytesIO(); fig.tight_layout(); fig.savefig(buf, format="png", dpi=dpi); plt.close(fig); buf.seek(0)
    return Image(buf, width=17 * cm, height=6.4 * cm)



GREEN, RED = "#1a7f37", "#cf222e"
EVENT_SUFFIX = " (event, on the bar of the cross)"
MAX_JOURNAL = 200          # trades written out in full
MAX_TRADE_CHARTS = 40      # trades that also get their own zoomed chart


def _k(s):
    s = str(s)
    return s[:-9] if s.endswith(" 00:00:00") else s


def _rich(text):
    """Escape text for a reportlab Paragraph but keep our own <b>/<font> tags (passed in via {b}..{/b})."""
    t = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return t.replace("{b}", "<b>").replace("{/b}", "</b>").replace("{g}", f'<font color="{GREEN}">').replace("{r}", f'<font color="{RED}">').replace("{/c}", "</font>")


def _signed(x):
    return ("+" if x >= 0 else "-") + _money(abs(x))


def _pnl_markup(x, ret=None):
    col = "{g}" if x >= 0 else "{r}"
    return f"{col}{_signed(x)}" + (f" ({ret:+.2f}%)" if ret is not None else "") + "{/c}"


def _rule_lines(group, level=0):
    """A rule group as indented plain-English lines."""
    pad = "&nbsp;" * 6 * level
    logic = group.get("logic", "AND")
    head = {"AND": "ALL of these must be true:", "OR": "ANY ONE of these is enough:", "NOT": "NONE of these may be true:"}[logic]
    lines = [f"{pad}{head}"]
    for n in group.get("conditions", []):
        if _is_group(n):
            lines += _rule_lines(n, level + 1)
        else:
            lines.append(f"{pad}&nbsp;&nbsp;- " + _condition_text(n).replace(EVENT_SUFFIX, " (a crossover: true only on the bar where it happens)").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    return lines


def _price_chart(run, lo=0, hi=None, trades=None, title="", labels=False, width=17, height=6.2, dpi=130):
    """Candles (or a line when crowded) with indicator overlays and every buy and sell marked at its fill price."""
    P = run["price"][lo:hi]
    n = len(P)
    keys = [_k(r["date"]) for r in P]
    pos = {k: i for i, k in enumerate(keys)}
    fig, ax = plt.subplots(figsize=(8, 8 * height / width))
    if n <= 260:
        for i, r in enumerate(P):
            up = r["close"] >= r["open"]
            c = "#1a7f37" if up else "#cf222e"
            ax.vlines(i, r["low"], r["high"], color=c, linewidth=0.7)
            ax.bar(i, max(abs(r["close"] - r["open"]), 1e-9), bottom=min(r["open"], r["close"]), width=0.7, color=c, linewidth=0)
    else:
        ax.plot(range(n), [r["close"] for r in P], color="#57606a", linewidth=0.9, label="Close")
    cols = ["#0969da", "#8250df", "#bf8700", "#1a7f37", "#cf222e", "#57606a"]
    for j, o in enumerate(run.get("overlays") or []):
        y = (o["y"][lo:hi])
        ax.plot(range(n), [float("nan") if v is None else v for v in y], color=cols[j % 6], linewidth=1.1, label=o["label"])
    explain = run.get("explain") or {}
    T = trades if trades is not None else run["trades"]
    for t in T:
        ek, xk = _k(t["EntryTime"]), _k(t["ExitTime"])
        if ek not in pos and xk not in pos:
            continue
        long = t["Side"] == "Long"
        if ek in pos:
            ax.scatter(pos[ek], t["EntryPrice"], marker="^" if long else "v", s=55, color="#1a7f37" if long else "#cf222e", edgecolor="white", linewidth=0.6, zorder=5)
            sg = (explain.get(str(t["TradeNo"])) or {}).get("entry", {}).get("signal_date")
            if sg and _k(sg) in pos:
                ax.scatter(pos[_k(sg)], P[pos[_k(sg)]]["close"], marker="o", s=38, facecolor="none", edgecolor="#0969da", linewidth=1.4, zorder=4)
            if labels:
                ax.annotate(f"B{t['TradeNo']}", (pos[ek], t["EntryPrice"]), textcoords="offset points", xytext=(0, -11), ha="center", fontsize=6)
        if xk in pos:
            ax.scatter(pos[xk], t["ExitPrice"], marker="v" if long else "^", s=55, color="#cf222e" if long else "#1a7f37", edgecolor="white", linewidth=0.6, zorder=5)
            if labels:
                ax.annotate(f"S{t['TradeNo']}", (pos[xk], t["ExitPrice"]), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=6)
        if ek in pos and xk in pos:
            ax.plot([pos[ek], pos[xk]], [t["EntryPrice"], t["ExitPrice"]], linestyle=":", linewidth=1.1, color=GREEN if t["NetPnL"] > 0 else RED, zorder=3)
    step = max(1, n // 8)
    ax.set_xticks(range(0, n, step)); ax.set_xticklabels([keys[i][:10] for i in range(0, n, step)], fontsize=6.5)
    ax.tick_params(axis="y", labelsize=7); ax.grid(alpha=0.25); ax.set_xlim(-1, n)
    if title:
        ax.set_title(title, fontsize=8.5)
    if run.get("overlays"):
        ax.legend(fontsize=6.5, loc="upper left")
    buf = io.BytesIO(); fig.tight_layout(); fig.savefig(buf, format="png", dpi=dpi); plt.close(fig); buf.seek(0)
    return Image(buf, width=width * cm, height=height * cm)


def _strategy_section(result, ss, body, small):
    s = result["strategy"]
    E = [_p(result["description"], body), Spacer(1, 0.2 * cm)]
    named = [("Entry rule (go long)", s["entry_rules"]), ("Exit rule (close the long)", s["exit_rules"])]
    if s["mode"] == "long_short":
        named += [("Short entry rule", s.get("short_entry_rules")), ("Short exit rule (cover)", s.get("short_exit_rules"))]
    for name, g in named:
        if g and g.get("conditions"):
            E.append(Paragraph(name, ss["Heading4"]))
            E += [Paragraph(l, small) for l in _rule_lines(g)]
        elif name.startswith("Exit"):
            E += [Paragraph(name, ss["Heading4"]), _p("No exit rule: positions leave only through the risk limits below, or are still open when the test ends.", small)]
    r = s["risk"]
    lim = []
    if r.get("stop_loss_pct"): lim.append(f"Stop-loss: {r['stop_loss_pct']:g}% from the entry price")
    if r.get("trailing_stop_pct"): lim.append(f"Trailing stop: {r['trailing_stop_pct']:g}% below the best price since entry (only ever moves in the trade's favour)")
    if r.get("take_profit_pct"): lim.append(f"Take-profit: {r['take_profit_pct']:g}% from the entry price")
    if r.get("max_holding_bars"): lim.append(f"Maximum holding: {r['max_holding_bars']} bars")
    if r.get("cooldown_bars"): lim.append(f"Cooldown: no new entry for {r['cooldown_bars']} bars after a trade closes")
    E += [Paragraph("Risk limits", ss["Heading4"])] + [Paragraph("- " + l, small) for l in (lim or ["None set."])]
    ps = s["position_sizing"]
    E += [Paragraph("Position sizing and costs", ss["Heading4"]),
          Paragraph(f"- Sizing: {ps['method'].replace('_', ' ')} = {ps['value']:g}; lot size {s['lot_size']}; leverage {s['leverage']:g}x; whole shares only", small),
          Paragraph(f"- Costs per side: commission {s['costs']['commission_rate'] * 100:.3f}% and slippage {s['costs']['slippage_rate'] * 100:.3f}%", small),
          Paragraph("- Timing: a rule is checked after a bar closes; the order fills at the next bar's open.", small)]
    seen, rows = set(), [["Indicator", "What it measures"]]
    for g in (s["entry_rules"], s["exit_rules"], s.get("short_entry_rules"), s.get("short_exit_rules")):
        for c, _ in (walk_conditions(g) if g else []):
            for side in ("left", "right"):
                o = c.get(side) or {}
                nm = o.get("ind")
                if nm and nm not in PRICE_FIELDS and nm not in seen and nm in CATALOG:
                    seen.add(nm)
                    params = {**CATALOG[nm]["params"], **(o.get("params") or {})}
                    rows.append([Paragraph(f"{nm.upper()}({','.join(f'{v:g}' for v in params.values())})", small), Paragraph(CATALOG[nm]["desc"].replace("&", "&amp;").replace("<", "&lt;"), small)])
    if len(rows) > 1:
        E += [Paragraph("Indicators used", ss["Heading4"]), _table(rows, [4 * cm, 13.5 * cm])]
    return E


def _worked_blocks(conds, small):
    """The arithmetic behind every condition: real prices, formula, threshold, PASS / FAIL."""
    out = []
    for it, pre in conds:
        if not it.get("worked"):
            continue
        out.append(Paragraph(_rich(f"{{b}}How the {pre.lower()} check was worked out: {it['text']}{{/b}}"), small))
        n = 0
        for w in it["worked"]:
            if w["ok"] is not None:
                n += 1
            num = f"{n}. " if w["ok"] is not None else ""
            mark = "" if w["ok"] is None else ("  {g}{b}PASS{/b}{/c}" if w["ok"] else "  {r}{b}FAIL{/b}{/c}")
            out.append(Paragraph(_rich(num + w["text"]) + _rich(mark), ParagraphStyle("w", parent=small, leftIndent=10, firstLineIndent=-6)))
    return out


def _journal(result, run, ss, body, small, max_trades=MAX_JOURNAL, max_charts=MAX_TRADE_CHARTS):
    """Every trade written out: why it entered, why it exited, and exactly what it earned or lost."""
    ex = run.get("explain") or {}
    E, cum = [], 0.0
    cums = {}
    for t in run["trades"]:
        cum += t["NetPnL"]; cums[t["TradeNo"]] = cum
    mini = run["trades"][:max_charts]
    for t in run["trades"][:max_trades]:
        e = (ex.get(str(t["TradeNo"])) or {}).get("entry") or {}
        x = (ex.get(str(t["TradeNo"])) or {}).get("exit") or {}
        long = t["Side"] == "Long"
        head = Paragraph(_rich(f"{{b}}Trade #{t['TradeNo']}{{/b}}  |  {'Long (buy)' if long else 'Short (sell)'}  |  {_k(t['EntryTime'])} to {_k(t['ExitTime'])}  |  net {_pnl_markup(t['NetPnL'], t['ReturnPct'])}"), ss["Heading4"])
        entry_txt = _rich(f"{{b}}ENTRY{{/b}}  {'BUY' if long else 'SELL SHORT'} {abs(t['Size'])} shares at {t['EntryPrice']:,.2f} on {_k(t['EntryTime'])}\n"
                          f"Position value {_money(t['PositionValue'])}\n{{b}}Why:{{/b}} {e.get('summary') or t.get('EntryWhy') or t['EntrySignal']}").replace("\n", "<br/>")
        exit_txt = _rich(f"{{b}}EXIT{{/b}}  {'SELL' if long else 'BUY TO COVER'} {abs(t['Size'])} shares at {t['ExitPrice']:,.2f} on {_k(t['ExitTime'])}\n"
                         f"Exit type: {t['ExitSignal'].replace('_', ' ')}{' (still open at the end of the test)' if str(t['Status']).startswith('Open') else ''}\n"
                         f"{{b}}Why:{{/b}} {x.get('summary') or t.get('ExitWhy') or t['ExitSignal']}").replace("\n", "<br/>")
        two = Table([[Paragraph(entry_txt, small), Paragraph(exit_txt, small)]], colWidths=[8.7 * cm, 8.8 * cm])
        two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey), ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#f6f8fa")), ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#f6f8fa"))]))
        money = _table([["Gross P&L", "Fees", "Slippage cost", "Net P&L", "Return %", "Held", "Stop-loss", "Target", "Cumulative net P&L"],
                        [_signed(t["GrossPnL"]), _money(t["Fees"]), _money(t["SlippageCost"]), _signed(t["NetPnL"]), f"{t['ReturnPct']:+.2f}", str(t["Duration"]).split(".")[0],
                         "-" if t["SL"] is None else f"{t['SL']:,.2f}", "-" if t["TP"] is None else f"{t['TP']:,.2f}", _signed(cums[t["TradeNo"]])]])
        block = [head, two, Spacer(1, 0.1 * cm), money]
        conds = [(it, "Entry") for it in e.get("items", [])] + [(it, "Exit") for it in x.get("items", [])]
        if conds:
            block += [Paragraph("Conditions checked on the signal bar (MET = true):", small)]
            block += [Paragraph(_rich(f"{pre}: [{'MET' if it['met'] else 'not met'}] {it['text']} - {it['values']}"), small) for it, pre in conds]
            block += _worked_blocks(conds, small)
        if t in mini:
            i0 = max(0, min(int(_idx(run, t["EntryTime"])), len(run["price"]) - 1) - 12)
            i1 = min(len(run["price"]), int(_idx(run, t["ExitTime"])) + 13)
            block += [Spacer(1, 0.1 * cm), _price_chart(run, i0, i1, [t], labels=False, width=15, height=5.2)]
        block += [Spacer(1, 0.4 * cm)]
        E.append(KeepTogether(block))
    if len(run["trades"]) > max_trades:
        E.append(_p(f"Showing the first {max_trades} of {len(run['trades'])} trades in full; every trade is in the trade table above and in the Excel export.", small))
    elif len(run["trades"]) > max_charts > 0:
        E.append(_p(f"Zoomed charts are drawn for the first {max_charts} trades to keep this report a manageable size; all trades appear on the full chart.", small))
    return E


def _idx(run, ts):
    k = _k(ts)
    for i, r in enumerate(run["price"]):
        if _k(r["date"]) == k:
            return i
    return 0


def _table(rows, widths=None, header=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("FONTSIZE", (0, 0), (-1, -1), 7), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6edf3")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(style))
    return t


def _p(text, style):
    return Paragraph(str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), style)


from .evidence import research_note

def pdf_bytes(result, run):
    ss = getSampleStyleSheet()
    body, small = ss["BodyText"], ss["BodyText"].clone("small", fontSize=7.5, leading=9.5)
    s, o = result["strategy"], run["overview"]
    doc_buf = io.BytesIO()
    doc = SimpleDocTemplate(doc_buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title=f"Backtest report {result['id']}")
    E = []
    E += [Spacer(1, 3 * cm), Paragraph("Backtest research report", ss["Title"]), _p(f"{s['name']} on {s['instrument']}", ss["Heading2"]),
          _p(f"Backtest ID {result['id']} · generated {result['created_at']} · window: {run['label']} ({run['start'][:10]} to {run['end'][:10]})", small),
          _p(research_note(result, run), body),
          Spacer(1, 0.5 * cm), _p("Historical simulation for research only. It is not investment advice, and past performance does not guarantee future returns. No live trading is performed by this application.", body), PageBreak()]
    E += [Paragraph("1. Executive summary", ss["Heading2"]), _p(result["evaluation"]["label"], body)]
    E += [_table([["Metric", "Value"],
                  ["Starting capital", _money(o["starting_capital"])], ["Final equity", _money(o["final_equity"])], ["Net P&L", _money(o["net_pnl"])],
                  ["Total return [%]", f"{o['total_return_pct']:.2f}" if o["total_return_pct"] is not None else "n/a"],
                  ["Buy & hold, executable (same costs) [%]", f"{o['buy_hold_return_executable_pct']:.2f}" if o["buy_hold_return_executable_pct"] is not None else "n/a"],
                  ["CAGR [%]", f"{o['cagr_pct']:.2f}" if o["cagr_pct"] is not None else "n/a"],
                  ["Sharpe", f"{o['sharpe']:.2f}" if o["sharpe"] is not None else "n/a"],
                  ["Max drawdown [%]", f"{o['max_drawdown_pct']:.2f}" if o["max_drawdown_pct"] is not None else "n/a"], ["Trades", o["n_trades"]]], [8 * cm, 6 * cm])]
    E += [Spacer(1, 0.3 * cm), Paragraph("Warnings and notes", ss["Heading3"])] + [_p("- " + w, small) for w in run["warnings"] + run["notes"]]
    E += [Paragraph("2. Instrument and period", ss["Heading2"]),
          _p(f"Instrument {s['instrument']} · timeframe {s['timeframe']} · provider {result['data']['meta']['provider']} · retrieved {result['data']['meta']['retrieved_at']} · price convention: {result['data']['meta']['price_convention']}.", body), PageBreak()]
    E += [Paragraph("3. Strategy definition", ss["Heading2"])] + _strategy_section(result, ss, body, small) + [PageBreak()]
    E += [Paragraph("4. Configuration and assumptions", ss["Heading2"]),
          _table([["Setting", "Value"]] + [[k, str(v)] for k, v in {**{"initial capital": s["initial_capital"], "sizing": s["position_sizing"], "risk": s["risk"],
                                                                        "costs": s["costs"], "leverage": s["leverage"], "mode": s["mode"]}, **result["assumptions"]}.items()],
                 [4.5 * cm, 13 * cm]), PageBreak()]
    E += [Paragraph("5. Full native backtesting.py statistics", ss["Heading2"]),
          _table([["Metric", "Value"]] + [[k, ("n/a (unavailable)" if v is None else str(v))] for k, v in run["native_stats"].items()], [7 * cm, 10 * cm]), PageBreak()]
    E += [Paragraph("6. Equity curve", ss["Heading2"]), _chart(run, "equity"), Paragraph("7. Drawdown analysis", ss["Heading2"]), _chart(run, "dd")]
    dd = run["drawdown_episodes"][:8]
    if dd:
        E += [_table([["Peak", "Trough", "Recovery", "Depth %", "Days"]] + [[d["start"], d["trough"], d["recovery"] or "not recovered", f"{d['depth_pct']:.2f}", d["duration_days"]] for d in dd])]
    E += [PageBreak(), Paragraph("8. Trade-level analysis", ss["Heading2"])]
    ta = run["trade_analysis"]
    if ta.get("available"):
        E += [_table([["Trades", "Winners", "Losers", "Avg winner %", "Avg loser %", "Max win streak", "Max loss streak", "Fees", "Slippage"],
                      [ta["trades"], ta["winners"], ta["losers"], _f(ta["avg_winner_pct"]), _f(ta["avg_loser_pct"]), ta["max_consecutive_wins"], ta["max_consecutive_losses"],
                       _money(ta["total_fees_inr"]), _money(ta["total_slippage_cost_inr"])]])]
        rows = [["#", "Side", "Entry", "Exit", "Entry px", "Exit px", "Qty", "Net P&L", "Ret %", "Exit reason"]]
        for t in run["trades"]:
            rows.append([t["TradeNo"], t["Side"], _k(t["EntryTime"])[:10], _k(t["ExitTime"])[:10], f"{t['EntryPrice']:.2f}", f"{t['ExitPrice']:.2f}", abs(t["Size"]),
                         _money(t["NetPnL"]), f"{t['ReturnPct']:.2f}", t["ExitSignal"]])
        E += [Spacer(1, 0.2 * cm), _table(rows)]
        E += [PageBreak(), Paragraph("8b. Price chart with every buy and sell", ss["Heading2"]),
              _p("Triangles mark fills at the actual fill price (green up = buy, red down = sell); blue circles mark the bar whose close triggered the entry; dotted lines join each entry to its exit (green = profit, red = loss).", small),
              _price_chart(run, 0, None, run["trades"], labels=len(run["trades"]) <= 40, title=f"{s['instrument']}: {run['label']}")]
        E += [PageBreak(), Paragraph("8c. Trade journal: why each trade was entered and exited, and what it earned", ss["Heading2"])] + _journal(result, run, ss, body, small)
    else:
        E += [_p(ta.get("reason", "No trades."), body)]
    E += [PageBreak(), Paragraph("9. Monthly and annual returns", ss["Heading2"]),
          _table([["Year", "Return %"]] + [[r["period"][:4], f"{r['return_pct']:.2f}"] for r in run["periodic_returns"]["annual"]], [4 * cm, 4 * cm])]
    E += [Paragraph("10. Benchmark comparison", ss["Heading2"]),
          _p(f"Benchmark {s.get('benchmark')}: return {run['benchmark']['return_pct']:.2f}% over the same dates ({run['benchmark']['coverage_pct']:.0f}% date coverage)." if run["benchmark"].get("available") else "No benchmark selected, or none available for these dates.", body)]
    E += [Paragraph("11. Cost sensitivity", ss["Heading2"]),
          _table([["Cost multiple", "Commission", "Slippage", "Return %", "Sharpe", "Trades"]] + [[c["cost_multiplier"], c.get("commission_rate"), c.get("slippage_rate"), _f(c.get("return_pct")), _f(c.get("sharpe")), c.get("n_trades")] for c in run["cost_sensitivity"]])]
    q = result["data"]["quality"]
    E += [Paragraph("12. Data quality", ss["Heading2"]), _p(f"{q['observations']} bars from {q['first_date'][:10]} to {q['last_date'][:10]}; corporate actions: {q['corporate_actions']}", body)] + [_p("- " + w, small) for w in q["warnings"]]
    E += [Paragraph("13. Limitations and interpretation", ss["Heading2"]),
          _p("OHLC bars cannot show intrabar order; fills assume the next bar's open. Costs and slippage are configured assumptions, not broker quotes. Indian statutory charges (STT, GST, stamp duty, exchange fees) are only captured if included in the commission and slippage rates. Survivorship bias and data-provider revisions can change results. A single backtest is exploratory; positive past returns do not make a strategy profitable going forward.", body)]
    doc.build(E)
    return doc_buf.getvalue()


def _f(x):
    return "n/a" if x is None else f"{x:.2f}"
