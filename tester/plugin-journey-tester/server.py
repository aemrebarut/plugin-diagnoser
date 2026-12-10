# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==2.3.0"]
# ///
"""Local plugin tools. The browser service outlives each MCP client connection."""

import argparse
import json
import os
import re
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("plugin-journey-tester", version="0.1.0")


def service(path, method="GET", body=None):
    url = os.environ.get("PD_TESTER_URL", "http://127.0.0.1:8878").rstrip("/") + path
    req = Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=55) as response:
            return json.load(response)
    except HTTPError as exc:
        raise ValueError(
            f"Tester HTTP {exc.code}: {exc.read(350).decode(errors='replace')}"
        ) from exc
    except URLError as exc:
        raise ValueError(
            "Cannot reach the local tester service. Check PD_TESTER_URL and service startup."
        ) from exc


def path_for(run_id):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", run_id):
        raise ValueError("Invalid run ID")
    return "/runs/" + run_id


@mcp.tool()
def create_run(request: str, scenario: str = "tasting-loops") -> dict:
    """Create a disposable browser run for a locally configured scenario (tasting-loops, handoff, or a creator plan). Return its live watch link, checks, and customer instructions."""
    return service("/runs", "POST", {"request": request, "scenario": scenario})


@mcp.tool()
def drive_run(
    run_id: str, driver: Literal["gpt-computer-use", "playwright"] = "gpt-computer-use"
) -> dict:
    """Start the customer driver on this exact browser. Use Playwright input only when explicitly requested as a fallback. Poll run_results for evidence."""
    return service(path_for(run_id) + "/drive", "POST", {"driver": driver})


@mcp.tool()
def run_results(run_id: str) -> dict:
    """Read status, actual driver attribution, ordered checks, timeline and screenshots."""
    return service(path_for(run_id))


@mcp.tool()
def close_run(run_id: str) -> dict:
    """Release the finished browser and host connection. The local evidence directory remains available."""
    return service(path_for(run_id), "DELETE")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--http-port",
        type=int,
        help="Serve loopback streamable HTTP MCP instead of stdio",
    )
    args = p.parse_args()
    if args.http_port:
        mcp.run(transport="streamable-http", host="127.0.0.1", port=args.http_port)
    else:
        mcp.run()
