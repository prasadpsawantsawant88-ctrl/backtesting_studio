"""Top 100 run: scan for buy signals, backtest only the active strategies, per-company errors, resume, results, export."""
import io
import time

import pytest
from openpyxl import load_workbook

from backend import data_provider, database, universe_run_service as U, universe_service
from tests.test_service_api import client  # noqa: F401  (gives every test its own empty database)


def synth(sym, start, end, interval, provider, adjusted, refresh):
    if sym == "BAD.NS":
        raise data_provider.DataError("No data for BAD.NS")
    return data_provider.load_history(sym, "2019-01-01", "2024-12-31", interval, "synthetic_demo", True, False)


@pytest.fixture
def universe(monkeypatch):
    comps = [{"rank": i + 1, "symbol": s, "name": n, "sector": "Test", "market_cap": 1e12 - i} for i, (s, n) in enumerate([("AAA.NS", "Alpha Ltd"), ("BAD.NS", "Broken Ltd"), ("CCC.NS", "Gamma Ltd")])]
    monkeypatch.setattr(universe_service, "top100", lambda refresh=False: {"as_of": "2026-11-21", "source": "test", "count": 3, "companies": comps, "warning": None})
    monkeypatch.setattr(U, "load_history", synth)
    monkeypatch.setattr("backend.backtest_service.load_history", lambda sym, s, e, i, p, a, r: synth(sym, s, e, i, "yfinance", a, r))
    return comps


def wait(rid, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = U.get(rid)
        if r["status"] not in ("queued", "running"):
            return r
        time.sleep(0.3)
    raise AssertionError("run did not finish")


ALWAYS = {"name": "Always buys", "mode": "long_only", "entry_rules": {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "gt", "right": {"value": 0}}]}, "exit_rules": {"logic": "OR", "conditions": []},
          "risk": {"stop_loss_pct": 5, "take_profit_pct": 10}}
NEVER = {**ALWAYS, "name": "Never buys", "entry_rules": {"logic": "AND", "conditions": [{"left": {"ind": "close"}, "operator": "lt", "right": {"value": 0}}]}}


def body(**kw):
    return {"base": {"timeframe": "1d"}, "data": {"start": "2020-01-01", "provider": "yfinance"}, "evaluation": {"mode": "single"}, "pool": {"presets": False, "saved": True}, **kw}


def test_only_active_strategies_run_and_failures_do_not_stop_the_batch(client, universe):
    database.save_strategy("Always buys", ALWAYS)
    database.save_strategy("Never buys", NEVER)
    rid = U.start(body())
    r = wait(rid)
    assert r["status"] == "done"
    by = {c["symbol"]: c for c in r["companies"]}
    assert by["BAD.NS"]["status"] == "failed" and "No data" in by["BAD.NS"]["error"]
    for sym in ("AAA.NS", "CCC.NS"):
        c = by[sym]
        assert c["status"] == "done" and [s["name"] for s in c["strategies"]] == ["Always buys v1"]        # 'Never buys' was not backtested
        s = c["strategies"][0]
        assert s["status"] == "done" and s["id"] and s["activation"].startswith("ACTIVE") and "full" in s["windows"]
        assert database.get_backtest(s["id"])["status"] == "done"
    assert r["counts"]["companies_total"] == 3 and r["counts"]["companies_done"] == 3 and r["counts"]["companies_failed"] == 1
    assert r["counts"]["backtests_ok"] == 2 and r["counts"]["active_found"] == 2
    res = U.result_rows(r)
    assert all(row["active_since"] and row["limited_history"] for row in res)
    assert len(res) == 2 and res[0]["company"] == "Alpha Ltd" and res[0]["cagr_pct"] is not None and res[0]["start"] == "2020-01-01"


def test_no_active_strategies_and_resume(client, universe):
    database.save_strategy("Only never", NEVER)
    rid = U.start(body(pool={"presets": False, "saved": True}))
    r = wait(rid)
    by = {c["symbol"]: c["status"] for c in r["companies"]}
    assert by == {"AAA.NS": "no_active", "BAD.NS": "failed", "CCC.NS": "no_active"}       # nothing has a buy signal: "No Active Strategies"
    assert r["counts"]["companies_no_active"] == 2 and r["counts"]["backtests_ok"] == 0
    with pytest.raises(ValueError):
        U.resume(rid)                                   # a finished run cannot be resumed unless retrying failures
    U.resume(rid, retry_failed=True)
    r2 = wait(rid)
    assert r2["status"] == "done"
    assert {c["symbol"]: c["status"] for c in r2["companies"]}["BAD.NS"] == "failed"


def test_cancel_then_resume_skips_completed_work(client, universe):
    database.save_strategy("Always buys", ALWAYS)
    rid = U.start(body())
    U.cancel(rid)
    r = wait(rid)
    assert r["status"] in ("cancelled", "done")
    if r["status"] == "cancelled":
        U.resume(rid)
        assert wait(rid)["status"] == "done"


def test_synthetic_provider_and_bad_timeframe_refused(client, universe):
    with pytest.raises(ValueError):
        U.start(body(data={"start": "2020-01-01", "provider": "synthetic_demo"}))
    with pytest.raises(ValueError):
        U.start(body(base={"timeframe": "5m"}))


