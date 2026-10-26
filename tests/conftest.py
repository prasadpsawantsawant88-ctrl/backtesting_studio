import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.strategy_presets import build_preset
from backend.strategy_schema import validate_strategy


def make_ohlc(close, open_=None, n_start="2020-01-01"):
    """Small hand-made OHLC frame. Open defaults to the previous close, High/Low hug Open/Close."""
    close = np.asarray(close, dtype=float)
    open_ = np.r_[close[0], close[:-1]] if open_ is None else np.asarray(open_, dtype=float)
    idx = pd.bdate_range(n_start, periods=len(close))
    return pd.DataFrame({"Open": open_, "High": np.maximum(open_, close), "Low": np.minimum(open_, close), "Close": close, "Volume": 1000.0}, index=idx)


def make_strategy(entry=None, exit_=None, **over):
    """A validated strategy dict. Default: buy when close > 100, no exit rule, zero costs, whole-equity sizing."""
    s = build_preset("sma_crossover", {}, {})
    s.update({"instrument": "TEST", "initial_capital": 100000, "costs": {"commission_rate": 0.0, "slippage_rate": 0.0}, "position_sizing": {"method": "percent_equity", "value": 95}})
    s["entry_rules"] = entry or {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "gt", "right": {"value": 100}}]}
    s["exit_rules"] = exit_ or {"logic": "OR", "conditions": []}
    for k, v in over.items():
        s[k] = v
    s["preset"] = None
    res = validate_strategy(s)
    assert res["valid"], res["errors"]
    return res["strategy"].model_dump() if hasattr(res["strategy"], "model_dump") else res["strategy"]


@pytest.fixture
def rising():
    # 60 flat bars at 90, then a steady climb above 100
    return make_ohlc(np.r_[np.full(60, 90.0), np.linspace(91, 150, 60)])
