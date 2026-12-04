"""Pure functions behind the SignalOS MCP server (network-free, unit-tested).

Each function is exposed 1:1 as an MCP tool by scripts/signalos_mcp.py, so any
agent runtime that speaks MCP (local Claude Code, Claude Desktop, the Agent
SDK) can "talk to SignalOS": run the screen, read ranked signals, pull sized
proposals with thesis + invalidation, check book risk, and backtest.

Everything here is read/compute only. Nothing places orders.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from signalos.config import DEFAULT_CONFIG
from signalos.data_sources.fundamentals import load_fundamentals
from signalos.data_sources.expert_data import load_expert_signals
from signalos.pipeline_screen import run_full_screen
from signalos.reporting import screen_overview, book_summary, proposal_cards
from signalos.backtest.options_pnl import (
    backtest_option_pnl, compare_strategies, BacktestConfig,
)

ROOT = Path(__file__).resolve().parents[2]        # signalos_convergence_engine/
OUT = ROOT / "outputs"
DEMO = ROOT / "data" / "demo"
LIVE = ROOT / "data" / "live"


def _signals_path() -> Path:
    return OUT / "screen_signals.csv"


def _load_signals() -> pd.DataFrame:
    p = _signals_path()
    if not p.exists():
        raise FileNotFoundError("No screen output yet - call run_screen first.")
    return pd.read_csv(p)


def _records(df: pd.DataFrame, n: int | None = None) -> list[dict]:
    d = df if n is None else df.head(n)
    return json.loads(d.to_json(orient="records"))   # NaN -> null


def _sector_map() -> pd.DataFrame | None:
    up = ROOT / "config" / "universe.csv"
    if not up.exists():
        return None
    s = pd.read_csv(up).rename(columns=str.lower)
    s["ticker"] = s["ticker"].astype(str).str.upper()
    return s


def run_screen(mode: str = "demo") -> dict:
    """Run the full Capital-Compounder screen and write outputs/screen_signals.csv.

    mode="demo": synthetic data (offline; validates machinery only).
    mode="live": uses data/live/*.csv produced by scripts/run_live.py.
    Returns counts by decision/screen plus the top-10 ranked rows.
    """
    mode = (mode or "demo").lower()
    if mode == "demo":
        if not (DEMO / "stock_daily.csv").exists():
            from signalos.data_sources.demo import write_demo_data
            from signalos.data_sources.fundamentals import write_demo_fundamentals
            from signalos.data_sources.expert_data import write_demo_expert
            write_demo_data(DEMO); write_demo_fundamentals(DEMO); write_demo_expert(DEMO)
        stock = pd.read_csv(DEMO / "stock_daily.csv")
        chain = pd.read_csv(DEMO / "option_chain_latest.csv")
        fund = load_fundamentals("csv", csv_path=DEMO / "fundamentals.csv")
        ep = DEMO / "expert_inputs.csv"
        expert = load_expert_signals("csv", csv_path=ep) if ep.exists() else None
    elif mode == "live":
        sp, cp = LIVE / "stock_daily.csv", LIVE / "option_chain_latest.csv"
        if not (sp.exists() and cp.exists()):
            raise FileNotFoundError(
                "No live data in data/live/. Run scripts/run_live.py (needs TRADIER_TOKEN) first.")
        stock, chain = pd.read_csv(sp), pd.read_csv(cp)
        fp = LIVE / "fundamentals.csv"
        fund = load_fundamentals("csv", csv_path=fp) if fp.exists() else None
        expert = None
    else:
        raise ValueError("mode must be 'demo' or 'live'")

    sig = run_full_screen(stock, chain, fundamentals=fund,
                          sector_map=_sector_map(), expert_inputs=expert)
    OUT.mkdir(exist_ok=True)
    sig.to_csv(_signals_path(), index=False)

    screens = {}
    if "screen" in sig.columns:
        screens = sig[sig["screen"].astype(str) != ""]["screen"].value_counts().to_dict()
    return {
        "mode": mode,
        "rows": int(len(sig)),
        "tickers": int(sig["ticker"].nunique()),
        "decisions": {k: int(v) for k, v in sig["decision"].value_counts().items()},
        "screens": {k: int(v) for k, v in screens.items()},
        "top": _records(screen_overview(sig, 10)),
        "note": ("synthetic demo data - validates machinery, not edge"
                 if mode == "demo" else "live market data"),
    }


def get_signals(top: int = 20, screen: str = "", decision: str = "",
                ticker: str = "") -> list[dict]:
    """Ranked screen rows. Filter by screen (e.g. COMPOUNDER_BREAKOUT),
    decision (A+ setup / Tradable / Watchlist / Reject) and/or ticker."""
    s = _load_signals()
    if screen:
        s = s[s["screen"].astype(str).str.upper() == screen.upper()]
    if decision:
        s = s[s["decision"].astype(str).str.lower() == decision.lower()]
    if ticker:
        s = s[s["ticker"].astype(str).str.upper() == ticker.upper()]
    return _records(screen_overview(s, top))


def get_watchlist(top: int = 20) -> list[dict]:
    """Names that screened but are not yet tradable, with the reject reason
    (e.g. 'Money flow does not confirm direction'). Re-check these first."""
    s = _load_signals()
    w = s[s["decision"].eq("Watchlist")].drop_duplicates("ticker")
    cols = [c for c in ["ticker", "bias", "screen", "convergence_score", "capital_verdict",
                        "power_gauge_rating", "reject_reason"] if c in w.columns]
    return _records(w[cols], top)


def get_proposals(limit: int = 20) -> list[dict]:
    """Risk-engine-sized trade proposals (contracts, dollar risk, structure,
    strike/expiration) with a plain-English thesis and invalidation.
    Propose-only: nothing here places an order."""
    return proposal_cards(_load_signals(), DEFAULT_CONFIG, limit)


def get_book_risk() -> dict:
    """Book-level risk if all sized proposals were taken: positions, open risk,
    heat %, and net Delta/Gamma/Theta/Vega."""
    return book_summary(_load_signals(), DEFAULT_CONFIG)


def run_backtest(mode: str = "demo", horizon_days: int = 20, iv_shock: float = 0.0) -> dict:
    """Options P&L backtest on the current signals plus the strategy A/B
    (Flow-only vs Convergence vs Convergence+Fundamental). iv_shock e.g. -0.15
    stresses an IV crush. Model backtest, not a historical-chain replay."""
    s = _load_signals()
    base = LIVE if (mode or "demo").lower() == "live" else DEMO
    stock = pd.read_csv(base / "stock_daily.csv")
    cfg = BacktestConfig(horizon_days=horizon_days, iv_shock=iv_shock)
    tradable = s[s["decision"].isin(["A+ setup", "Tradable"])]
    _, summ = backtest_option_pnl(tradable, stock, cfg)
    comp = compare_strategies(s, stock, cfg)
    return {
        "summary": _records(summ)[0] if len(summ) else {},
        "strategy_ab": _records(comp),
        "caveat": "Black-Scholes repricing along the realized path; demo data is synthetic.",
    }


def check_credentials() -> dict:
    """Which broker/data credentials are present in the environment (presence
    only, no network). Run scripts/check_setup.py to validate them live."""
    keys = ["TRADIER_TOKEN", "TRADIER_ACCOUNT_ID", "TRADIER_ENV",
            "EDGAR_USER_AGENT", "DATABENTO_API_KEY"]
    return {**{k: bool(os.getenv(k)) for k in keys},
            "note": "presence only; scripts/check_setup.py validates against the APIs"}


TOOLS = [run_screen, get_signals, get_watchlist, get_proposals,
         get_book_risk, run_backtest, check_credentials]
