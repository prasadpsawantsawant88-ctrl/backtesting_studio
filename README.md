# Backtesting Studio

A research tool for testing trading rules on **historical** price data, built on the Python
[`backtesting.py`](https://kernc.github.io/backtesting.py/) engine. It has no broker connection and places no orders.
A backtest is a simulation of the past, not a forecast, and nothing here implies a strategy is or will be profitable.

## Run it

**One click:** double-click `start.bat` on Windows (or run `./start.sh` on macOS/Linux). The first run installs everything and builds the web app; after that it starts in seconds and opens your browser. Close the window to stop it.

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
