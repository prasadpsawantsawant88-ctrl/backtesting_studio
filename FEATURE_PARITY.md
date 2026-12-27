# Feature parity and navigation

"App" is this repository. "Sandbox" is `backtesting_studio_UIUX`, which uses sample data. Checked 27 December 2026 by
reading the sandbox's file list and notes and using the app; not a control-by-control comparison.

| Area | App | Note |
|---|---|---|
| Sidebar, phone drawer, light and dark | Yes | Browser checked |
| New backtest, builder, library, results, run history, compare | Yes | Real engine |
| Batch runs | Yes | |
| Top 100 scan with filters and low-sample flag | Yes | Filters kept per scan |
| Metric glossary | Yes | |
| Portfolio with exposure by company or strategy | Yes | Average cost |
| Tracked positions, partial exits, journal, watch list, signals, alerts | Yes | SQLite |
| Missed signals after days away | Yes | Marked "Reconstructed" |
| Backup and restore screen | Yes | Settings |
| Favourites, resume list of unfinished setups | No | In sandbox only |
| Lot-level (FIFO) accounting | No | Owner decision |

## Navigation

| Group | Page | Route |
|---|---|---|
| Overview | Dashboard, Portfolio | `/`, `/portfolio/` |
| Backtesting | New backtest | `/new/` |
| | Strategy library, builder | `/library/`, `/builder/` |
| | Backtest results (batch at `/batch/`) | `/results/` |
| | Run history, Compare runs | `/saved/`, `/compare/` |
| Market research | Top 100 scan | `/universe/` |
| Strategy monitoring | Currently Using (`/monitor/new/`, `/monitor/view/`) | `/monitor/` |
| | Watchlist, Signal History, Archive & Journal | `/monitor/watchlist/`, `/monitor/signals/`, `/monitor/archive/` |
| | Notifications | `/notifications/` |
| Settings | Preferences & Data, Help, Account | `/settings/`, `/help/`, `/account/` |
