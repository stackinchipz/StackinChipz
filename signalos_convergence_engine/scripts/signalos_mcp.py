"""SignalOS as an MCP server - lets any MCP-capable agent talk to the engine.

Register once in local Claude Code (stdio, no network needed):

    claude mcp add signalos -- python3 /ABS/PATH/signalos_convergence_engine/scripts/signalos_mcp.py

Then in a session with both `signalos` and a broker MCP (robinhood-trading /
Tradier) connected, Claude can read SignalOS proposals and route them to the
broker with you approving each one - the tool-native version of Model A in
docs/EXECUTION_RUNBOOK.md.

Tools: run_screen, get_signals, get_watchlist, get_proposals, get_book_risk,
run_backtest, check_credentials. All read/compute only; none place orders.
Works with mcp 1.x (FastMCP) and 2.x (MCPServer).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from signalos import mcp_tools as T  # noqa: E402

try:                                   # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:                    # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

INSTRUCTIONS = (
    "SignalOS: options-flow + capital-efficiency screen with a risk engine. "
    "Typical flow: run_screen -> get_signals / get_watchlist -> get_proposals "
    "-> get_book_risk -> run_backtest. Proposals are pre-sized and propose-only; "
    "any order must go through a broker MCP with human approval."
)

server = _Server("signalos", instructions=INSTRUCTIONS)
for fn in T.TOOLS:
    server.tool(name=fn.__name__)(fn)

if __name__ == "__main__":
    server.run("stdio")
