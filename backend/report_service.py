"""PDF research report built with reportlab from the stored result (same numbers as the UI)."""
import io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .export_service import inr

# reportlab's built-in fonts have no Rupee glyph, so the PDF writes "INR " instead of the symbol.
def _money(x):
    return inr(x).replace("₹", "INR ")


def _chart(run, kind):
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
    buf = io.BytesIO(); fig.tight_layout(); fig.savefig(buf, format="png", dpi=130); plt.close(fig); buf.seek(0)
    return Image(buf, width=17 * cm, height=6.4 * cm)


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


def pdf_bytes(result, run):
    ss = getSampleStyleSheet()
    body, small = ss["BodyText"], ss["BodyText"].clone("small", fontSize=7.5, leading=9.5)
    s, o = result["strategy"], run["overview"]
    doc_buf = io.BytesIO()
    doc = SimpleDocTemplate(doc_buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title=f"Backtest report {result['id']}")
    E = []
    E += [Spacer(1, 3 * cm), Paragraph("Backtest research report", ss["Title"]), Paragraph(f"{s['name']} on {s['instrument']}", ss["Heading2"]),
          _p(f"Backtest ID {result['id']} · generated {result['created_at']} · window: {run['label']} ({run['start'][:10]} to {run['end'][:10]})", small),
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
    E += [Paragraph("3. Strategy definition", ss["Heading2"]), _p(result["description"], body)]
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
        for t in run["trades"][:60]:
            rows.append([t["TradeNo"], t["Side"], t["EntryTime"][:10], t["ExitTime"][:10], f"{t['EntryPrice']:.2f}", f"{t['ExitPrice']:.2f}", abs(t["Size"]),
                         _money(t["NetPnL"]), f"{t['ReturnPct']:.2f}", t["ExitSignal"]])
        E += [Spacer(1, 0.2 * cm), _table(rows)]
        if len(run["trades"]) > 60:
            E += [_p(f"Showing the first 60 of {len(run['trades'])} trades; the full ledger is in the CSV/Excel export.", small)]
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
