"""Report for a batch (many strategies on one asset): overall picture, best, worst, and every strategy in detail.

Built only from the stored results of each strategy's own backtest; nothing is recomputed except the
equal-weight blend of the stored equity curves.
"""
import io
from datetime import datetime
from xml.sax.saxutils import escape

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.tableofcontents import TableOfContents

from . import database, job_manager
from .export_service import _steps
from .report_service import _chart, _f, _journal, _k, _money, _p, _price_chart, _signed, _strategy_section, _table

DPI = 95                   # smaller images keep a 100+ strategy report a sane size
MIN_TRADES = 5             # fewer trades than this is flagged as low confidence
TRADES_IN_TABLE = 300
JOURNAL_TRADES = 10          # each trade now carries its worked arithmetic, so keep this modest; all trades are in the Excel file
TOP = 5
RULE = "Historical simulation for research only. Current constituents can introduce survivorship bias. Treat results based on fewer than five trades as preliminary. It is not investment advice, and past performance does not guarantee future returns."


# ------------------------------------------------------------------ loading
def load(batch_id, window=None):
    """-> (batch summary, rows). A row = one strategy's saved result plus the chosen window's run and headline stats."""
    batch = job_manager.batch_status(batch_id)
    if not batch:
        raise KeyError("Batch not found.")
    labels = [lab for it in batch["items"] for lab in it.get("windows", {})]
    default = "Validation" if "Validation" in labels else (labels[0] if labels else None)
    window = window if window in labels else default
    rows = []
    for it in batch["items"]:
        row = {"item": it, "name": it["name"], "section": it.get("section") or "", "status": it["status"], "result": None, "run": None, "stats": None}
        if it["status"] == "done" and it.get("id"):
            rec = database.get_backtest(it["id"])
            res = rec["result"] if rec else None
            if res:
                run = next((r for r in res["runs"] if r["label"] == window), res["runs"][0])
                row.update(result=res, run=run, stats=_stats(run))
        rows.append(row)
    return batch, rows, window


def _stats(run):
    o, ns, rk, ta = run["overview"], run["native_stats"], run["risk"], run["trade_analysis"]
    n = ta.get("trades", 0) if ta.get("available") else 0
    dd = o["max_drawdown_pct"]
    return {"return": o["total_return_pct"], "cagr": o["cagr_pct"], "sharpe": o["sharpe"], "dd": abs(dd) if dd is not None else None, "trades": o["n_trades"],
            "win": round(100 * ta["winners"] / n, 1) if n else None, "bh": o["buy_hold_return_executable_pct"], "pf": ns.get("Profit Factor"), "sortino": ns.get("Sortino Ratio"),
            "calmar": ns.get("Calmar Ratio"), "vol": rk.get("annualized_volatility_pct") if rk.get("available") else None, "exposure": ns.get("Exposure Time [%]"),
            "final": o["final_equity"], "pnl": o["net_pnl"], "start": o["starting_capital"]}


def _num(x):
    return x is not None and not (isinstance(x, float) and np.isnan(x))


def _pct(x, d=2):
    return f"{x:.{d}f}" if _num(x) else "n/a"


# ------------------------------------------------------------------ rankings
def rankings(rows):
    ok = [r for r in rows if r["stats"]]
    traded = [r for r in ok if r["stats"]["trades"] > 0]
    by = lambda key, rev, pool: sorted([r for r in pool if _num(r["stats"][key])], key=lambda r: r["stats"][key], reverse=rev)
    return {"ok": ok, "traded": traded,
            "best_return": by("return", True, traded), "worst_return": by("return", False, traded),
            "best_risk": by("dd", False, traded), "worst_risk": by("dd", True, traded),
            "best_sharpe": by("sharpe", True, traded), "worst_sharpe": by("sharpe", False, traded)}


def blend(rows, window):
    """Equal-weight blend: capital split equally, every strategy run on its own, no netting of positions, no rebalancing."""
    series = []
    for r in rows:
        if r["run"]:
            e = pd.DataFrame(r["run"]["equity"]); e["date"] = pd.to_datetime(e["date"])
            series.append((e.set_index("date")["equity"] / r["stats"]["start"]).rename(r["name"]))
    if not series:
        return None
    df = pd.concat(series, axis=1).sort_index().ffill().dropna(how="all").fillna(1.0)
    cap = next(r["stats"]["start"] for r in rows if r["stats"])
    eq = df.mean(axis=1) * cap
    dd = (eq / eq.cummax() - 1) * 100
    days = max((eq.index[-1] - eq.index[0]).days, 1)
    rets = eq.pct_change().dropna()
    return {"equity": eq, "return": (eq.iloc[-1] / eq.iloc[0] - 1) * 100, "dd": abs(dd.min()), "cagr": ((eq.iloc[-1] / eq.iloc[0]) ** (365.25 / days) - 1) * 100,
            "vol": rets.std() * np.sqrt(252) * 100 if len(rets) > 2 else None, "n": len(series)}


