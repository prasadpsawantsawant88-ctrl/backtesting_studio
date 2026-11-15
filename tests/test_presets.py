import pytest

from backend.backtest_service import execute_backtest
from backend.strategy_presets import PRESETS, build_preset
from backend.strategy_schema import validate_strategy

IDS = [p["id"] for p in PRESETS]


def test_ids_are_unique_and_sections_known():
    assert len(IDS) == len(set(IDS))
    assert {p["section"] for p in PRESETS} == {"Indicator strategies", "Candlestick strategies", "Rule templates"}
    assert len(PRESETS) >= 100


@pytest.mark.parametrize("pid", IDS)
def test_every_preset_validates_and_runs(tmp_path, pid):
    s = build_preset(pid, {}, {})
    s.update({"instrument": "TESTCO.NS", "benchmark": "^BENCH"})
    assert validate_strategy(s)["valid"], validate_strategy(s)
    req = {"strategy": s, "data": {"provider": "synthetic_demo", "start": "2017-01-01", "end": "2022-12-31", "adjusted": True}, "evaluation": {"mode": "single"}}
    run = execute_backtest(req, pid, tmp_path)["runs"][0]
    assert run["bars"] > 500 and "explain" in run


def test_parameters_have_sane_bounds():
    for p in PRESETS:
        for x in p["params"]:
            assert x["min"] <= x["default"] <= x["max"], (p["id"], x["name"])
