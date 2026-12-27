# Financial validation

How the figures are calculated, what was checked, and where the model stops. Written for the audit of 27 December 2026.

## Execution conventions

| Item | Rule |
|---|---|
| Signal | Checked on a completed bar's close |
| Fill | Next bar's open |
| Signal on the last bar of a test | Not filled. There is no next bar |
| Open position at the end of a test | Valued and closed at the last close, with slippage and commission |
| Exit and entry on the same bar | Exit wins |
| Pyramiding | None. Whole shares only |
| Commission | Rate x traded value, each side |
| Slippage | Buys fill at price x (1 + rate), sells at price x (1 - rate). Applies to entries and exits, long and short |
| Stop-loss, target, trailing stop | Percentages measured from the actual fill price. Checked from the fill bar onward against high and low |
| Stop and target both inside one bar | Stop is assumed first |
| Gap through a level | Fills at the open |

The engine is `backtesting.py` 0.6.6 with a small `StudioBroker` subclass in `backend/backtest_engine.py`. The version is
pinned because the subclass overrides private methods. Upgrading needs `tests/test_fills.py` and the real-data check to pass.

## Metrics

Daily bars, 252 trading days a year, risk-free rate 0. `r` is the series of daily equity returns.

| Metric | Formula |
|---|---|
| Total return | final equity / starting capital - 1 |
| CAGR | (final / start) ^ (1 / years) - 1, years = calendar days / 365.25 |
| Return (annualised) | (1 + geometric mean of r) ^ 252 - 1 |
| Volatility (annualised) | sqrt((var(r) + (1+g)^2)^252 - (1+g)^504), g = geometric mean |
| Sharpe | annualised return / annualised volatility |
| Sortino | annualised return / (sqrt(mean(min(r,0)^2)) x sqrt(252)) |
| Max drawdown | lowest equity / running peak - 1 |
| Calmar | annualised return / abs(max drawdown) |
| Win rate | winning trades / all trades |
| Profit factor | sum of positive trade returns % / abs(sum of negative trade returns %). It is **not** a ratio of rupee profits |
| Expectancy | mean trade return % (net of commission; slippage is already in the fill prices) |

The risk tab's volatility uses `std(r) x sqrt(252)`, so it differs slightly from the figure in the native statistics. Weekly
and monthly bars make the native annualised ratios approximate; the run shows a note.

## Indicator conventions that differ between platforms

- SMA, WMA: standard. EMA: `alpha = 2/(n+1)`, seeded with the first value.
- RSI: Wilder smoothing (`alpha = 1/n`), seeded with the first value. Early values can differ from charting sites that seed with an SMA.
- ATR: simple mean of true range, not Wilder's.
- Bollinger bands: sample standard deviation (n - 1).
- VWAP on daily bars: rolling N-bar VWAP of (high+low+close)/3.
- Aroon: when two bars tie for the extreme, the most recent counts. MFI is 100 when there is only positive money flow.

Compare these with your charting tool before relying on a threshold rule that sits close to its trigger.

## Your crossover example

"SMA 50 crosses above SMA 20 = buy" is kept exactly as written. The entry is true only on the bar where SMA 50 moves from
at or below SMA 20 to above it. The periods are not swapped.

## Portfolio accounting (average cost)

- Buying adds price x quantity to the cost basis. Average = basis / open quantity.
- Selling `q` shares: gross = (price - average) x q. Net = gross - this sale's fees - a `q / open quantity` share of buy fees not yet charged.
- After a full close, the average shown is the average cost of all shares sold.

Worked example, also run through the screens:

| Step | Calculation | Result |
|---|---|---:|
| Buy 10 at 960, fees 10 | basis 9,600 | average 960.00 |
| Buy 5 at 1,000, fees 5 | basis 14,600 | average 973.33 |
| Sell 6 at 1,040, fees 6 | (1040 - 973.33) x 6 - 6 - 6 | +388.00 |
| Sell 9 at 940, fees 4 | (940 - 973.33) x 9 - 9 - 4 | -313.00 |
| Total | | +75.00, +0.51% on 14,600 |

This is not FIFO. Indian capital-gains tax is normally computed on FIFO lots, so do not use these figures for a tax return.

## What was checked and how

| Check | Data | Result |
|---|---|---|
| Separate pandas simulator vs app, SMA 50/20, 2018-2025, 1,976 bars each | **Real** Yahoo data for RELIANCE, INFY, TCS, HDFCBANK, ITC, TATASTEEL (GitHub Actions) | 6 of 6 match trade count and final equity |
| Separate ledger and metric calculation (return, CAGR, volatility, Sharpe, Sortino, drawdown, Calmar, win rate, profit factor, expectancy) | Synthetic | Match |
| Gaps, stops on the fill bar, exit slippage, final-bar signal | Hand-built bars | `tests/test_fills.py` |
| Exported trade ledger sums to the equity change (98,851.86) | Synthetic | Match |
| Average-cost example above | Entered through the UI | Match |

The real-data check covers one strategy without stops. Stops, targets and the other indicators were checked on
constructed data only. Not every one of the preset strategies was verified by hand.

Run it yourself with internet access: `python -m scripts.real_data_check`.

## Limits of the model

- One instrument per backtest. No liquidity, partial fills, circuit limits or intraday path.
- Costs are a flat commission and slippage rate. STT, stamp duty, exchange fees, GST, DP charges and tax are not modelled
  separately. Put your own all-in estimate into the commission rate.
- Buy and hold uses the same costs. The native "Buy & Hold Return" from the library is close to close and ignores them.
- Yahoo history can be revised, and adjusted prices change after each dividend or split.
- The Top 100 list is today's membership. Past periods therefore show survivorship bias.
- A scan runs hundreds of backtests. Some will look good by chance.
