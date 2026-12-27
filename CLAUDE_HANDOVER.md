# Handover

Last updated 27 December 2026. Read this, then `INDEPENDENT_AUDIT.md` and `FINANCIAL_VALIDATION.md`.

## Repositories and branches

- `backtesting_studio` is the app that runs on the owner's Windows laptop. `main` holds the released version.
- The December 2026 audit was done on `audit/independent-2026-12` and merged into `main`; the owner authorised that merge.
  Outside that, ask before merging into `main`. Never force-push.
- `backtesting_studio_UIUX` is the design sandbox with sample data. Do not modify it.
- Latest commit: see `git log -1 origin/main`.

## Done in the audit

See the issue table in `INDEPENDENT_AUDIT.md`. In short: fill, slippage, stop and final-bar errors; data freshness;
monitoring and journal errors; offline native chart; smaller UI fixes.

## Remaining

1. Owner to run `start.bat` on the laptop and re-run any saved backtests they rely on.
2. A full live Top 100 scan, to measure Yahoo rate limiting.
3. Possible features, each needing the owner's choice: split/bonus adjustment entry, FIFO/tax view, hiding scan runs from
   Run history, favourites and saved drafts from the sandbox.
4. Open the batch report export and check its contents.

## Decisions on record

- Average cost, not FIFO.
- No cloud, login, broker connection or order execution.
- Never commit databases or trading records.

## Things that will bite

- `backtesting.py` is pinned at 0.6.6; `StudioBroker` overrides private methods.
- Tests and manual runs must set `STUDIO_DATA_DIR` to a temporary folder.
- `scripts/real_data_check.py` needs internet; CI runs it in the `real-data` job (non-blocking).

## Resume

```bash
git checkout main && git pull
pip install -r requirements-dev.txt
python -m pytest tests -q
cd frontend && npm ci && npm run lint && npm run build && cd ..
node --experimental-strip-types tests/frontend/drawdown.mjs
node --experimental-strip-types tests/frontend/breakdown.mjs
```
