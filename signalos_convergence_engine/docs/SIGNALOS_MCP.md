# SignalOS MCP server - talk to SignalOS from any agent

SignalOS is this repo; there is no separate hosted "SignalOS tool". The
`scripts/signalos_mcp.py` server exposes the engine over MCP so any
MCP-capable runtime (local Claude Code, Claude Desktop, the Agent SDK, Cursor)
can call it directly instead of reading CSVs.

## Register (local Claude Code, stdio - no network, no auth)
```bash
claude mcp add signalos -- python3 /ABS/PATH/signalos_convergence_engine/scripts/signalos_mcp.py
/mcp        # should show signalos: connected
```

## Tools
| Tool | What it returns |
|---|---|
| `run_screen(mode)` | runs the full screen (`demo` or `live`), writes `outputs/screen_signals.csv`, returns counts + top-10 |
| `get_signals(top, screen, decision, ticker)` | ranked rows, filterable |
| `get_watchlist(top)` | near-miss names with the reject reason |
| `get_proposals(limit)` | risk-engine-sized proposals with thesis + invalidation (propose-only) |
| `get_book_risk()` | positions, open risk, heat %, net Greeks |
| `run_backtest(mode, horizon_days, iv_shock)` | options P&L summary + strategy A/B |
| `check_credentials()` | which broker/data env vars are present (no network) |

All tools are read/compute only. **Nothing here places an order.**

## The tool-native execution loop
With `signalos` **and** a broker MCP connected in the same local session:

> "Call signalos.run_screen('live'), then signalos.get_proposals(). For each
> Bullish proposal, review it with the broker and show me before placing."

That is Model A from `EXECUTION_RUNBOOK.md`, but Claude reads the engine
through tools rather than files. Robinhood's MCP is equities-only in beta, so
route options proposals to Tradier (`TradierBroker`) and equity expressions to
Robinhood.

## Dashboard sync
The Streamlit dashboard (`app/screen_dashboard.py`) reads the same
`outputs/screen_signals.csv` the MCP server writes, so a `run_screen` call
refreshes what the dashboard shows. No separate sync step.

## Notes
- Works with mcp 1.x (FastMCP) and 2.x (MCPServer).
- `mode="live"` needs `data/live/*.csv` from `scripts/run_live.py` (Tradier token).
- Demo output is synthetic: it validates the machinery, not the edge.
