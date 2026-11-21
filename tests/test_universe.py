"""Top 100 batch: company list, per-company strategy switches, the sequential runner, resume, results and export."""
import io
import time

import numpy as np
import openpyxl
import pandas as pd
import pytest

from tests.test_service_api import client  # noqa: F401  (fixture: temporary database and output folder)
from backend import data_provider, database, universe_batch, universe_service
from backend.backtest_engine import BacktestError

HEADER = "Company Name,Industry,Symbol,Series,ISIN Code\n"
SMALL = HEADER + "".join(f"{n} Ltd.,{ind},{s},EQ,INE{i:09d}\n" for i, (n, ind, s) in enumerate(
    [("Alpha", "Power", "ALPHA"), ("Beta Bank", "Financial Services", "BETA"), ("Gamma", "Healthcare", "GAMMA"), ("M and M", "Automobile", "M&M")]))


@pytest.fixture
def small_universe(tmp_path, monkeypatch):
    p = tmp_path / "nifty100.csv"
    p.write_text(SMALL)
    monkeypatch.setattr(universe_service, "UNIVERSE_PATH", p)
    return p


def run_body(provider="synthetic_demo", benchmark="^BENCH", mode="single"):
    return {"base": {"timeframe": "1d", "initial_capital": 100000, "costs": {"commission_rate": 0.001, "slippage_rate": 0.0005}, "benchmark": benchmark},
            "data": {"provider": provider, "start": "2019-01-01", "end": "2022-12-31", "adjusted": True}, "evaluation": {"mode": mode}}


def switch(client, symbols, presets, active=True, exclusive=False):
    r = client.put("/api/universe/activation", json={"symbols": symbols, "presets": presets, "active": active, "exclusive": exclusive})
    assert r.status_code == 200, r.text
    return {c["symbol"]: c["active"] for c in r.json()["companies"]}


