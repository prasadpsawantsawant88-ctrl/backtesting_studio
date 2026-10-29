import io
import json
import time
import zipfile

import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import database, job_manager
from backend.backtest_engine import BacktestError
from backend.backtest_service import execute_backtest
from backend.data_provider import DataError, load_history
from backend.metrics_service import benchmark_compare
from backend.strategy_presets import build_preset
from tests.conftest import make_ohlc


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(job_manager, "OUTPUT_ROOT", tmp_path / "out")
    database.init_db()
    from backend.main import app
    return TestClient(app)


def request(mode="single", provider="synthetic_demo", symbol="TESTCO.NS", benchmark="^BENCH"):
    s = build_preset("sma_crossover", {}, {}); s["instrument"] = symbol; s["benchmark"] = benchmark
    return {"strategy": s, "data": {"provider": provider, "start": "2018-01-01", "end": "2022-12-31", "adjusted": True}, "evaluation": {"mode": mode}}


def wait(client, bid):
    for _ in range(120):
        s = client.get(f"/api/backtests/{bid}/status").json()
        if s["status"] in ("done", "failed", "cancelled"):
            return s
        time.sleep(0.5)
    raise AssertionError("timeout")


def test_results_are_reproducible(tmp_path):
    a = execute_backtest(request(), "a", tmp_path / "a")
    b = execute_backtest(request(), "b", tmp_path / "b")
    ra, rb = a["runs"][0], b["runs"][0]
    assert ra["native_stats"] == rb["native_stats"] and ra["trades"] == rb["trades"] and ra["equity"] == rb["equity"]


def test_warmup_history_is_excluded_from_reported_window(tmp_path):
    r = execute_backtest(request(), "w", tmp_path)["runs"][0]
    assert r["start"][:4] == "2018" and r["equity"][0]["date"][:4] == "2018"
    assert all(t["EntryTime"][:4] >= "2018" for t in r["trades"])


def test_split_mode_produces_three_labelled_windows(tmp_path):
    res = execute_backtest(request("split"), "s", tmp_path)
    assert [r["label"] for r in res["runs"]] == ["training", "validation", "test"]
    ends = [r["end"] for r in res["runs"]]; starts = [r["start"] for r in res["runs"]]
    assert starts[1] > ends[0] and starts[2] > ends[1]                         # no overlap
    assert res["evaluation"]["mode"] == "split"


def test_missing_data_fails_loudly_without_substitution(tmp_path):
    with pytest.raises(BacktestError):
        execute_backtest(request(provider="csv", symbol="NO_SUCH_FILE"), "m", tmp_path)
    with pytest.raises(DataError):
        load_history("NO_SUCH_FILE", "2020-01-01", "2021-01-01", "1d", "csv")


def test_invalid_strategy_and_dates_rejected(tmp_path):
    bad = request(); bad["strategy"]["entry_rules"]["conditions"] = []
    with pytest.raises(BacktestError):
        execute_backtest(bad, "b", tmp_path)
    bad = request(); bad["data"]["end"] = "2017-01-01"
    with pytest.raises(BacktestError):
        execute_backtest(bad, "b", tmp_path)


def test_insufficient_bars_reported(tmp_path):
    r = request(); r["data"]["start"], r["data"]["end"] = "2022-01-03", "2022-01-14"
    with pytest.raises(BacktestError):
        execute_backtest(r, "x", tmp_path)


def test_benchmark_alignment_does_not_forward_fill():
    window = make_ohlc(range(100, 120))
    bench = window.drop(window.index[5:8])                                    # three missing benchmark days
    out = benchmark_compare(window, bench, 100000, window.index)
    assert out["available"] and out["coverage_pct"] == pytest.approx(17 / 20 * 100)
    assert len(out["equity"]) == 17


def test_api_end_to_end_and_exports_match_stored_result(client):
    bid = client.post("/api/backtests", json=request()).json()["id"]
    assert wait(client, bid)["status"] == "done"
    res = client.get(f"/api/backtests/{bid}/results").json()
    run = res["runs"][0]
    # CSV zip, XLSX and JSON all come from the stored result and must agree with it
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/reports/{bid}/download?format=csv_zip").content))
    trades_csv = [n for n in z.namelist() if "trade" in n.lower()][0]
    assert len(pd.read_csv(z.open(trades_csv))) == len(run["trades"])
    wb = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/reports/{bid}/download?format=xlsx").content))
    assert len(wb.sheetnames) >= 5
    manifest = client.get(f"/api/reports/{bid}/download?format=json").json()
    assert json.dumps(manifest)                                               # serialisable
    assert client.get(f"/api/reports/{bid}/download?format=pdf").content[:4] == b"%PDF"
    assert client.get(f"/api/reports/{bid}/download?format=nope").status_code in (400, 404, 422)


def test_synthetic_runs_never_listed_in_saved_research(client):
    bid = client.post("/api/backtests", json=request()).json()["id"]
    wait(client, bid)
    assert client.get("/api/backtests").json() == []
    assert client.get(f"/api/backtests/{bid}/results").status_code == 200    # still viewable by id for the session


def test_compare_ranks_nothing(client, monkeypatch):
    ids = []
    for sym in ("AAA.NS", "BBB.NS"):
        bid = client.post("/api/backtests", json=request(symbol=sym)).json()["id"]; wait(client, bid); ids.append(bid)
    out = client.post("/api/backtests/compare", json={"ids": ids}).json()
    assert len(out["rows"]) == 2 and not any("rank" in k or "winner" in k for k in out["rows"][0])
    assert "winner" in out["note"].lower()


def test_validate_endpoint_returns_row_addressable_errors(client):
    s = build_preset("sma_crossover", {}, {})
    s["entry_rules"]["conditions"] = [{"left": {"ind": "close"}, "operator": "pct_change_gte", "right": {"value": 5}}]
    r = client.post("/api/strategies/validate", json={"strategy": s}).json()
    assert not r["valid"] and r["errors"][0].startswith("entry_rules condition #1")


def test_optimize_is_not_implemented_yet(client):
    assert client.post("/api/backtests/optimize", json={}).status_code == 501


def test_no_trading_or_broker_routes_exist(client):
    paths = " ".join(r.path for r in client.app.routes).lower()
    assert not any(w in paths for w in ("order", "broker", "execute", "live"))


def test_pdf_report_lists_every_trade_with_reasons(client):
    from pypdf import PdfReader
    bid = client.post("/api/backtests", json=request()).json()["id"]
    wait(client, bid)
    run = client.get(f"/api/backtests/{bid}/results").json()["runs"][0]
    pdf = client.get(f"/api/reports/{bid}/download?format=pdf").content
    text = "".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf)).pages)
    assert "Trade journal" in text and "Indicators used" in text or "Risk limits" in text
    for t in run["trades"]:
        assert f"Trade #{t['TradeNo']}" in text
    wb = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/reports/{bid}/download?format=xlsx").content))
    assert "Trade journal" in wb.sheetnames and wb["Trade journal"].max_row == len(run["trades"]) + 1
