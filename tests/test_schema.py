import copy
from backend.strategy_presets import build_preset, presets_for_api
from backend.strategy_schema import validate_strategy

def base():
    s = build_preset("sma_crossover", {}, {}); s["instrument"] = "X"; return s

def test_every_preset_validates():
    for p in presets_for_api():
        s = build_preset(p["id"], {}, {}); s["instrument"] = "X"
        r = validate_strategy(s, benchmark_available=True)
        assert r["valid"], (p["id"], r["errors"])

def test_pct_change_requires_explicit_reference():
    s = base(); s["entry_rules"]["conditions"] = [{"left": {"ind": "close"}, "operator": "pct_change_gte", "right": {"value": 5}}]
    r = validate_strategy(s)
    assert not r["valid"] and any("explicit reference" in e for e in r["errors"])
    assert any(e.startswith("entry_rules condition #1:") for e in r["errors"])

def test_entry_price_reference_not_allowed_in_entry_rules():
    s = base(); s["entry_rules"]["conditions"] = [{"left": {"ind": "close"}, "operator": "pct_change_lte", "right": {"value": -5}, "reference": {"type": "entry_price"}}]
    assert any("entry_price" in e for e in validate_strategy(s)["errors"])
    s2 = base(); s2["exit_rules"]["conditions"] = s["entry_rules"]["conditions"]
    assert validate_strategy(s2)["valid"]

def test_nesting_limit_is_four():
    s = base(); g = {"logic": "AND", "conditions": copy.deepcopy(s["entry_rules"]["conditions"])}
    for _ in range(4): g = {"logic": "AND", "conditions": [g]}      # 5 levels counting the root
    s["entry_rules"] = g
    assert any("nested deeper" in e for e in validate_strategy(s)["errors"])

def test_unknown_operator_indicator_and_param_rejected():
    s = base(); s["entry_rules"]["conditions"] = [{"left": {"ind": "nope"}, "operator": "gt", "right": {"value": 1}}]
    assert not validate_strategy(s)["valid"]
    s["entry_rules"]["conditions"] = [{"left": {"ind": "sma", "params": {"period": 5}}, "operator": "__import__", "right": {"value": 1}}]
    assert any("unknown operator" in e for e in validate_strategy(s)["errors"])
    s["entry_rules"]["conditions"] = [{"left": {"ind": "sma", "params": {"bogus": 5}}, "operator": "gt", "right": {"value": 1}}]
    assert any("no parameter" in e for e in validate_strategy(s)["errors"])

def test_empty_entry_rules_rejected():
    s = base(); s["entry_rules"]["conditions"] = []
    assert any("never trade" in e for e in validate_strategy(s)["errors"])

def test_same_bar_fill_and_unsupported_policies_rejected():
    s = base(); s["execution"] = {"signal_timing": "after_bar_close", "fill_timing": "same_bar_close"}
    assert not validate_strategy(s)["valid"]
    s = base(); s["pyramiding"] = "enabled"
    assert not validate_strategy(s)["valid"]

def test_sizing_and_leverage_rules():
    s = base(); s["position_sizing"] = {"method": "risk_per_trade", "value": 1}
    assert any("stop_loss_pct" in e for e in validate_strategy(s)["errors"])
    s = base(); s["leverage"] = 2
    r = validate_strategy(s); assert r["valid"] and any("Leverage" in w for w in r["warnings"])
    s = base(); s["allow_fractional"] = True
    assert not validate_strategy(s)["valid"]

def test_benchmark_indicator_needs_benchmark():
    s = base(); s["entry_rules"]["conditions"] = [{"left": {"ind": "beta", "params": {"period": 60}}, "operator": "gt", "right": {"value": 1}}]
    assert any("benchmark" in e for e in validate_strategy(s, benchmark_available=False)["errors"])

def test_description_is_generated():
    assert "crosses above" in validate_strategy(base())["description"]
