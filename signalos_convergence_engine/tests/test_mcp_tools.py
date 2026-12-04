"""Tests for the SignalOS MCP tool layer and server registration."""
import asyncio
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from signalos import mcp_tools as T

EXPECTED = {"run_screen", "get_signals", "get_watchlist", "get_proposals",
            "get_book_risk", "run_backtest", "check_credentials"}


@pytest.fixture(scope="module", autouse=True)
def _screen_once():
    T.run_screen("demo")


def test_run_screen_demo_shape():
    out = T.run_screen("demo")
    assert out["mode"] == "demo" and out["rows"] > 0 and out["tickers"] > 0
    assert "Tradable" in out["decisions"] or "A+ setup" in out["decisions"]
    assert out["top"] and "ticker" in out["top"][0]


def test_run_screen_rejects_bad_mode():
    with pytest.raises(ValueError):
        T.run_screen("paper")


def test_get_signals_filters():
    tradable = T.get_signals(decision="Tradable", top=50)
    assert tradable and all(r["decision"] == "Tradable" for r in tradable)
    comp = T.get_signals(screen="COMPOUNDER_BREAKOUT", top=50)
    assert all(r["screen"] == "COMPOUNDER_BREAKOUT" for r in comp)
    one = T.get_signals(ticker="pltr", top=5)
    assert all(r["ticker"] == "PLTR" for r in one)


def test_watchlist_has_reject_reason():
    w = T.get_watchlist()
    assert w and "reject_reason" in w[0]


def test_proposals_sized_with_narrative():
    p = T.get_proposals()
    assert p and all(x["contracts"] > 0 and x["thesis"] and x["invalidation"] for x in p)


def test_book_risk_keys():
    b = T.get_book_risk()
    assert {"positions", "open_risk", "heat_pct", "net_vega"} <= set(b)


def test_backtest_returns_ab():
    r = T.run_backtest("demo")
    assert {"Flow-only", "Convergence>=70", "Convergence+Fundamental"} == {
        x["strategy"] for x in r["strategy_ab"]}


def test_check_credentials_presence_only(monkeypatch):
    monkeypatch.delenv("TRADIER_TOKEN", raising=False)
    assert T.check_credentials()["TRADIER_TOKEN"] is False


def test_server_registers_all_tools():
    pytest.importorskip("mcp")
    g = runpy.run_path(str(ROOT / "scripts" / "signalos_mcp.py"), run_name="not_main")
    names = {t.name for t in asyncio.run(g["server"].list_tools())}
    assert names == EXPECTED