def test_results_summary_and_export(client, universe):
    database.save_strategy("Always buys", ALWAYS)
    rid = U.start(body())
    wait(rid)
    out = client.get(f"/api/universe/runs/{rid}/results?min_trades=0").json()
    assert out["rows"] and out["summary"]["counts"]["backtests_ok"] >= 2
    assert out["summary"]["strategy_comparison"][0]["strategy"] == "Always buys v1"
    assert out["summary"]["failed_companies"][0]["company"] == "Broken Ltd"
    x = client.get(f"/api/universe/runs/{rid}/export?format=xlsx")
    wb = load_workbook(io.BytesIO(x.content))
    assert {"Totals", "Results", "Strategy comparison", "Companies"} <= set(wb.sheetnames)
    assert b"Company" in client.get(f"/api/universe/runs/{rid}/export?format=csv").content[:400]
    assert client.get("/api/universe/runs/nope").status_code == 404
    assert client.get("/api/universe/top100").json()["count"] >= 1
    assert any(r["id"] == rid for r in client.get("/api/universe/runs").json())


def test_presets_are_filtered_by_todays_buy_signal(client, universe):
    from backend.backtest_engine import clean_bt_ohlc
    from backend.signal_service import scan_rows
    from backend.strategy_presets import build_preset
    from backend.strategy_schema import validate_strategy
    ids = ["sma_crossover", "rsi_reversion", "cdl_hammer", "bollinger_reversion", "ema_crossover", "supertrend_follow", "macd_crossover", "donchian_breakout"]
    ids = [i for i in ids if i in __import__("backend.strategy_presets", fromlist=["PRESET_MAP"]).PRESET_MAP]
    rid = U.start(body(pool={"presets": True, "saved": False, "preset_ids": ids}, max_companies=1))
    r = wait(rid)
    c = r["companies"][0]
    # recompute independently what should be active on the last bar and compare
    raw, _ = synth("AAA.NS", None, None, "1d", "yfinance", True, False)
    hist = clean_bt_ohlc(raw)
    ents = []
    for i, pid in enumerate(ids):
        s = build_preset(pid, {}, {}); s["instrument"] = "AAA.NS"
        ents.append({"name": s["name"], "section": "x", "id": i, "strategy": validate_strategy(s, benchmark_available=False)["strategy"]})
    expect = sorted(x["name"] for x in scan_rows(hist, None, ents) if x["signal"] == "long")
    assert sorted(s["name"] for s in c["strategies"]) == expect
    assert c["scan"]["checked"] == len(ids) and c["scan"]["active"] == len(expect)
    assert (c["status"] == "no_active") == (not expect)
    assert all(s["status"] == "done" for s in c["strategies"])


def test_resume_after_interruption_repeats_only_unfinished_work(client, universe):
    database.save_strategy("Always buys", ALWAYS)
    rid = U.start(body())
    r = wait(rid)
    done_ids = {c["symbol"]: c["strategies"][0]["id"] for c in r["companies"] if c["strategies"]}
    # pretend the app died while Gamma Ltd's backtest was running: persist that state, forget memory, mark interrupted
    run = U._runs.pop(rid)
    g = next(c for c in run["companies"] if c["symbol"] == "CCC.NS")
    g["status"], g["strategies"][0]["status"], g["strategies"][0]["id"] = "running", "running", None
    run["status"] = "running"
    U._save(run)
    database.interrupt_universe_runs()
    assert database.get_universe_run(rid)["companies"] and U.get(rid)["status"] == "interrupted"
    U.resume(rid)
    r2 = wait(rid)
    by = {c["symbol"]: c for c in r2["companies"]}
    assert by["AAA.NS"]["strategies"][0]["id"] == done_ids["AAA.NS"]            # finished work was not repeated
    assert by["CCC.NS"]["status"] == "done" and by["CCC.NS"]["strategies"][0]["id"]


def test_an_older_universe_runs_table_in_the_user_database_does_not_collide(tmp_path, monkeypatch, universe):
    """A database that already has a differently shaped 'universe_runs' table (from an earlier version) must still work."""
    import sqlite3
    from fastapi.testclient import TestClient
    from backend import job_manager
    path = tmp_path / "old.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    monkeypatch.setattr(job_manager, "OUTPUT_ROOT", tmp_path / "out")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE universe_runs (id TEXT PRIMARY KEY, started_at TEXT, state TEXT)")
    con.execute("INSERT INTO universe_runs VALUES ('old1', 'x', 'done')")
    con.commit(); con.close()
    database.init_db()
    from backend.main import app
    c = TestClient(app)
    assert c.get("/api/universe/runs").status_code == 200
    database.save_strategy("Always buys", ALWAYS)
    rid = c.post("/api/universe/runs", json=body(max_companies=1)).json()["id"]
    assert wait(rid)["status"] == "done"
    assert sqlite3.connect(path).execute("SELECT COUNT(*) FROM universe_runs").fetchone()[0] == 1        # the old table was left alone