def wait_run(client, rid, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        s = client.get(f"/api/universe/runs/{rid}").json()
        if s["status"] in ("done", "stopped", "failed", "interrupted") and rid not in universe_batch._live:
            return s
        time.sleep(0.3)
    raise AssertionError("run timeout")


# ------------------------------------------------------------------ the company list
def test_stored_list_is_nses_nifty_100():
    rows = universe_service.load()
    assert len(rows) == 100 and len({r["symbol"] for r in rows}) == 100
    assert all(r["symbol"].endswith(".NS") for r in rows) and [r["seq"] for r in rows] == list(range(1, 101))
    assert {"RELIANCE.NS", "HDFCBANK.NS", "TCS.NS", "M&M.NS", "BAJAJ-AUTO.NS"} <= {r["symbol"] for r in rows}


def test_list_rejects_a_file_that_is_not_nses_format():
    with pytest.raises(ValueError, match="missing column"):
        universe_service.parse("Name,Ticker\nFoo,FOO\n")


def test_list_follows_the_file_when_it_changes(small_universe):
    assert [r["symbol"] for r in universe_service.load()] == ["ALPHA.NS", "BETA.NS", "GAMMA.NS", "M&M.NS"]
    time.sleep(0.01)
    small_universe.write_text(HEADER + "Delta Ltd.,Power,DELTA,EQ,INE1\n")
    import os
    os.utime(small_universe, (time.time() + 5, time.time() + 5))
    assert [r["symbol"] for r in universe_service.load()] == ["DELTA.NS"]


def test_refresh_replaces_the_list_only_when_the_download_is_valid(small_universe):
    with pytest.raises(ValueError, match="expected about 100"):
        universe_service.refresh(fetch=lambda url: SMALL)                # 4 companies: rejected
    assert len(universe_service.load()) == 4
    big = HEADER + "".join(f"Co {i} Ltd.,Power,CO{i},EQ,INE{i}\n" for i in range(100))
    out = universe_service.refresh(fetch=lambda url: big)
    assert out["count"] == 100 and "CO0.NS" in out["added"] and "ALPHA.NS" in out["removed"]
    assert len(universe_service.load()) == 100


# ------------------------------------------------------------------ switches
def test_strategies_start_off_and_switch_per_company(client, small_universe):
    u = client.get("/api/universe").json()
    assert len(u["companies"]) == 4 and all(c["active"] == [] for c in u["companies"])
    on = switch(client, ["ALPHA.NS"], ["sma_crossover", "rsi_reversion"])
    assert on["ALPHA.NS"] == ["sma_crossover", "rsi_reversion"] and on["BETA.NS"] == []
    on = switch(client, ["ALPHA.NS"], ["rsi_reversion"], active=False)
    assert on["ALPHA.NS"] == ["sma_crossover"]
    on = switch(client, "all", ["cdl_hammer", "sma_crossover"], exclusive=True)      # "apply to all"
    assert all(v == ["sma_crossover", "cdl_hammer"] for v in on.values())
    on = switch(client, ["GAMMA.NS"], [], exclusive=True)                             # clear one company
    assert on["GAMMA.NS"] == [] and on["BETA.NS"] == ["sma_crossover", "cdl_hammer"]
    assert client.put("/api/universe/activation", json={"symbols": ["NOPE.NS"], "presets": ["sma_crossover"]}).status_code == 422
    assert client.put("/api/universe/activation", json={"symbols": ["ALPHA.NS"], "presets": ["nope"]}).status_code == 422


def test_a_run_needs_at_least_one_active_strategy(client, small_universe):
    r = client.post("/api/universe/runs", json=run_body())
    assert r.status_code == 422 and "No company has a strategy" in r.json()["detail"]


# ------------------------------------------------------------------ the run
def test_runs_only_each_companys_active_strategies(client, small_universe):
    switch(client, ["ALPHA.NS"], ["sma_crossover", "rsi_reversion"])
    switch(client, ["BETA.NS"], ["cdl_hammer"])
    switch(client, ["M&M.NS"], ["sma_crossover"])
    before = database.activation_all()
    rid = client.post("/api/universe/runs", json=run_body()).json()["id"]
    s = wait_run(client, rid)
    assert s["status"] == "done" and s["percent"] == 100
    t = s["totals"]
    assert (t["companies"], t["no_active"], t["active_configs"], t["done"], t["failed"], t["companies_completed"]) == (4, 1, 4, 4, 0, 4)
    by = {c["symbol"]: c for c in s["companies"]}
    assert by["GAMMA.NS"]["status"] == "no_active" and by["ALPHA.NS"]["done"] == 2 and by["BETA.NS"]["done"] == 1
    items = database.urun_items(rid)
    assert {(i["symbol"], i["preset"]) for i in items} == {("ALPHA.NS", "sma_crossover"), ("ALPHA.NS", "rsi_reversion"), ("BETA.NS", "cdl_hammer"), ("M&M.NS", "sma_crossover")}
    for i in items:                                 # every company x strategy is its own ordinary saved backtest
        assert i["active_at_run"] and i["windows"]["full"]["start"] == "2019-01-01"
        res = client.get(f"/api/backtests/{i['backtest_id']}/results").json()
        assert res["strategy"]["instrument"] == i["symbol"] and res["strategy"]["preset"] == i["preset"]
        assert res["strategy"]["initial_capital"] == 100000 and res["strategy"]["costs"]["commission_rate"] == 0.001
    assert database.activation_all() == before      # the run never changes the switches


def test_failures_are_isolated_per_strategy_and_per_company(client, small_universe, tmp_path, monkeypatch):
    """CSV prices exist for ALPHA and BETA only, so GAMMA fails as a company; one strategy is forced to fail; one needs a missing benchmark."""
    monkeypatch.setattr(data_provider, "MANUAL_DIR", tmp_path / "csv")
    monkeypatch.setattr(data_provider, "CACHE_DIR", tmp_path / "cache")
    (tmp_path / "csv").mkdir(); (tmp_path / "cache").mkdir()
    idx = pd.bdate_range("2016-01-01", "2022-12-31")
    rng = np.random.default_rng(1)
    for sym in ("ALPHA.NS", "BETA.NS"):
        close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, len(idx))))
        pd.DataFrame({"Date": idx, "Open": close, "High": close * 1.01, "Low": close * 0.99, "Close": close, "Volume": 1e5}).to_csv(tmp_path / "csv" / f"{sym}.csv", index=False)
    real = universe_batch.execute_backtest

    def flaky(req, *a, **k):
        if req["strategy"]["preset"] == "rsi_reversion":
            raise BacktestError("Forced failure for the test.")
        return real(req, *a, **k)
    monkeypatch.setattr(universe_batch, "execute_backtest", flaky)
    switch(client, "all", ["sma_crossover", "rsi_reversion", "relative_strength"])
    s = wait_run(client, client.post("/api/universe/runs", json=run_body(provider="csv", benchmark=None)).json()["id"])
    assert s["status"] == "done"
    by = {c["symbol"]: c for c in s["companies"]}
    assert by["ALPHA.NS"]["status"] == "partial" and (by["ALPHA.NS"]["done"], by["ALPHA.NS"]["failed"], by["ALPHA.NS"]["skipped"]) == (1, 1, 1)
    assert by["GAMMA.NS"]["status"] == "failed" and "Price data could not be loaded" in by["GAMMA.NS"]["error"]
    items = {(i["symbol"], i["preset"]): i for i in database.urun_items(s["id"])}
    assert items[("ALPHA.NS", "rsi_reversion")]["error"] == "Forced failure for the test."
    assert items[("BETA.NS", "relative_strength")]["status"] == "skipped" and "benchmark" in items[("BETA.NS", "relative_strength")]["error"]
    # done: sma on ALPHA and BETA. failed: the forced rsi on ALPHA and BETA, plus all 3 of GAMMA and of M&M (no prices). skipped: relative_strength on ALPHA, BETA.
    assert (s["totals"]["done"], s["totals"]["failed"], s["totals"]["skipped"]) == (2, 8, 2)
    assert by["M&M.NS"]["status"] == "failed" and by["BETA.NS"]["status"] == "partial"
    assert s["retryable"] and not s["resumable"]


