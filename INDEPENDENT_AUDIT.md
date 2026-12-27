# Independent audit, December 2026

## Scope and method

The app is a local, single-user tool for Indian equities: backtests, a Top 100 scan, tracked positions and an average-cost
portfolio, started with `start.bat`. The audit did not rely on earlier reports. It read the code, ran the tests, drove the
screens in headless Chromium against the real backend, opened the exported files, and ran the launcher and tests on a
GitHub Windows runner.

Evidence labels used below: **run** (executed), **read** (code inspection only), **synthetic** or **real** data.

The browser runs used made-up prices because Yahoo Finance is blocked from the audit workspace. Real prices were used only
in the cross-check on GitHub Actions.

## Issues found and fixed

Critical means money figures or signals were wrong.

| # | Severity | Issue | Effect on you | Fix | Verified |
|---|---|---|---|---|---|
| 1 | Critical | Exits paid no slippage although reports showed it as charged | Returns overstated; cost column inconsistent | Broker applies it on every exit | tests, real data |
| 2 | Critical | Stops and targets were set from the signal close, not the fill | A gap could trigger an instant "profit" or stop that could not happen | Levels measured from the fill | tests |
| 3 | Critical | Stops were not applied on the entry bar | Losses understated | Checked from the fill bar | tests |
| 4 | Critical | A signal on the final close filled at that same day's open (library behaviour) | Look-ahead on the latest trade; 3 of 6 real stocks disagreed with the reference | Final-bar orders dropped, open trades valued at last close | tests, real data 6/6 |
| 5 | High | Cached prices could be served as current after the market closed | Signals from old data | Freshness tied to the last completed session; failed downloads are flagged | tests, run offline |
| 6 | High | Scans stopped at yesterday even after today's close | Missed today's signals | Uses the last completed session | tests |
| 7 | High | A split or typo could make a position's entry price nonsense and still produce HOLD or EXIT | False signals | Shows DATA UNAVAILABLE and asks you to check | tests |
| 8 | High | Positions were compared with dividend-adjusted prices | Stops and returns drifted from what you paid | Unadjusted prices for positions | tests |
| 9 | High | A missed entry whose exit had already fired still read as current | You might buy late | The alert says it is over | tests |
| 10 | High | Journal return used the wrong cost after buy, sell, buy again; back-dated sales could oversell | Wrong realised return | Cost of shares sold; date check | tests |
| 11 | Medium | Closed positions showed the first buy price as the entry | 960 to 980 looked like +2% when the result was +0.51% | Shows average cost | tests, run |
| 12 | Medium | A missed exit was logged at today's price | Signal History misleading | Logged at the strategy's exit price | tests, run |
| 13 | Medium | Native chart loaded from a CDN | Blank chart offline and in saved HTML | Script embedded in the file | tests, run with network blocked |
| 14 | Medium | Too little back-off on Yahoo rate limits (earlier scan reached 76/100) | Incomplete scans | Spaced requests, longer retries | tests; live effect not measured |
| 15 | Low | Aroon tie and MFI edge cases | Wrong value on rare bars | Fixed | tests |
| 16 | Low | Scan filters reset on returning from a result | Annoyance | Kept per scan | run |
| 17 | Low | Phone: company names and dates truncated or wrapped | Readability | Layout fixed | run at 375px |
| 18 | Low | Asset list took about 100 Tab presses to pass | Keyboard use | One Tab stop, arrow keys | run |
| 19 | Info | Scan results gave no warning about testing hundreds of rules | Overconfidence | Warning added | run |
| 20 | Info | `backend/universe_batch.py` was unused and called database functions that do not exist | None at runtime | Removed | read, tests |

**Saved runs made before this audit used the old fill rules (items 1 to 4). Re-run anything you rely on.**

## Open issues and limitations

| Item | Note |
|---|---|
| No split or bonus adjustment entry | After a split, correct the position by hand. Ratios under about 1.2 (small bonuses) are not detected |
| Stops on your entry day | Monitoring skips them because intraday order is unknown; backtests apply them |
| Watch strategies | A missed entry is marked over only for fixed exit rules, not stop or target levels |
| FIFO lots and tax | Average cost only |
| Indicator conventions | ATR, RSI seeding and others can differ from charting sites; see FINANCIAL_VALIDATION.md |
| Survivorship bias | The Top 100 list is today's membership |
| Run history | A large scan adds hundreds of runs and pushes your own runs down. The list shows the latest 100 |
| Old scan charts | Top 100 runs have no native chart. Re-run one from New backtest to get it |
| UIUX sandbox | Its exposure view is already covered by Portfolio grouping. Its resume-draft list and favourites were not ported |
| Alerts | Nothing runs while the app is closed. Missed bars are rebuilt on the next open |

## Verification status by component

| Component | Rating | Basis |
|---|---|---|
| Backtest execution and costs | Verified | tests, independent reference, real data for one strategy |
| Core metrics | Verified | independent calculation (synthetic) |
| Indicators | Working with limitations | main ones checked; not all 60 and 54 candle patterns re-derived |
| Data download and cache | Working with limitations | real download worked on GitHub; rate limiting not stress-tested live |
| Top 100 scan | Working with limitations | full run on synthetic prices: 93 of 100 companies seen at last count, 785 backtests, 0 failed. No full live scan |
| Monitoring and missed signals | Working with limitations | tests and UI runs; see open issues |
| Portfolio accounting | Verified for average cost | worked example through the UI |
| Backup, restore, undo | Verified | UI run plus restart |
| Exports | Verified for single backtest and scan | PDF, Excel, CSV, JSON, HTML opened. Batch report not opened in this audit |
| Windows launcher | Verified on a GitHub runner | cold and repeat launch. Not run on your laptop |
| UI and accessibility | Working with limitations | page sweep at 320 to 1920px, light and dark, keyboard backtest. No screen-reader test |

## Test results

- Before the audit: 520 passed.
- After: 541 passed locally (Python 3.13) and on the Windows runner. Type check, production build and both frontend scripts pass.
- Real-data cross-check: 6 of 6 match.
