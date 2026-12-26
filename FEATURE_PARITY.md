# Feature parity and navigation

"App" is this repository on `frontend-integration`. "Sandbox" is `backtesting_studio_UIUX`. Based on reading the code and
the browser checks in `CLAUDE_HANDOVER.md`; it is not a full audit of every control.

| Area | Sandbox | App | Status |
|---|---|---|---|
| Visual design, sidebar, phone drawer | Yes | Yes | Ported, browser checked |
| Result tabs, drawdown drill-down, trade-to-net breakdown | Yes | Yes | Ported, browser checked |
| Backtest engine, costs, next-open fills, exports | Sample data | Real | App only, automated tests |
| Run history, compare runs | Yes | Yes | Comparability warnings not ported |
| Labelled report headers, survivorship and evidence notes | Yes | Partial | Not ported |
| Top 100 scan | Sample | Real | Minimum-trades filter and low-sample badge not ported |
| Metric glossary tooltips | Yes | Not checked | Compare before porting |
| Portfolio page and exposure by stock or strategy | Yes | No page | Positions live under Currently Using |
| Tracked positions, partial exits, journal | Browser storage | SQLite | App, automated tests |
| Watch list, signal history, alerts | Browser storage | SQLite | App, automated tests |
| Missed entry signals | Yes | Yes | Built in the app this round |
| Dashboard attention list | Partly | Yes | Built in the app |
| Lot-level (FIFO) accounting | Not checked | No (average cost) | Needs owner decision |
| Database backup | n/a | Daily, automatic | No restore screen |

## Navigation

| Group | Page | Route |
|---|---|---|
| Overview | Dashboard | `/` |
| Backtesting | New backtest | `/new/` |
| | Strategy library | `/library/` |
| | Strategy builder | `/builder/` |
| | Backtest results (batch runs at `/batch/`) | `/results/` |
| | Run history | `/saved/` |
| | Compare runs | `/compare/` |
| Market research | Top 100 scan | `/universe/` |
| Strategy monitoring | Currently Using (plus `/monitor/new/`, `/monitor/view/`) | `/monitor/` |
| | Strategy Watchlist | `/monitor/watchlist/` |
| | Signal History | `/monitor/signals/` |
| | Notifications | `/notifications/` |
| | Archive & Journal | `/monitor/archive/` |
| Settings | Preferences & Data, Help, Account | `/settings/`, `/help/`, `/account/` |