# ------------------------------------------------------------------ charts
def _png(fig, w=17, h=6.4):
    buf = io.BytesIO(); fig.tight_layout(); fig.savefig(buf, format="png", dpi=DPI); plt.close(fig); buf.seek(0)
    return Image(buf, width=w * cm, height=h * cm)


def chart_hist(rows):
    fig, ax = plt.subplots(figsize=(8, 3))
    v = [r["stats"]["return"] for r in rows if r["stats"] and _num(r["stats"]["return"])]
    ax.hist(v, bins=min(30, max(5, len(v) // 3)), color="#1f6feb", edgecolor="white")
    ax.axvline(0, color="#57606a", linewidth=1); ax.set_title("Distribution of total return across strategies (%)", fontsize=9)
    ax.tick_params(labelsize=7); ax.grid(alpha=0.25)
    return _png(fig)


def chart_scatter(rows, mark):
    fig, ax = plt.subplots(figsize=(8, 3.6))
    pts = [r for r in rows if r["stats"] and r["stats"]["trades"] > 0 and _num(r["stats"]["dd"]) and _num(r["stats"]["return"])]
    ax.scatter([r["stats"]["dd"] for r in pts], [r["stats"]["return"] for r in pts], s=16, color="#1f6feb", alpha=0.7)
    for lab, r, c in mark:
        if r and r["stats"]:
            ax.scatter(r["stats"]["dd"], r["stats"]["return"], s=70, color=c, edgecolor="black", zorder=5)
            ax.annotate(lab, (r["stats"]["dd"], r["stats"]["return"]), textcoords="offset points", xytext=(6, 4), fontsize=6.5)
    ax.axhline(0, color="#57606a", linewidth=0.8)
    ax.set_xlabel("Max drawdown (% , smaller is better)", fontsize=8); ax.set_ylabel("Total return (%)", fontsize=8)
    ax.set_title("Return against risk, one dot per strategy", fontsize=9); ax.tick_params(labelsize=7); ax.grid(alpha=0.25)
    return _png(fig, h=7.2)


def chart_bars(ranked):
    n = len(ranked)
    fig, ax = plt.subplots(figsize=(8, max(3, min(0.18 * n + 1, 16))))
    v = [r["stats"]["return"] for r in ranked][::-1]
    ax.barh(range(n), v, color=["#1a7f37" if x >= 0 else "#cf222e" for x in v])
    if n <= 70:
        ax.set_yticks(range(n)); ax.set_yticklabels([r["name"][:42] for r in ranked][::-1], fontsize=6)
    else:
        ax.set_yticks([])
    ax.set_title("Total return by strategy (%)", fontsize=9); ax.tick_params(axis="x", labelsize=7); ax.grid(alpha=0.25, axis="x")
    return _png(fig, h=min(max(5, 0.5 * n * 0.36 + 2), 20))


def chart_equity_compare(lines, title):
    fig, ax = plt.subplots(figsize=(8, 3.4))
    for lab, x, y, color, style in lines:
        ax.plot(x, y, label=lab[:46], color=color, linestyle=style, linewidth=1.2)
    ax.legend(fontsize=6.5); ax.set_title(title, fontsize=9); ax.tick_params(labelsize=7); ax.grid(alpha=0.25)
    return _png(fig, h=6.8)


def eq_xy(run):
    e = pd.DataFrame(run["equity"]); return pd.to_datetime(e["date"]), e["equity"]


# ------------------------------------------------------------------ pieces of the story
def rank_table(rank_rows, label, ss, small, key_cols=("return", "dd", "sharpe", "trades")):
    head = ["#", "Strategy", "Return %", "Max DD %", "Sharpe", "Trades", "Win %", "vs buy & hold"]
    data = [head]
    for i, r in enumerate(rank_rows[:TOP], 1):
        st = r["stats"]
        diff = st["return"] - st["bh"] if _num(st["bh"]) and _num(st["return"]) else None
        data.append([i, Paragraph(escape(r["name"]) + (" *" if st["trades"] < MIN_TRADES else ""), small), _pct(st["return"]), _pct(st["dd"]), _pct(st["sharpe"]), st["trades"], _pct(st["win"], 1),
                     ("n/a" if diff is None else f"{diff:+.2f} pts")])
    return _table(data, [0.8 * cm, 6.2 * cm, 1.9 * cm, 1.9 * cm, 1.5 * cm, 1.4 * cm, 1.4 * cm, 2.4 * cm])


def _wrapped(rows, widths, style):
    """Like _table, but long text cells wrap instead of running off the page."""
    return _table([rows[0]] + [[Paragraph(escape(str(c)), style) for c in r] for r in rows[1:]], widths)


def stat_grid(st, ss, small):
    cells = [("Total return", f"{_pct(st['return'])} %"), ("CAGR", f"{_pct(st['cagr'])} %"), ("Max drawdown", f"{_pct(st['dd'])} %"), ("Annualised volatility", f"{_pct(st['vol'])} %"),
             ("Sharpe", _pct(st["sharpe"])), ("Sortino", _pct(st["sortino"])), ("Calmar", _pct(st["calmar"])), ("Profit factor", _pct(st["pf"])),
             ("Trades", str(st["trades"])), ("Win rate", f"{_pct(st['win'], 1)} %"), ("Time in market", f"{_pct(st['exposure'], 1)} %"), ("Buy & hold (same costs)", f"{_pct(st['bh'])} %"),
             ("Starting capital", _money(st["start"])), ("Final equity", _money(st["final"])), ("Net P&L", _signed(st["pnl"]) if _num(st["pnl"]) else "n/a")]
    rows = [[cells[i][0], cells[i][1], cells[i + 1][0] if i + 1 < len(cells) else "", cells[i + 1][1] if i + 1 < len(cells) else ""] for i in range(0, len(cells), 2)]
    t = Table(rows, colWidths=[4 * cm, 4.5 * cm, 4 * cm, 4.5 * cm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f6f8fa")),
                           ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f6f8fa")), ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold")]))
    return t


def featured(title, why, row, ss, body, small, with_price=True):
    """A medium-size card for a best/worst strategy: rules in words, stats, equity chart, a few trades with reasons."""
    res, run, st = row["result"], row["run"], row["stats"]
    E = [Paragraph(escape(title), ss["Heading3"]), _p(why, body), _p(res["description"], small), Spacer(1, 0.15 * cm), stat_grid(st, ss, small), Spacer(1, 0.2 * cm), _chart(run, "equity", DPI)]
    if with_price and run["trades"]:
        E += [_price_chart(run, 0, None, run["trades"], labels=len(run["trades"]) <= 30, title=f"{res['strategy']['instrument']}: {row['name']}", dpi=DPI)]
    if run["trades"]:
        E += [Paragraph("First trades and why they happened", ss["Heading4"])] + _journal(res, run, ss, body, small, max_trades=4, max_charts=0)
    return E


def individual(row, rank, total, ss, body, small, key):
    res, run, st = row["result"], row["run"], row["stats"]
    s = res["strategy"]
    E = [Paragraph(f"{key}. {escape(row['name'])}", ss["Heading2"]),
         _p(f"{row['section']} · rank {rank} of {total} by total return · window {run['label']} ({run['start'][:10]} to {run['end'][:10]}) · individual backtest ID {res['id']}" + (" · LOW TRADE COUNT: statistics are noisy" if st["trades"] < MIN_TRADES else ""), small),
         Paragraph("What it does", ss["Heading3"])] + _strategy_section(res, ss, body, small)
    E += [Paragraph("Result", ss["Heading3"]), stat_grid(st, ss, small), Spacer(1, 0.2 * cm), _chart(run, "equity", DPI), _chart(run, "dd", DPI)]
    dd = run["drawdown_episodes"][:5]
    if dd:
        E += [_table([["Peak", "Trough", "Recovery", "Depth %", "Days"]] + [[d["start"], d["trough"], d["recovery"] or "not recovered", f"{d['depth_pct']:.2f}", d["duration_days"]] for d in dd])]
    ta = run["trade_analysis"]
    E += [Paragraph("Every entry and exit, with profit and loss", ss["Heading3"])]
    if ta.get("available") and run["trades"]:
        E += [_table([["Trades", "Winners", "Losers", "Avg winner %", "Avg loser %", "Max win streak", "Max loss streak", "Fees", "Slippage"],
                      [ta["trades"], ta["winners"], ta["losers"], _f(ta["avg_winner_pct"]), _f(ta["avg_loser_pct"]), ta["max_consecutive_wins"], ta["max_consecutive_losses"], _money(ta["total_fees_inr"]), _money(ta["total_slippage_cost_inr"])]])]
        T = [["#", "Side", "Entry", "Exit", "Entry px", "Exit px", "Qty", "Net P&L", "Ret %", "Exit reason"]]
        for t in run["trades"][:TRADES_IN_TABLE]:
            T.append([t["TradeNo"], t["Side"], _k(t["EntryTime"])[:10], _k(t["ExitTime"])[:10], f"{t['EntryPrice']:.2f}", f"{t['ExitPrice']:.2f}", abs(t["Size"]), _money(t["NetPnL"]), f"{t['ReturnPct']:.2f}", t["ExitSignal"]])
        E += [Spacer(1, 0.2 * cm), _table(T)]
        if len(run["trades"]) > TRADES_IN_TABLE:
            E += [_p(f"First {TRADES_IN_TABLE} of {len(run['trades'])} trades shown; all are in the Excel export.", small)]
        E += [Spacer(1, 0.2 * cm), _price_chart(run, 0, None, run["trades"], labels=len(run["trades"]) <= 30, title=f"{s['instrument']}: {row['name']}", dpi=DPI),
              Paragraph(f"Why the first {min(JOURNAL_TRADES, len(run['trades']))} trades happened", ss["Heading4"])] + _journal(res, run, ss, body, small, max_trades=JOURNAL_TRADES, max_charts=0)
    else:
        E += [_p(ta.get("reason", "This strategy made no trades in this window, so it stayed in cash."), body)]
    E += [Paragraph("Returns by year", ss["Heading4"]), _table([["Year", "Return %"]] + [[x["period"][:4], f"{x['return_pct']:.2f}"] for x in run["periodic_returns"]["annual"]], [4 * cm, 4 * cm]),
          Paragraph("Cost sensitivity", ss["Heading4"]),
          _table([["Cost multiple", "Commission", "Slippage", "Return %", "Sharpe", "Trades"]] + [[c["cost_multiplier"], c.get("commission_rate"), c.get("slippage_rate"), _f(c.get("return_pct")), _f(c.get("sharpe")), c.get("n_trades")] for c in run["cost_sensitivity"]])]
    notes = run["warnings"] + run["notes"]
    if notes:
        E += [Paragraph("Warnings and notes", ss["Heading4"])] + [_p("- " + n, small) for n in notes]
    return E + [PageBreak()]


# ------------------------------------------------------------------ the document
class Doc(SimpleDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name in ("Heading1", "Heading2"):
            level = 0 if f.style.name == "Heading1" else 1
            key = f"h{self.page}_{abs(hash(f.getPlainText())) % 10**8}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(f.getPlainText(), key, level=level, closed=level == 1)
            self.notify("TOCEntry", (level, f.getPlainText(), self.page, key))


def pdf_bytes(batch_id, window=None):
    batch, rows, window = load(batch_id, window)
    R = rankings(rows)
    ok, traded = R["ok"], R["traded"]
    if not ok:
        raise KeyError("No strategy in this batch finished, so there is nothing to report.")
    first = next(r for r in ok)["result"]
    s0, meta = first["strategy"], first["data"]["meta"]
    synthetic = bool(batch.get("synthetic"))
    ss = getSampleStyleSheet()
    ss["Heading1"].fontSize = 16
    body, small = ss["BodyText"], ss["BodyText"].clone("small", fontSize=7.5, leading=9.5)
    toc_style = [ss["BodyText"].clone("toc0", fontSize=9, leading=12, fontName="Helvetica-Bold"), ss["BodyText"].clone("toc1", fontSize=7.5, leading=9.5, leftIndent=14)]
    buf = io.BytesIO()
    foot = ("SYNTHETIC DEMO DATA, NOT REAL PRICES. " if synthetic else "") + "Historical research only."
    def decorate(canv, doc):
        canv.saveState(); canv.setFont("Helvetica", 7); canv.setFillColor(colors.HexColor("#57606a" if not synthetic else "#b35900"))
        canv.drawString(1.5 * cm, 0.9 * cm, f"{foot}  Batch {batch_id} · {s0['instrument']}"); canv.drawRightString(A4[0] - 1.5 * cm, 0.9 * cm, f"Page {doc.page}"); canv.restoreState()
    doc = Doc(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.7 * cm, title=f"Multi-strategy report {batch_id}")
    total = len(batch["items"])
    wins = [r for r in traded if r["stats"]["return"] > 0]
    beat = [r for r in traded if _num(r["stats"]["bh"]) and r["stats"]["return"] > r["stats"]["bh"]]
    med = lambda k: float(np.median([r["stats"][k] for r in traded if _num(r["stats"][k])])) if traded else None
    bl = blend(ok, window)
    E = []

    # ---- cover ----
    E += [Spacer(1, 2.5 * cm), Paragraph("Multi-strategy backtest report", ss["Title"]), Paragraph(f"{len(ok)} strategies on {escape(s0['instrument'])}", ss["Heading2"].clone("coverSub")),
          _p(f"Batch {batch_id} · generated {datetime.now().strftime('%Y-%m-%d %H:%M')} · evaluation window shown: {window} · data {batch['data']['start']} to {batch['data']['end']} · bar size {s0['timeframe']}", small), Spacer(1, 0.4 * cm)]
    if synthetic:
        E += [Table([[Paragraph("<b>SYNTHETIC DEMO DATA.</b> These prices are random numbers made for interface testing. Nothing in this report says anything about real markets.", body)]], colWidths=[17.5 * cm],
                    style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4e5")), ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#b35900")), ("PADDING", (0, 0), (-1, -1), 6)])), Spacer(1, 0.3 * cm)]
    E += [_p(RULE + " No live trading is performed by this application.", body), Spacer(1, 0.5 * cm),
          Paragraph("<b>What is in this report</b><br/>Part 1: the overall picture with all strategies applied, including an equal-weight blend of all of them.<br/>Part 2: the best strategies by return and by risk.<br/>Part 3: the worst strategies by return and by risk.<br/>Part 4: every strategy individually, with its rules in words, results, every trade and why it happened.", body),
          Spacer(1, 0.5 * cm), Paragraph("Contents", ss["Heading2"]) if False else Spacer(1, 0)]
    toc = TableOfContents(); toc.levelStyles = toc_style
    E += [Paragraph("Contents", ss["Title"].clone("tocT", fontSize=14, alignment=0)), toc, PageBreak()]

    # ---- part 1 ----
    E += [Paragraph("Part 1. Overall: all strategies applied", ss["Heading1"]), Paragraph("1.1 Setup shared by every strategy", ss["Heading2"]),
          _wrapped([["Setting", "Value"], ["Instrument", s0["instrument"]], ["Benchmark", str(s0.get("benchmark") or "none")], ["Period requested", f"{batch['data']['start']} to {batch['data']['end']}"], ["Bar size", s0["timeframe"]],
                  ["Data provider", f"{meta['provider']}, retrieved {meta['retrieved_at']}, {meta['price_convention']}"], ["Starting capital", _money(s0["initial_capital"])], ["Position sizing", ", ".join(f"{k}: {v}" for k, v in s0["position_sizing"].items()) if isinstance(s0["position_sizing"], dict) else str(s0["position_sizing"])],
                  ["Costs per side", f"commission {s0['costs']['commission_rate'] * 100:.3f}%, slippage {s0['costs']['slippage_rate'] * 100:.3f}%"], ["Leverage", f"{s0['leverage']:g}x"],
                  ["Evaluation", first["evaluation"]["label"] + f" (this report ranks the '{window}' window)"], ["Fill rule", "Signal on a completed bar, order fills at the next bar's open"]], [4.5 * cm, 13 * cm], small),
          Spacer(1, 0.2 * cm), _p("Each strategy keeps its own entry, exit and risk rules at the preset's default settings. The asset, capital, sizing and costs above were applied to every one of them, so the results are comparable.", small)]
    E += [Paragraph("1.2 Headline numbers", ss["Heading2"]),
          _table([["Measure", "Value"], ["Strategies selected", total], ["Finished", len(ok)], ["Made at least one trade", len(traded)], ["Made no trades (stayed in cash)", len(ok) - len(traded)],
                  ["Failed or skipped", total - len(ok)], ["Profitable (of those that traded)", f"{len(wins)} of {len(traded)}" + (f" ({100 * len(wins) / len(traded):.0f}%)" if traded else "")],
                  ["Beat buy & hold, same costs", f"{len(beat)} of {len(traded)}" + (f" ({100 * len(beat) / len(traded):.0f}%)" if traded else "")],
                  ["Median total return %", _pct(med("return"))], ["Median max drawdown %", _pct(med("dd"))], ["Median Sharpe", _pct(med("sharpe"))],
                  ["Best total return %", _pct(R["best_return"][0]["stats"]["return"]) + f"  ({R['best_return'][0]['name']})" if R["best_return"] else "n/a"],
                  ["Worst total return %", _pct(R["worst_return"][0]["stats"]["return"]) + f"  ({R['worst_return'][0]['name']})" if R["worst_return"] else "n/a"],
                  ["Buy & hold, same costs %", _pct(ok[0]["stats"]["bh"])]], [7 * cm, 10.5 * cm])]
    if bl:
        E += [Paragraph("1.3 All strategies applied together (equal-weight blend)", ss["Heading2"]),
              Paragraph(f"If the starting capital were split equally across all {bl['n']} finished strategies, each run on its own, the combined account would have returned <b>{bl['return']:.2f}%</b> "
                 f"(CAGR {bl['cagr']:.2f}%) with a maximum drawdown of <b>{bl['dd']:.2f}%</b>" + (f" and annualised volatility of {bl['vol']:.2f}%." if _num(bl["vol"]) else ".") +
                 " This is a simple average of the stored equity curves: strategies are not netted against each other, never rebalanced, and strategies that made no trades sit in cash.", body)]
        lines = [("Equal-weight blend", bl["equity"].index, bl["equity"].values, "#0969da", "-")]
        bh = pd.DataFrame(ok[0]["run"]["buy_hold_equity"]); lines.append(("Buy & hold (same costs)", pd.to_datetime(bh["date"]), bh["equity"], "#8b949e", "-"))
        for lab, rr, c in (("Best return", R["best_return"][:1], "#1a7f37"), ("Worst return", R["worst_return"][:1], "#cf222e")):
            for r in rr:
                x, y = eq_xy(r["run"]); lines.append((f"{lab}: {r['name']}", x, y, c, "--"))
        E += [chart_equity_compare(lines, "Equity curves (INR): blend, buy & hold, best and worst by return")]
    E += [Paragraph("1.4 How the results are spread", ss["Heading2"]), chart_hist(ok), chart_scatter(ok, [("best return", R["best_return"][0] if R["best_return"] else None, "#1a7f37"), ("worst return", R["worst_return"][0] if R["worst_return"] else None, "#cf222e"),
                                                                                         ("lowest drawdown", R["best_risk"][0] if R["best_risk"] else None, "#0969da"), ("highest drawdown", R["worst_risk"][0] if R["worst_risk"] else None, "#8250df")])]
    E += [PageBreak(), Paragraph("1.5 Every strategy side by side", ss["Heading2"]), _p("Sorted by total return. * means fewer than %d trades, so the statistics are noisy. Return, CAGR and drawdown are for the '%s' window." % (MIN_TRADES, window), small)]
    srt = sorted(ok, key=lambda r: (r["stats"]["return"] if _num(r["stats"]["return"]) else -1e9), reverse=True)
    T = [["#", "Strategy", "Type", "Trades", "Return %", "CAGR %", "Sharpe", "Max DD %", "Win %", "PF"]]
    for i, r in enumerate(srt, 1):
        st = r["stats"]
        T.append([i, Paragraph(escape(r["name"]) + (" *" if st["trades"] < MIN_TRADES else ""), small), Paragraph(escape(r["section"].replace(" strategies", "")), small), st["trades"], _pct(st["return"]), _pct(st["cagr"]), _pct(st["sharpe"]), _pct(st["dd"]), _pct(st["win"], 1), _pct(st["pf"])])
    E += [_table(T, [0.9 * cm, 5.6 * cm, 2.2 * cm, 1.2 * cm, 1.7 * cm, 1.6 * cm, 1.5 * cm, 1.7 * cm, 1.3 * cm, 1.3 * cm]), PageBreak(), chart_bars(srt)]
    windows = sorted({lab for r in ok for lab in r["item"]["windows"]}, key=lambda x: ["Train", "Validation", "Test"].index(x) if x in ("Train", "Validation", "Test") else 9)
    if len(windows) > 1:
        W = [["Strategy"] + [f"{w} return %" for w in windows]]
        for r in srt:
            W.append([Paragraph(escape(r["name"]), small)] + [_pct(r["item"]["windows"].get(w, {}).get("total_return_pct")) for w in windows])
        E += [Paragraph("1.6 The same strategies in every window", ss["Heading2"]), _p("Strategies that look good in Train but not in Validation or Test were probably fitted to noise.", small), _table(W, [8 * cm] + [3 * cm] * len(windows))]
    bad = [r for r in rows if not r["stats"]]
    E += [Paragraph("1.7 Not run", ss["Heading2"])]
    E += [_table([["Strategy", "Status", "Reason"]] + [[Paragraph(escape(r["name"]), small), r["status"], Paragraph(escape(r["item"].get("error") or ""), small)] for r in bad], [6 * cm, 2 * cm, 9.5 * cm])] if bad else [_p("Every selected strategy ran.", body)]
    E += [Paragraph("1.8 How to read this", ss["Heading2"]),
          _p(f"You tried {total} strategies on the same prices. Even if none of them has any real edge, the best of many random tries will look good; that is selection bias, not skill. Treat the best strategy as a candidate to examine on data it has not seen, not as a result. "
             + ("Compare the Train, Validation and Test columns above before believing any single number." if len(windows) > 1 else "A train / validation / test split is the better design for choosing among many strategies."), body),
          _p("Costs and slippage are configured assumptions. Indian statutory charges (STT, GST, stamp duty, exchange fees) are captured only if included in those rates. OHLC bars cannot show intrabar order. Survivorship bias and provider revisions can change results.", small), PageBreak()]

    # ---- parts 2 and 3 ----
    def part(num, title, blocks):
        out = [Paragraph(f"Part {num}. {title}", ss["Heading1"])]
        for sub, (heading, pool, why_tmpl, label) in enumerate(blocks, 1):
            out += [Paragraph(f"{num}.{sub} {heading}", ss["Heading2"])]
            if not pool:
                out += [_p("No strategy qualifies (none made a trade).", body)]
                continue
            out += [_p(label, small), rank_table(pool, heading, ss, small), Spacer(1, 0.25 * cm)]
            out += featured(f"{pool[0]['name']}", why_tmpl(pool[0]["stats"]), pool[0], ss, body, small) + [PageBreak()]
        return out
    n_t = len(traded)
    E += part(2, "The best strategies", [
        ("Best by return", R["best_return"], lambda st: f"Highest total return of the {n_t} strategies that traded: {_pct(st['return'])}% (CAGR {_pct(st['cagr'])}%), with a maximum drawdown of {_pct(st['dd'])}%.", "Ranked by total return over the window."),
        ("Best by risk (lowest drawdown)", R["best_risk"], lambda st: f"Smallest maximum drawdown among strategies that traded: {_pct(st['dd'])}%, with a total return of {_pct(st['return'])}% and {st['trades']} trades. Low risk can simply mean the strategy was rarely invested ({_pct(st['exposure'], 1)}% of the time here).", "Ranked by smallest maximum drawdown. Strategies that never traded are excluded because they trivially carry no risk."),
        ("Best risk-adjusted (Sharpe ratio)", R["best_sharpe"], lambda st: f"Highest Sharpe ratio: {_pct(st['sharpe'])}, return {_pct(st['return'])}%, maximum drawdown {_pct(st['dd'])}%.", "Ranked by Sharpe ratio: return per unit of volatility."),
    ])
    E += part(3, "The worst strategies", [
        ("Worst by return", R["worst_return"], lambda st: f"Lowest total return of the {n_t} strategies that traded: {_pct(st['return'])}% with a maximum drawdown of {_pct(st['dd'])}%.", "Ranked by lowest total return."),
        ("Worst by risk (largest drawdown)", R["worst_risk"], lambda st: f"Largest maximum drawdown: {_pct(st['dd'])}%, with a total return of {_pct(st['return'])}%. At its worst the account lost this share of its peak value.", "Ranked by largest maximum drawdown."),
        ("Worst risk-adjusted (Sharpe ratio)", R["worst_sharpe"], lambda st: f"Lowest Sharpe ratio: {_pct(st['sharpe'])}, return {_pct(st['return'])}%, maximum drawdown {_pct(st['dd'])}%.", "Ranked by lowest Sharpe ratio."),
    ])

    # ---- part 4 ----
    E += [Paragraph("Part 4. Each strategy applied individually", ss["Heading1"]),
          _p(f"{len(ok)} strategies, in order of total return. Each section shows the rules in words, the result, the equity and drawdown curves, every entry and exit with its profit or loss, and why the first {JOURNAL_TRADES} trades happened. "
             f"The complete single-strategy report for any of them can be downloaded from Backtest Results (ID shown in each heading line).", body), PageBreak()]
    for i, r in enumerate(srt, 1):
        E += individual(r, i, len(srt), ss, body, small, f"4.{i}")
    doc.multiBuild(E, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()


# ------------------------------------------------------------------ Excel
def xlsx_bytes(batch_id, window=None):
    batch, rows, window = load(batch_id, window)
    R = rankings(rows)
    summary = []
    for r in rows:
        it = r["item"]
        for w, st in (it.get("windows") or {}).items():
            summary.append({"Strategy": r["name"], "Type": r["section"], "Window": w, "Trades": st.get("n_trades"), "Total return %": st.get("total_return_pct"), "CAGR %": st.get("cagr_pct"),
                            "Sharpe": st.get("sharpe"), "Max drawdown %": st.get("max_drawdown_pct"), "Win rate %": st.get("win_rate_pct"), "Profit factor": st.get("profit_factor"),
                            "Time in market %": st.get("exposure_pct"), "Buy & hold %": st.get("buy_hold_pct"), "Backtest ID": it.get("id"), "Status": it["status"]})
        if not it.get("windows"):
            summary.append({"Strategy": r["name"], "Type": r["section"], "Status": it["status"], "Reason": it.get("error")})
    rank = []
    for key, label in (("best_return", "Best by return"), ("best_risk", "Best by risk (lowest drawdown)"), ("best_sharpe", "Best Sharpe"), ("worst_return", "Worst by return"), ("worst_risk", "Worst by risk (largest drawdown)"), ("worst_sharpe", "Worst Sharpe")):
        for i, r in enumerate(R[key][:TOP], 1):
            st = r["stats"]; rank.append({"List": label, "Rank": i, "Strategy": r["name"], "Return %": st["return"], "Max drawdown %": st["dd"], "Sharpe": st["sharpe"], "Trades": st["trades"]})
    trades = []
    for r in rows:
        if not r["run"]:
            continue
        ex = r["run"].get("explain") or {}
        cum = 0.0
        for t in r["run"]["trades"]:
            cum += t["NetPnL"]
            e, x = (ex.get(str(t["TradeNo"])) or {}).get("entry") or {}, (ex.get(str(t["TradeNo"])) or {}).get("exit") or {}
            trades.append({"Strategy": r["name"], "Trade": t["TradeNo"], "Side": t["Side"], "Entry date": t["EntryTime"], "Entry price": t["EntryPrice"], "Why entered": e.get("summary") or t.get("EntryWhy"),
                           "Exit date": t["ExitTime"], "Exit price": t["ExitPrice"], "Exit type": t["ExitSignal"], "Why exited": x.get("summary") or t.get("ExitWhy"), "Entry step by step": _steps(e), "Exit step by step": _steps(x), "Shares": abs(t["Size"]),
                           "Gross P&L": t["GrossPnL"], "Fees": t["Fees"], "Slippage": t["SlippageCost"], "Net P&L": t["NetPnL"], "Return %": t["ReturnPct"], "Duration": t["Duration"], "Cumulative net P&L (this strategy)": round(cum, 2)})
    bl = blend([r for r in rows if r["stats"]], window)
    blend_rows = [{"Measure": "Total return %", "Value": bl["return"]}, {"Measure": "CAGR %", "Value": bl["cagr"]}, {"Measure": "Max drawdown %", "Value": bl["dd"]}, {"Measure": "Annualised volatility %", "Value": bl["vol"]},
                  {"Measure": "Strategies blended", "Value": bl["n"]}] if bl else []
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        first = next((r["result"] for r in rows if r.get("result")), {})
        info = [{"Batch":batch_id, "Instrument":first.get("strategy",{}).get("instrument"),
                 "Window":window, "Source":batch["data"].get("provider"),
                 "From":batch["data"].get("start"), "To":batch["data"].get("end"),
                 "Generated":datetime.now().isoformat(timespec="seconds"), "Evidence":RULE}]
        for name, data in (("All strategies", summary), (f"Rankings ({window})", rank), ("Equal-weight blend", blend_rows), ("All trades", trades), ("About", info)):
            df = pd.DataFrame(data if data else [{"note": "nothing to show"}])
            df.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]; ws.freeze_panes = "A2"
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value)) if c.value is not None else 0 for c in col[:200]) + 2))
    return out.getvalue()