def test_stop_and_resume_never_repeats_finished_backtests(client, small_universe, monkeypatch):
    switch(client, "all", ["sma_crossover", "ema_crossover"])
    real, calls, state = universe_batch.execute_backtest, [], {}

    def counting(req, *a, **k):
        calls.append((req["strategy"]["instrument"], req["strategy"]["preset"]))
        out = real(req, *a, **k)
        if len(calls) == 3 and state.get("rid"):
            universe_batch.stop(state["rid"])          # stop part-way through the second company
        return out
    monkeypatch.setattr(universe_batch, "execute_backtest", counting)
    universe_batch._executor.submit(time.sleep, 0.5)     # hold the worker so the id is known before the run starts
    rid = client.post("/api/universe/runs", json=run_body()).json()["id"]
    state["rid"] = rid
    s = wait_run(client, rid)
    assert s["status"] == "stopped" and s["resumable"] and s["totals"]["done"] == 3 and s["totals"]["pending"] == 5
    done_ids = {(i["symbol"], i["preset"]): i["backtest_id"] for i in database.urun_items(rid) if i["status"] == "done"}
    assert client.post(f"/api/universe/runs/{rid}/resume").json()["pending"] == 5
    s = wait_run(client, rid)
    assert s["status"] == "done" and s["totals"]["done"] == 8
    assert len(calls) == 8 and len(set(calls)) == 8                     # each company x strategy ran exactly once
    after = {(i["symbol"], i["preset"]): i["backtest_id"] for i in database.urun_items(rid)}
    assert all(after[k] == v for k, v in done_ids.items())
    assert client.post(f"/api/universe/runs/{rid}/resume").status_code == 422       # nothing left


def test_a_run_cut_off_by_a_restart_shows_interrupted_and_resumes(client, small_universe):
    switch(client, ["ALPHA.NS", "BETA.NS"], ["sma_crossover"])
    rid = client.post("/api/universe/runs", json=run_body()).json()["id"]
    wait_run(client, rid)
    database.urun_update(rid, status="running")                           # as left behind by a crash mid-run
    database.urun_item_update(rid, "BETA.NS", "sma_crossover", status="running", backtest_id=None, windows_json=None)
    s = client.get(f"/api/universe/runs/{rid}").json()
    assert s["status"] == "interrupted" and s["resumable"]
    # companies are processed in list order: GAMMA and M&M (nothing ON) come after the unfinished BETA, so they are not counted yet
    assert [c["status"] for c in s["companies"]] == ["done", "pending", "pending", "pending"]
    assert (s["totals"]["companies_completed"], s["totals"]["no_active"]) == (1, 0)
    assert client.get("/api/universe/runs").json()[0]["status"] == "interrupted"
    assert client.post(f"/api/universe/runs/{rid}/resume").json()["pending"] == 1
    s = wait_run(client, rid)
    assert s["status"] == "done" and s["totals"]["done"] == 2
    assert [c["status"] for c in s["companies"]] == ["done", "done", "no_active", "no_active"] and s["totals"]["companies_completed"] == 4


