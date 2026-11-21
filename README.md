# Backtesting Studio

A research tool for testing trading rules on **historical** price data, built on the Python
[`backtesting.py`](https://kernc.github.io/backtesting.py/) engine. It has no broker connection and places no orders.
A backtest is a simulation of the past, not a forecast, and nothing here implies a strategy is or will be profitable.

## Run it

**One click:** double-click `start.bat` on Windows, or `start.command` on a Mac (or run `./start.sh` in a terminal on macOS/Linux). The first run installs everything and builds the web app; after that it starts in seconds and opens your browser. Close the window to stop it.

**Mac notes:** you need Python 3.11 or newer (the one that ships with macOS is usually older; `brew install python` or the installer from python.org works) and, for the first build only, Node.js (`brew install node`). If macOS refuses to open `start.command` because it was downloaded, right-click it, choose Open, then Open again. If double-clicking does nothing, open Terminal in this folder and run `chmod +x start.command start.sh`, or just run `./start.sh`.

Manual steps:

```bash
pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..     # builds the web app into frontend/out
uvicorn backend.main:app --port 8000                      # open http://127.0.0.1:8000
```

Development with hot reload: run `uvicorn backend.main:app --reload --port 8000` and, in `frontend/`, `npm run dev`
(http://localhost:3000, `/api` is proxied to port 8000).

Tests: `python -m pytest tests -q`   Type check: `cd frontend && npm run lint`

## Data

- `yfinance`: free Yahoo Finance data. Convenient, not execution-grade; needs internet.
- `csv`: put `Date,Open,High,Low,Close,Volume` files at `data/manual_csv/<SYMBOL>.csv`.
- `synthetic_demo`: random prices for testing the interface only. Always shown with a yellow ribbon and never kept in Saved Research.

If a provider fails, the run fails with the reason. Nothing is substituted silently.

## How the simulation works

- Rules are evaluated after a bar closes; orders fill at the **next bar's open**. Indicators use only past bars.
- Crossovers are events (true only on the crossing bar). Percentage rules need an explicit reference.
- If an exit and an entry are true on the same bar, the exit wins. No pyramiding. Whole shares only.
- Commission and slippage are per side. Stops and targets are checked against bar high/low; if both fall in one bar the stop is assumed first.
- Indicator warm-up history before the start date is used for calculation only and excluded from results.
- Reports (PDF, Excel, CSV, JSON, HTML) are generated from the stored result, so they always match the screen.
- Native `backtesting.py` statistics are shown unmodified; derived analytics are labelled separately.

## Strategy builder and charts

- 60 indicators, including VWAP (session VWAP on intraday bars, rolling N-bar VWAP on daily), ADX/DI, Supertrend, Donchian, Keltner, MFI, Aroon, Williams %R, HMA/DEMA/TEMA and more.
- 20 one-click rule templates, "rising/falling for N bars" conditions, trailing stop and re-entry cooldown.
- "Preview on chart" in the builder runs the rules once on the chosen data and marks every buy and sell, without saving anything.
- Results > Equity curve > Price and trades: Candles / OHLC / Line, Buy and Sell markers at the exact fill bar and price, entry-to-exit lines (green win, red loss), indicator overlays, RSI/MACD-style panels, volume, and a jump-to-trade picker.

## What is and is not built

Built (Phase 1): asset search and data-quality panel, 5-step wizard, no-code builder with nested AND/OR/NOT rules and plain-English preview,
22 presets, single and 60/20/20 train/validation/test evaluation, costs, sizing, stops, benchmark and buy-and-hold comparison,
8 result tabs, cost-sensitivity table, unranked comparison, exports, saved research, tests.

Not built yet: parameter optimisation (the endpoint returns 501), walk-forward, the Python plugin interface, portfolio and multi-asset mode,
an indicator panel on the price chart, fractional shares, multi-user accounts.

Honest limitations:

- Storage uses stdlib `sqlite3` rather than SQLAlchemy, to keep the code flat.
- The live Yahoo Finance path could not be exercised in the sandbox this was built in (no outbound access). Try it locally and check the data-quality panel.
- Intraday bars are accepted, but annualised ratios assume 252 trading days and are not reliable for intraday data.
- Tick-level execution, partial fills, liquidity, taxes, margin interest and margin calls are not modelled.


## Candlestick patterns and bar sizes

- **54 candlestick patterns** (single, two, three and five-candle: doji family, hammer, hanging man, shooting star, marubozu, engulfing, harami, piercing line, dark cloud, tweezers, kickers, morning/evening stars, abandoned baby, three white soldiers / black crows, three inside/outside, rising/falling three methods, inside/outside bar, NR7 and more). In the rule builder use **Add candlestick pattern...** or pick any `cdl_*` indicator and test it equals 1.
- Every threshold is a percentage you can change per rule (`doji_pct`, `small_pct`, `long_pct`, `shadow_pct`, `tiny_pct`, `tol_pct`, `gap_pct`, `min_range_pct`) plus a trend filter (`trend_bars`, `trend_pct`; 0 switches it off) so a hammer only counts after, say, a 2% fall over 3 bars.
- A pattern is flagged on the bar that *completes* it; the order fills at the next open. Candle measures (`candle_body_pct`, shadows, close location, up/down streaks) let you write your own percentage-based patterns.
- Patterns are drawn as triangles on the chart candles. Presets: Bullish candlestick reversal, Engulfing long/short, Strong bullish candle momentum.
- Bar sizes: 1m, 5m, 15m, 30m, 1h, daily, weekly, monthly. Yahoo only serves 1m for 7 days, 5m/15m/30m for 60 days and 1h for 730 days; the app says so instead of returning partial data. Intraday positions are not auto-closed at the session end.

## Strategy library

119 presets in three separate sections: **Indicator strategies** (60: trend following, momentum, mean reversion, breakout, volume, volatility), **Candlestick strategies** (53: reversal, continuation, pattern + indicator filter, percent-based candle rules, intraday) and **Rule templates** (6). Every preset is an editable template, not a recommendation.

## Top 100 batch (Nifty 100 x each company's active strategies)

Sidebar > **Top 100 Batch**. Backtests every company in NSE's **Nifty 100** (the 100 largest Nifty 500 companies by free-float market cap) with only the preset strategies switched ON for that company.

- **Company list:** `data/universes/nifty100.csv` is NSE's own constituent file, unchanged. The app re-reads it whenever it changes; **Refresh list from NSE** downloads the current file (NSE rebalances in March and September) and keeps the old one if the download looks wrong.
- **Switches:** tick strategies per company (they start OFF), or use **Apply these to all 100 companies**. They are stored in the `company_strategies` table. A run only reads them, and a company with nothing ON is recorded as *No Active Strategies*.
- **Running:** one company and one strategy at a time, through the same `execute_backtest()` as a single backtest. Each strategy keeps its preset rules; the run's period, capital, sizing, costs and benchmark are shared, as in a multi-strategy batch. Prices are loaded once per company, and the other strategies reuse the cached copy. Every company x strategy is saved as an ordinary backtest (it opens in Backtest Results) and as a row in `universe_run_items`.
- **Failures and resume:** a failed strategy or company (for example no price data) is recorded with its reason and the run carries on. **Stop**, a crash or an app restart leaves the unfinished rows pending; **Resume** runs only those, and **Retry failed** re-runs the failed ones.
- **Results:** live progress (companies done, current company and strategy, %, elapsed), the best strategy across companies, best combinations, rankings by CAGR / Sharpe / profit factor / max drawdown, a per-strategy comparison, filters, and CSV / Excel downloads that follow the filters.
- Run large batches on a machine that stays awake. On a host that sleeps or wipes its disk on restart, a run cannot resume.
