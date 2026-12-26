import time

from tests.test_service_api import client, request  # noqa: F401  (fixture)
from backend.strategy_presets import PRESETS


def wait_batch(client, bid, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        b = client.get(f"/api/batches/{bid}").json()
        if b["status"] in ("done", "failed", "cancelled"):
            return b
        time.sleep(0.5)
    raise AssertionError("batch timeout")


def body(items, mode="single"):
    r = request(mode)
    return {"base": r["strategy"], "items": items, "data": r["data"], "evaluation": r["evaluation"]}


def test_batch_runs_every_strategy_and_saves_each(client):
    ids = ["sma_crossover", "rsi_reversion", "cdl_hammer", "supertrend_follow"]
    bid = client.post("/api/backtests/batch", json=body([{"preset": i} for i in ids])).json()["id"]
    b = wait_batch(client, bid)
    assert b["status"] == "done" and [i["status"] for i in b["items"]] == ["done"] * len(ids)
    assert {i["section"] for i in b["items"]} == {"Indicator strategies", "Candlestick strategies"}
    for item in b["items"]:
        assert item["windows"], item
        res = client.get(f"/api/backtests/{item['id']}/results").json()       # each strategy is its own full result
        assert res["strategy"]["instrument"] == "TESTCO.NS" and res["runs"]


def test_wizard_settings_override_each_strategy(client):
    bd = body([{"preset": "sma_crossover"}])
    bd["base"] = {**bd["base"], "initial_capital": 555000, "costs": {"commission_rate": 0.002, "slippage_rate": 0.0}}
    b = wait_batch(client, client.post("/api/backtests/batch", json=bd).json()["id"])
    res = client.get(f"/api/backtests/{b['items'][0]['id']}/results").json()
    assert res["strategy"]["initial_capital"] == 555000 and res["strategy"]["costs"]["commission_rate"] == 0.002


def test_split_mode_gives_three_windows(client):
    b = wait_batch(client, client.post("/api/backtests/batch", json=body([{"preset": "sma_crossover"}], "split")).json()["id"])
    assert len(b["items"][0]["windows"]) == 3


def test_one_failure_does_not_stop_the_batch(client):
    bad = {"definition": {"name": "Broken", "mode": "long_only", "entry_rules": {"logic": "AND", "conditions": [{"left": {"ind": "nope"}, "operator": "gt", "right": {"value": 1}}]}, "exit_rules": {"logic": "OR", "conditions": []}}}
    b = wait_batch(client, client.post("/api/backtests/batch", json=body([bad, {"preset": "sma_crossover"}])).json()["id"])
    assert [i["status"] for i in b["items"]] == ["failed", "done"] and b["items"][0]["error"]


def test_saved_strategy_in_a_batch(client):
    from backend.strategy_presets import build_preset
    s = build_preset("ema_crossover", {}, {}); s.update({"instrument": "X.NS", "name": "Mine"})
    sid = client.post("/api/strategies", json=s).json()["id"]
    b = wait_batch(client, client.post("/api/backtests/batch", json=body([{"saved_id": sid}])).json()["id"])
    assert b["items"][0]["name"] == "Mine" and b["items"][0]["status"] == "done"


def test_validation_and_limits(client):
    assert client.post("/api/backtests/batch", json=body([])).status_code == 422
    assert client.post("/api/backtests/batch", json=body([{"preset": "nope"}])).status_code == 422
    assert client.post("/api/backtests/batch", json=body([{"preset": "sma_crossover"}] * 201)).status_code == 422


def test_cancel(client):
    bid = client.post("/api/backtests/batch", json=body([{"preset": p["id"]} for p in PRESETS[:40]])).json()["id"]
    client.post(f"/api/batches/{bid}/cancel")
    b = wait_batch(client, bid)
    assert b["status"] == "cancelled" and any(i["status"] == "cancelled" for i in b["items"])


def test_presets_needing_a_benchmark_are_skipped_without_one(client):
    bd = body([{"preset": "relative_strength"}, {"preset": "sma_crossover"}])
    bd["base"] = {**bd["base"], "benchmark": None}
    b = wait_batch(client, client.post("/api/backtests/batch", json=bd).json()["id"])
    assert [i["status"] for i in b["items"]] == ["skipped", "done"] and "benchmark" in b["items"][0]["error"]


def test_all_presets_in_one_batch(client):
    b = wait_batch(client, client.post("/api/backtests/batch", json=body([{"preset": p["id"]} for p in PRESETS])).json()["id"], timeout=500)
    assert b["status"] == "done" and len(b["items"]) == len(PRESETS)
    assert all(i["status"] in ("done", "skipped") for i in b["items"]), [(i["name"], i["error"]) for i in b["items"] if i["status"] == "failed"]


def test_batch_report_pdf_and_xlsx(client):
    import io
    from pypdf import PdfReader
    from openpyxl import load_workbook
    ids = ["sma_crossover", "rsi_reversion", "cdl_hammer", "supertrend_follow", "ema_crossover"]
    bad = {"definition": {"name": "Broken", "mode": "long_only", "entry_rules": {"logic": "AND", "conditions": [{"left": {"ind": "nope"}, "operator": "gt", "right": {"value": 1}}]}, "exit_rules": {"logic": "OR", "conditions": []}}}
    bid = client.post("/api/backtests/batch", json=body([{"preset": i} for i in ids] + [bad], "split")).json()["id"]
    b = wait_batch(client, bid)
    done = [i["name"] for i in b["items"] if i["status"] == "done"]
    r = client.get(f"/api/batches/{bid}/report?format=pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    for needle in ("Part 1. Overall", "Part 2. The best strategies", "Best by return", "Best by risk", "Part 3. The worst strategies", "Worst by return", "Worst by risk", "Part 4. Each strategy applied individually", "equal-weight blend", "Broken"):
        assert needle in text, needle
    for name in done:
        assert text.count(name) >= 2, name
    x = client.get(f"/api/batches/{bid}/report?format=xlsx&window=Test")
    wb = load_workbook(io.BytesIO(x.content))
    assert "All strategies" in wb.sheetnames and "All trades" in wb.sheetnames
    assert client.get(f"/api/batches/{bid}/report?format=zip").status_code == 422
    assert client.get("/api/batches/nope/report").status_code == 404


def test_clear_all_saved_research(client):
    bid = client.post("/api/backtests/batch", json=body([{"preset": "sma_crossover"}])).json()["id"]
    wait_batch(client, bid)
    r = client.delete("/api/backtests")
    assert r.status_code == 200
    assert client.get("/api/backtests").json() == []


def test_trade_reasons_carry_worked_arithmetic(client):
    ids = ["sma_crossover", "rsi_reversion", "cdl_hammer", "bollinger_reversion"]
    bid = client.post("/api/backtests/batch", json=body([{"preset": i} for i in ids])).json()["id"]
    b = wait_batch(client, bid)
    seen = 0
    for it in b["items"]:
        if it["status"] != "done":
            continue
        res = client.get(f"/api/backtests/{it['id']}/results").json()
        for run in res["runs"]:
            for ex in run["explain"].values():
                for side in ("entry", "exit"):
                    for item in ex[side]["items"]:
                        assert item["worked"], (it["name"], item["text"])
                        assert all("text" in w and "ok" in w for w in item["worked"])
                        seen += 1
                        if side == "entry":
                            assert item["worked"][-1]["ok"] is True, (it["name"], item["worked"][-1])
    assert seen > 0


def test_todays_signals(client, monkeypatch):
    from backend import data_provider, job_manager, signal_service
    always = {"definition": {"name": "Always in", "mode": "long_only", "entry_rules": {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "gt", "right": {"value": 0}}]},
                             "exit_rules": {"logic": "OR", "conditions": []}, "risk": {"stop_loss_pct": 5, "take_profit_pct": 10}}}
    never = {"definition": {"name": "Never in", "mode": "long_only", "entry_rules": {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "lt", "right": {"value": 0}}]},
                            "exit_rules": {"logic": "OR", "conditions": []}}}
    bid = client.post("/api/backtests/batch", json=body([always, never, {"preset": "rsi_reversion"}])).json()["id"]
    b = wait_batch(client, bid)
    assert [i["status"] for i in b["items"]] == ["done"] * 3
    # synthetic prices are refused: the signal would mean nothing
    r = client.get(f"/api/batches/{bid}/signals")
    assert r.status_code == 422 and "real prices" in r.json()["detail"]
    # pretend the batch used a real provider, but serve synthetic prices to keep the test offline
    # a nested patch context, so undoing it leaves the client fixture's temporary database in place
    with monkeypatch.context() as mp:
        real = {**job_manager.batch_status(bid), "synthetic": False, "data": {**b["data"], "provider": "yfinance"}}
        mp.setattr(signal_service.job_manager, "batch_status", lambda _id: real)
        mp.setattr(signal_service, "load_history", lambda sym, start, end, interval, provider, adjusted, refresh: data_provider.load_history(sym, "2021-01-01", "2023-06-30", interval, "synthetic_demo", True, False))
        out = client.get(f"/api/batches/{bid}/signals").json()
        by = {x["name"]: x for x in out["rows"]}
    assert out["n_strategies"] == 3 and out["bar_date"] and out["last_close"] > 0 and "not advice" in out["disclaimer"]
    a = by["Always in"]
    assert a["signal"] == "long" and a["stop"] == round(out["last_close"] * 0.95, 2) and a["target"] == round(out["last_close"] * 1.10, 2)
    assert a["items"][0]["met"] and a["items"][0]["worked"] and "Entry rules are true" in a["summary"]
    assert by["Never in"]["signal"] == "none" and by["Never in"]["summary"].startswith("0 of 1")
    assert out["rows"][0]["name"] == "Always in" and out["n_long"] >= 1
    assert client.get("/api/batches/nope/signals").status_code == 404
