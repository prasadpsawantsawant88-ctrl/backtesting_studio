# Backtesting Studio

**“This strategy looks brilliant.”**  
*“Did you include brokerage?”*

Test trading ideas on historical prices, scan Indian equities and review your positions after the market closes. Run it locally on Windows, Mac or Linux.

**[Download ZIP for Windows, Mac or Linux](https://github.com/prasadpsawantsawant88-ctrl/backtesting_studio/archive/refs/heads/main.zip)** · [Quick start](#quick-start) · [Daily review](#daily-review) · [Top 100 scan](#top-100-scan) · [Backups](#updates-and-backups) · [Troubleshooting](#troubleshooting)

<p align="center">
  <img src="docs/images/chocolate-coins.webp" width="236" alt="How are your finances? Me: stacks of gold coins, with a bite revealing they’re chocolate." />
  <br />
  <em>My portfolio has excellent liquidity. Especially in a Mumbai summer.</em>
</p>

### Three questions worth asking before dinner

- **Would my idea have worked after costs?** Run a backtest and open the trade breakdown to see where the money went.
- **Did anything change today?** Filter the [Top 100 scan](#top-100-scan) by **Today** to find rules that just started matching.
- **What did I miss while I was away?** Open the [dashboard](#daily-review) and compare reconstructed signals with the latest completed session.

> [!IMPORTANT]
> The app has no broker connection and places no orders. A signal means a rule was met. A position appears in your records only when you enter it. Historical performance cannot predict future returns.

## Quick start

Download the **whole project ZIP** and extract it. The same download works on all three platforms. The launcher files need the rest of the project alongside them.

| Platform | Start the app | Where to find it |
|---|---|---|
| Windows | Double-click **`start.bat`** | File Explorer → extracted folder |
| macOS | Double-click **`start.command`** | Finder → extracted folder |
| Linux | Run **`bash start.sh`** | Terminal in the extracted folder |

### First launch

1. Install [Python 3.11 or newer](https://www.python.org/downloads/) and [Node.js LTS](https://nodejs.org/). On Windows, select **Add python.exe to PATH**. On a Mac with Homebrew, you can use `brew install python node`.
2. [Download the ZIP](https://github.com/prasadpsawantsawant88-ctrl/backtesting_studio/archive/refs/heads/main.zip) and extract it into a **new folder**. If you already have saved work, read [Updates and backups](#updates-and-backups) before opening the app.
3. Use the launcher for your platform above. Stay connected to the internet while it installs packages and builds the interface. The first launch can take a few minutes.
4. The app opens in your browser. Keep the terminal window open while you work. To stop the app, press **Ctrl+C** in that window.

For your next session, use the same launcher. It reuses the installed packages and build when possible. No cloud deployment or account is required.

### If macOS blocks the first launch

If you trust the downloaded copy, open **System Settings → Privacy & Security** after trying to open `start.command`. Choose **Open Anyway** if offered and confirm. On older macOS versions, right-click the file in Finder and choose **Open**.

If Finder reports a permissions error, open Terminal, type `cd` followed by a space, drag the extracted folder into Terminal and press Return. Run the following command, then double-click `start.command` again.

```bash
chmod +x start.command start.sh
```

You can also launch directly from that folder with `bash start.sh`.

## Daily review

**First visit?** Open **New backtest**, choose a company such as `INFY.NS`, select daily bars and a preset, then review the dates, costs and data quality before running. Open **Backtest results** to inspect the trades behind the return.

| When you want to… | Open | What to check |
|---|---|---|
| Review the day | Dashboard | Action counts, latest completed bar, indicator values and signal dates |
| Find new candidates | Top 100 scan | Entry matches, failed downloads and trade counts |
| Reuse a rule | Strategy library or Strategy builder | Save an editable copy of the rules |
| Follow one company and rule | Currently Using or Strategy Watchlist | Choose watch only, a paper trade or a real position |
| Review exposure | Portfolio | Holdings by company or strategy, cost and profit or loss |
| Investigate a change | Signal History or Notifications | When the rule fired and whether it was reconstructed |
| Check a past decision | Archive & Journal | Recorded exit versus the strategy’s first exit |
| Compare experiments | Run history → Compare runs | Dates, instruments, costs and comparison warnings |

### Read a signal

For example, suppose your rule says **enter when SMA 50 crosses above SMA 20** and **exit when it crosses below**. The numbers below are illustrative.

| Completed session | SMA 50 | SMA 20 | What changed |
|---|---:|---:|---|
| Monday | 98 | 100 | No entry yet |
| Tuesday | 102 | 101 | Crossed above. Entry signal for a watch |
| Wednesday | 104 | 102 | Still above. No new crossover |
| Thursday | 101 | 103 | Crossed below. Exit signal for a recorded position |

Check the **bar date** before acting. A signal marked **Reconstructed** was found by replaying missed bars when the app reopened. It may have occurred several sessions ago. The app cannot send alerts while the server is stopped.

- **WAIT / ENTRY SIGNAL** describe a watched rule. Neither records a purchase.
- **HOLD / CAUTION / EXIT** describe an open position. Caution means the price is near a configured threshold.
- **DATA UNAVAILABLE** means there is insufficient reliable data to evaluate the rule. Check the price source and refresh.

## Top 100 scan

1. **Check the company list.** Refresh from NSE and Yahoo to rank Nifty 500 constituents by market capitalisation, or inspect the bundled [fallback list](data/universe_top100.json). Each run records the list it used.
2. **Run the scan.** The app checks selected rules against each company’s latest completed bar. Only matching long-entry rules advance to historical backtesting. Large scans can take hours. Open an interrupted scan and choose **Resume** to continue.
3. **Check coverage first.** A company with failed price data is different from a company with no matching rule. Review failures before interpreting the rankings.
4. **Inspect the evidence.** Compare CAGR, drawdown, Sharpe ratio and trade count. **Low sample** flags 0–4 trades. Use the minimum-trades filter to narrow results. Testing today’s constituents over earlier dates can introduce survivorship bias.
5. **Save or track.** Saving keeps reusable rules in the library. To get dashboard updates, start tracking the company and strategy. Choose **watch only** if you have no position.

### Find recent entries

Use **Entry rules first met** to filter by **Today**, **Yesterday** or **Last 7 days**. These are calendar days in India (IST), including today in the seven-day window.

- **Active since** shows when the current uninterrupted match began. **Scan bar** shows the date the scan evaluated.
- **Already active** means the first available bar matched. The exact start may be earlier.
- **Date unavailable** on an older scan means you need to rerun it to calculate the dates.

For example, if a rule first matched on Friday and stayed true on Monday, Monday’s scan shows Friday under **Active since**. On the tracked strategy’s entry card, **Last met** shows Monday. If the rule stops matching on Tuesday, **Last met** still shows Monday.

A match describes the entry condition on the scan date. The return figures describe the historical test. Open the underlying run to inspect individual trades or export the table to CSV or Excel.

> [!NOTE]
> Runs saved before the December 2026 audit used older fill rules. Run them again before relying on their figures.

## Positions and portfolio

Tracking freezes a copy of the strategy. Editing its library version later leaves existing monitors unchanged. Record the actual date, fill price, quantity and fees when you buy, add shares, sell part of a position or close it.

Positions are compared with prices that are not reduced for later dividends. If your entry price no longer fits the price history (often after a split or bonus), the app shows DATA UNAVAILABLE so you can correct it.

Portfolio uses **average cost** and recorded fees. It excludes paper trades and watch-only entries. Missing or stale prices can leave valuations unavailable. A closed position moves to **Archive & Journal**.

## Updates and backups

> [!TIP]
> Before updating, close the running app and keep a separate copy of your existing database. Keep the old folder until you have checked your history.

Extract the new ZIP into a fresh folder. On the same computer and user account, the launcher reuses the existing local database. The default locations are listed below.

| Platform | Database folder |
|---|---|
| Windows | `%LOCALAPPDATA%\BacktestingStudio\LocalApp` |
| macOS and Linux | `~/.local/share/BacktestingStudio/LocalApp` |

On Windows, paste the path into File Explorer’s address bar. On a Mac, press **Shift+Command+G** in Finder and paste the path.

If your older installation has `backtesting_studio.db` in the project folder, copy it beside the new launcher **before the first launch**. The launcher imports it only if there is no existing profile database. Keep the original until you confirm your saved work is visible. Let each machine build its own `.venv` and `frontend/node_modules`.

- **Create a backup** — Open **Settings → Backups**. The launcher keeps 14 daily snapshots. Manual backups and recovery copies are separate.
- **Restore** — Select a backup, queue the restore and restart the app. You can cancel before restarting. To undo a restore, select the recovery copy made just before it and restart again.

Backups cover the SQLite database. Keep separate copies of imported CSV files and exported reports.

## Data sources

| Source | Use | Requirements |
|---|---|---|
| Yahoo Finance via `yfinance` | Historical prices and monitoring | Internet access. Prices may be delayed and requests rate-limited |
| Manual CSV | Reproducible tests using your own prices | Place files such as `data/manual_csv/INFY.NS.csv` in the project folder |
| Synthetic demo | Explore the interface | Generated prices, excluded from Run history |

Example CSV format with illustrative values

```csv
Date,Open,High,Low,Close,Volume
2026-01-05,100,105,99,103,150000
2026-01-06,104,107,101,102,175000
```

Include enough earlier bars for the longest indicator to warm up. For symbols with special characters, use the filename shown by the app. For example, `M&M.NS` maps to `M_M.NS.csv`.

## Troubleshooting

| Symptom | What to do |
|---|---|
| Python or Node.js cannot be found | Check `python --version` on Windows or `python3 --version` on Mac and Linux. Check `node --version` on all platforms. Reopen the launcher after installing dependencies. |
| A `pip` import error mentions `open_rich_spinner` | The launcher attempts one automatic repair of the project’s Python environment. If it still fails, close the app, rename the project’s `.venv` folder to `.venv-old` and relaunch. |
| The build reports a missing `clock` export in `universe/run/page.tsx` | An older file may have survived an update. The current launcher moves that file aside. If the error persists, extract a fresh ZIP into a new folder. |
| The browser did not open | Use the local address printed in the launcher window. The port can change if another app uses it. |
| History looks empty after updating | Check the profile path above and preserve both databases. Copying a file beside the launcher cannot replace an existing profile. |
| Some scan results are missing | Inspect failed companies and their error messages. If Yahoo limited requests, wait before retrying or supply CSV data. |
| A signal looks old | Check the latest completed session, exchange holidays and whether the event was reconstructed. |

## Research reference

<details>
<summary>Simulation assumptions and limitations</summary>

The engine uses [backtesting.py](https://kernc.github.io/backtesting.py/).

- Rules are evaluated after a bar closes; simulated market orders fill at the **next bar's open**. Indicators use only past bars.
- Crossovers are events (true only on the crossing bar). Percentage rules need an explicit reference.
- If an exit and an entry are true on the same bar, the exit wins. No pyramiding. Whole shares only.
- Commission and slippage are per side and apply to exits as well as entries. Stops and targets are measured from the fill price and checked against bar high/low from the fill bar; if both fall in one bar the stop is assumed first.
- A signal on the last bar is not filled. A position still open at the end is valued at the last close.
- Formulas, accounting and limits are in [FINANCIAL_VALIDATION.md](FINANCIAL_VALIDATION.md); findings in [INDEPENDENT_AUDIT.md](INDEPENDENT_AUDIT.md).
- Indicator warm-up history before the start date is used for calculation only and excluded from results.
- Reports are generated from stored results. Available formats vary by screen and include PDF, Excel, CSV, JSON and HTML.
- Native `backtesting.py` statistics are shown unmodified; derived analytics are labelled separately.

The app supports a single test or a 60/20/20 training, validation and test split. Annualised ratios assume 252 trading days and may be misleading for intraday bars. Intraday positions can remain open overnight.

The simulation does not model tick-level execution, partial fills, liquidity, taxes, margin interest or margin calls. Portfolio tracking is separate from a multi-asset portfolio backtest. Parameter optimisation and walk-forward evaluation are unavailable.

</details>

<details>
<summary>Strategy builder, charts and candlestick rules</summary>

Use presets as editable starting points. Combine conditions with AND, OR and NOT, then review the plain-English rule preview.

- 60 indicators, including VWAP (session VWAP on intraday bars, rolling N-bar VWAP on daily), ADX/DI, Supertrend, Donchian, Keltner, MFI, Aroon, Williams %R, HMA/DEMA/TEMA and more.
- 20 one-click rule templates, "rising/falling for N bars" conditions, trailing stop and re-entry cooldown.
- "Preview on chart" in the builder runs the rules once on the chosen data and marks every buy and sell, without saving anything.
- Results > Equity curve > Price and trades: Candles / OHLC / Line, Buy and Sell markers at the exact fill bar and price, entry-to-exit lines (green win, red loss), indicator overlays, RSI/MACD-style panels, volume, and a jump-to-trade picker.

- **54 candlestick patterns** (single, two, three and five-candle: doji family, hammer, hanging man, shooting star, marubozu, engulfing, harami, piercing line, dark cloud, tweezers, kickers, morning/evening stars, abandoned baby, three white soldiers / black crows, three inside/outside, rising/falling three methods, inside/outside bar, NR7 and more). In the rule builder use **Add candlestick pattern...** or pick any `cdl_*` indicator and test it equals 1.
- Every threshold is a percentage you can change per rule (`doji_pct`, `small_pct`, `long_pct`, `shadow_pct`, `tiny_pct`, `tol_pct`, `gap_pct`, `min_range_pct`) plus a trend filter (`trend_bars`, `trend_pct`; 0 switches it off) so a hammer only counts after, say, a 2% fall over 3 bars.
- A pattern is flagged on the bar that *completes* it; the order fills at the next open. Candle measures (`candle_body_pct`, shadows, close location, up/down streaks) let you write your own percentage-based patterns.
- Patterns are drawn as triangles on the chart candles. Presets: Bullish candlestick reversal, Engulfing long/short, Strong bullish candle momentum.

Supported bar sizes include 1m, 5m, 15m, 30m, 1h, daily, weekly and monthly. Provider history limits vary by interval.

</details>

<details>
<summary>Monitoring, price freshness and exit rules</summary>

The [monitor engine](backend/monitor_engine.py) uses the same compiled rules as the backtest. It replays bars from the recorded entry.

- stop-loss and target against each later bar's high / low (a gap through the level fills at the open; stop first if both are touched in one bar);
- the trailing stop follows the best high (low for shorts) of completed bars since entry and never loosens;
- exit rules on each completed bar's close, with the entry price and bars held, filling at the next open; AND / OR / NOT groups are kept exactly, and crossovers compare the previous and the current bar;
- the maximum holding period closes at the next open.

The monitor skips entry-day high and low checks because the order of intraday prices is unknown. Forming bars are provisional. The [market calendar](backend/market_calendar.py) uses exchange hours, weekends and the [holiday file](data/market_holidays.json) to assess freshness.

The monitor shares cached prices across strategies for the same stock and interval. If a download fails, freshness checks determine whether the cache is usable. Background refresh requires a running server and the corresponding preference enabled.

</details>

<details>
<summary>Development and automated tests</summary>

For development, run these commands from the repository root in an activated Python virtual environment. Use the normal launcher for local profile migration and scheduled restores.

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests -q
cd frontend
npm ci
npm run lint
npm run build
```

For hot reload, run `python -m uvicorn backend.main:app --reload --port 8000` from the repository root and `npm run dev` from `frontend/` in a second terminal. Open [localhost:3000](http://localhost:3000). The frontend proxies API requests to port 8000.

See the [Windows and macOS launcher workflow](.github/workflows/windows-local.yml) for automated startup and regression checks.

</details>
