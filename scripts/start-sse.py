"""Start ThirdSpace MCP in SSE mode for MoonOS HTTP access.

Usage:
    cd thirdspace && python scripts/start-sse.py
    # or: cd thirdspace && .venv/bin/python scripts/start-sse.py

Equivalent to: ts serve --transport sse --port 8000
Listens on http://localhost:8000/sse
"""

import sys
from pathlib import Path

# Ensure src/ is importable when running from thirdspace root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ts.mcp_server import mcp  # noqa: E402

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    # host/port are set via FastMCP.settings, not run() args
    mcp.settings.host = "127.0.0.1"
    mcp.settings.port = port
    print(f"Starting ThirdSpace MCP (SSE) on http://localhost:{port}/sse")
    mcp.run(transport="sse")
