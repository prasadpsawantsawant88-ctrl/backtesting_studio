"""Research-validation helpers: chronological splits and overfitting / sample-size warnings."""

EVAL_LABELS = {
    "single": "Single exploratory historical simulation. This is NOT independent validation: if you chose the rules after looking at this period, the result is in-sample.",
    "split": "Chronological 60/20/20 split with the strategy fixed in advance. Parameters are never selected by this run; if you retune after seeing validation or test numbers, those segments stop being independent.",
}


def split_windows(start_idx, end_idx, train=0.6, val=0.2):
    n = end_idx - start_idx
    a = start_idx + int(n * train)
    b = start_idx + int(n * (train + val))
    return [("training", start_idx, a), ("validation", a, b), ("test", b, end_idx)]


def run_warnings(native, n_trades, eval_mode, data_quality, configs_tested=1):
    w = []
    if n_trades == 0:
        w.append("No trades were produced: ratios such as Sharpe, Win Rate and Profit Factor are unavailable, not zero.")
    elif n_trades < 30:
        w.append(f"Only {n_trades} trades: far too few for statistical confidence. Treat the figures as anecdotal.")
    sharpe, cagr = native.get("Sharpe Ratio"), native.get("CAGR [%]")
    if sharpe is not None and sharpe > 2.5:
        w.append(f"Sharpe ratio {sharpe:.2f} is unusually high for a daily-bar strategy. Check for data errors, look-ahead leakage or overfitting before trusting it.")
    if cagr is not None and cagr > 60:
        w.append(f"CAGR {cagr:.0f}% is unusually high. Compare against cost sensitivity and an untouched test period.")
    if configs_tested > 20:
        w.append(f"{configs_tested} configurations were tested: selecting the best of many backtests inflates apparent performance (see Bailey et al., 'The Probability of Backtest Overfitting').")
    if eval_mode == "single":
        w.append("Exploratory single backtest: not validation. Use the split mode for a chronological train/validation/test check.")
    w.extend(data_quality.get("warnings", []))
    w.append("Historical performance does not guarantee future returns. Positive past returns do not make a strategy 'profitable' going forward.")
    return w
