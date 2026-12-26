# Backtesting Studio

A research tool for testing trading rules on **historical** price data, built on the Python
[`backtesting.py`](https://kernc.github.io/backtesting.py/) engine. It has no broker connection and places no orders.
A backtest is a simulation of the past, not a forecast, and nothing here implies a strategy is or will be profitable.

## Run it

**One click:** double-click `start.bat` on Windows, or `start.command` on a Mac (or run `./start.sh` in a terminal on macOS/Linux). The first run installs everything and builds the web app; after that it starts in seconds and opens your browser. Close the window to stop it.

**Updating on Windows** — Close the old app first. On first launch, the launcher copies an existing backtesting_studio.db beside start.bat into %LOCALAPPDATA%\BacktestingStudio\LocalApp. If you extract into a new folder, copy the old database beside start.bat before first launch. Existing profile data takes precedence. Keep the old folder until you have confirmed the migration.

**Settings → Backups** — Daily snapshots retain 14 copies. Manual backups and pre-restore recovery copies are separate. A queued restore runs at the next restart. To undo it, select the recovery copy and restart again. Backups cover the database only. Keep separate copies of imported CSV files and report outputs.

**Portfolio** uses average cost and recorded fees. Missing or stale prices can leave valuations unavailable. Paper positions are excluded.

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
- `synthetic_demo`: random prices for testing the interface only. Always shown with a yellow ribbon and never kept in Run history.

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


## Top 100 scan (Top 100 Scan in the sidebar)

For each of the Top 100 Nifty 500 companies, one after another: fresh prices are downloaded once, every preset and saved strategy is checked against the latest completed bar, and only the strategies whose **buy conditions are true today** (ACTIVE for that company) are backtested with the normal engine and settings. Each company x strategy result is saved as an ordinary backtest (open it from the results table), with progress, per-item error handling, resume after an interruption, ranking tables, filters and CSV / Excel export.

- **Companies:** "Refresh from NSE and Yahoo" ranks the live Nifty 500 list by market cap and caches the top 100 for a week. Offline, it falls back to the editable `data/universe_top100.json`. Each run stores the list it used.
- **Activation** is not a saved on/off switch: it is evaluated fresh at run time from the strategy's buy rules (long entry), so it always reflects today.
- Runs are sequential (one company, one backtest at a time) and can take hours with all 119 presets. Each backtest keeps its full result but not the interactive native chart, to save disk.
- A run that is interrupted (app closed) is marked interrupted; open it and press Resume. Finished backtests are never repeated.

## Navigation

The sidebar is grouped and collapsible: **Overview** (Dashboard), **Backtesting** (New backtest, Strategy library, Strategy builder, Backtest results, Run history, Compare runs), **Market Research** (Top 100 scan), **Strategy Monitoring** (Currently Using, Strategy Watchlist, Signal History, Notifications, Archive & Journal) and **Settings** (Preferences & Data, Help, Account).
The group of the current page always stays open, other groups remember whether you collapsed them, the rail mode shows icons with tooltips, and on small screens the sidebar becomes a drawer. Badges show actionable signals (EXIT and ENTRY) and unread alerts. Every page has a breadcrumb and a one-line description. The New Backtest wizard and the "Start using strategy" form keep Previous, the step and Next / Run in a sticky bar at the bottom, and say why Next is disabled.

## Currently Using Strategies (strategy monitoring)

Follow a strategy you actually use, after backtesting it. **Research and monitoring only: the app never connects to a broker or places an order.**

**Start using a strategy** from a backtest result, a saved backtest, the strategy library (preset or saved strategy), the strategy builder, a batch's today's signals, or the Top 100 scan results. The form fills in everything it already knows (rules, parameters, stops, bar size, costs, the latest price) and asks only for what happened in the market: a **real position**, a **paper trade**, or **watch only** (no position, alert me on an entry signal), the entry date and price, the quantity or amount, and optional stop-loss, target, trailing stop, holding limit, warning band and notes.
The exact strategy is copied and frozen with a version hash, so editing the original later never changes a monitored position.

**How the signal is computed** (`backend/monitor_engine.py`): deterministically, from the strategy's own rules and the prices, with the same compiled rules as the backtest (`strategy_compiler`) and the backtest engine's exit mechanics, replayed bar by bar from your actual entry:
- stop-loss and target against each later bar's high / low (a gap through the level fills at the open; stop first if both are touched in one bar);
- the trailing stop follows the best high (low for shorts) of completed bars since entry and never loosens;
- exit rules on each completed bar's close, with the entry price and bars held, filling at the next open; AND / OR / NOT groups are kept exactly, and crossovers compare the previous and the current bar;
- the maximum holding period closes at the next open.
`tests/test_monitor.py` checks that, for the engine's own trades, the monitor finds the same exit reason, bar and price.

Statuses: **HOLD** (no exit condition met), **EXIT** (the strategy's exit logic is met), **CAUTION** (price inside your warning band around the stop or target; not an exit), **ENTRY SIGNAL** / **WAIT** (watch only), **DATA UNAVAILABLE** (missing, stale or too-short data; never shown as HOLD or EXIT) and **CLOSED**.
Only completed bars give a confirmed signal. A bar that is still forming (market open, or today's daily bar before 16:00 IST) gives a provisional signal only. On the entry day itself the stop and target are not checked against that day's high / low, because the order of prices within the day is unknown.

**Market data and refresh** (`backend/monitor_data.py`, `backend/market_calendar.py`): Yahoo Finance prices, delayed during the session and final after the close, never labelled live. One cached file per stock and bar size; each refresh downloads only the newest bars (about a week of overlap), once per stock even when several strategies use it, and downloads the whole history again if a dividend or split changed the adjusted prices. Calls are spaced and retried; when a download fails, cached prices are used and the data freshness decides whether a signal can be shown. NSE / BSE hours (09:15 to 15:30 IST), weekends and the trading holidays in `data/market_holidays.json` (2026 loaded; add 2027 when NSE publishes it) decide whether data is fresh, one session behind, or stale.
Refresh happens when you press Refresh, automatically while the Currently Using page is open (during market hours, at the interval in Preferences, plus once after the close), and, if switched on in Preferences, in the background while the server process runs. Nothing runs while the server is stopped or asleep.

**Positions, exits and the journal:** add to a position or record a partial exit; "Close position" records your exit (date, price, quantity, reason, costs, whether you followed the signal). A closed position moves to **Archive & Journal**, which compares your exit date, price and return with the strategy's own first exit after your entry. Watched strategies can be archived and restored.

**Alerts:** an in-app notification centre (bell in the header) for confirmed exits, stop-loss and target hits, entry signals, the warning band and unavailable data, each event alerted once. `backend/notifications.py` delivers through a list of channels; an email or Telegram channel is one more class there, with its settings read from environment variables.

**Database:** new tables `monitors`, `monitor_signals`, `monitor_transactions`, `notifications` and `preferences`, created automatically at start-up with `CREATE TABLE IF NOT EXISTS`. Existing data is not touched and no migration step is needed. No environment variables or keys are required.

**Known limitations:** prices are delayed (Yahoo), so intraday monitoring is approximate; holidays are known for 2026 only; partial fills, taxes beyond the cost you enter, and corporate actions on your own holding (for example a split changing your quantity) are not modelled; there is one user and no login, as in the rest of the app.