# ------------------------------------------------------------------ results, rankings, filters, export
@pytest.fixture
def finished(client, small_universe):
    switch(client, ["ALPHA.NS", "BETA.NS", "M&M.NS"], ["sma_crossover", "rsi_reversion", "donchian_breakout"])
    return client, wait_run(client, client.post("/api/universe/runs", json=run_body()).json()["id"])["id"]


def test_summary_rankings_and_filters(finished):
    client, rid = finished
    r = client.get(f"/api/universe/runs/{rid}/results").json()
    assert r["totals"]["done"] == 9 and r["totals"]["no_active"] == 1 and len(r["rows"]) == 10
    assert any(x["status"] == "no_active" and x["symbol"] == "GAMMA.NS" for x in r["rows"])
    cagr = [x["cagr_pct"] for x in r["rankings"]["cagr"]]
    assert cagr == sorted(cagr, reverse=True)
    dd = [abs(x["max_drawdown_pct"]) for x in r["rankings"]["max_drawdown"]]
    assert dd == sorted(dd)
    assert {s["preset"] for s in r["strategy_comparison"]} == {"sma_crossover", "rsi_reversion", "donchian_breakout"}
    if r["best_strategy"]:
        assert r["best_strategy"]["preset"] == r["strategy_comparison"][0]["preset"]
    for row in r["rows"]:
        if row["status"] == "done":
            assert {"total_return_pct", "cagr_pct", "win_rate_pct", "n_trades", "max_drawdown_pct", "sharpe", "profit_factor", "avg_win_inr", "avg_loss_inr", "start", "end"} <= set(row)
    f = client.get(f"/api/universe/runs/{rid}/results?strategy=rsi_reversion&company=alpha").json()
    assert [(x["symbol"], x["preset"]) for x in f["rows"]] == [("ALPHA.NS", "rsi_reversion")] and f["totals"]["done"] == 9
    assert [x["symbol"] for x in client.get(f"/api/universe/runs/{rid}/results?status=no_active").json()["rows"]] == ["GAMMA.NS"]
    lo = client.get(f"/api/universe/runs/{rid}/results?min_cagr=0").json()["rows"]
    assert all(x["cagr_pct"] >= 0 for x in lo)
    assert all(abs(x["max_drawdown_pct"]) <= 15 for x in client.get(f"/api/universe/runs/{rid}/results?max_drawdown=15").json()["rows"])
    assert client.get(f"/api/universe/runs/{rid}/results?min_sharpe=abc").status_code == 422


def test_export_csv_and_excel(finished):
    client, rid = finished
    r = client.get(f"/api/universe/runs/{rid}/export?format=csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    df = pd.read_csv(io.BytesIO(r.content))
    assert len(df) == 10 and {"Company", "Strategy", "CAGR %", "Sharpe", "Profit factor", "Max drawdown %", "Avg profit per winning trade (INR)"} <= set(df.columns)
    assert "No Active Strategies" in set(df["Status"])
    assert len(pd.read_csv(io.BytesIO(client.get(f"/api/universe/runs/{rid}/export?format=csv&strategy=sma_crossover").content))) == 3
    x = client.get(f"/api/universe/runs/{rid}/export?format=xlsx")
    assert x.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Results", "Strategy comparison", "Rankings", "Not run", "Run settings"]
    assert wb["Results"].max_row == 11
    assert client.get(f"/api/universe/runs/{rid}/export?format=pdf").status_code == 422


def test_clearing_saved_research_removes_runs_but_keeps_switches(finished):
    client, rid = finished
    client.delete("/api/backtests")
    assert client.get(f"/api/universe/runs/{rid}").status_code == 404
    assert database.activation_all()["ALPHA.NS"] == ["donchian_breakout", "rsi_reversion", "sma_crossover"]
