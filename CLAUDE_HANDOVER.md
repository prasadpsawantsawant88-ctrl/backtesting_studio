# Handover

Last updated 26 December 2026. Read this, then `FEATURE_PARITY.md`, then `MASTER_INTEGRATION_PLAN.md` (the owner's brief).

## Repositories and branches

- `backtesting_studio` is the real app that runs on the owner's Windows laptop. Work branch: `frontend-integration`.
- `backtesting_studio_UIUX` is the design sandbox with sample data. Nothing was changed there.
- `main` is untouched. Do not merge into it without the owner's approval.

`frontend-integration` was branched from `feature/strategy-monitoring`, not from `main`. That unmerged branch already
held the monitoring work (tracked positions, signals, alerts, NSE calendar, journal). Merging this branch into `main`
brings it in too.

## Done

- Fixed Excel export under pandas 3, a test that wrote to the real database, and added NSE 2027 holidays
  (NSE circular 173/2026). Special weekend sessions are not modelled.
- Moved the approved "Daily Review" design into the app, keeping the app's own navigation and API calls.
- `start.bat` / `start.sh` now go through `launch.py`: installs and rebuilds only when needed, backs up the database
  daily (14 kept, in `backups/`), reuses a running copy.
- Dashboard checks tracked strategies when opened and lists what needs attention.
- Watch strategies: entry signals on bars passed while the app was closed are recorded and marked "Reconstructed".
- Fixed: buy-side fees were over-charged after a partial exit, another buy, then a second exit.

## Testing

- `python -m pytest tests -q`: 515 passed at the reconstructed-signals commit; `tests/test_monitor.py` (24) passed after
  the fee fix, including the new accounting test.
- Type check and production build pass. `tests/frontend/*.mjs` passed when added.
- Pages checked in headless Chromium at 1366px and 375px against the real backend with made-up CSV prices.
- **Not tested:** `start.bat` on Windows, live Yahoo Finance, a full Top 100 scan, a batch run, saving from the strategy
  builder. Downloaded reports returned successfully but their contents were not opened.

## Outstanding

1. Run `start.bat` on the owner's laptop and fix whatever Windows shows.
2. Check live Yahoo data for a few NSE symbols.
3. Backup restore screen. Data and backups live inside the app folder, so a fresh download would not carry them over.
4. Port sandbox items listed in `FEATURE_PARITY.md`.
5. Decisions for the owner:
   - The app uses average cost. FIFO lots would change reported profit, so it needs a yes.
   - Whether to add a separate portfolio page or keep positions under "Currently Using".

## Notes

- Reconstructed signals use prices as loaded later (adjusted history can differ from what was visible that day) and the
  strategy rules as they are now. At most 250 bars are replayed. A watch strategy that has never had a successful check
  has no starting point, so nothing is replayed for it.
- Position strategies already replay from the entry date, so exits are not lost.
- The sandbox's later Python engine copy and demo database were not transferred: the app has its own engine.

## Resume

```bash
git checkout frontend-integration
pip install -r requirements-dev.txt
python -m pytest tests -q
cd frontend && npm ci && npm run lint && npm run build && cd ..
node --experimental-strip-types tests/frontend/drawdown.mjs
node --experimental-strip-types tests/frontend/breakdown.mjs
```
