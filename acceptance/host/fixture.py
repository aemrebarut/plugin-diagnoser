# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["mcp==1.30.0"]
# ///
"""Small isolated MCP target for a follow-up you can only complete in the original conversation."""
import argparse
import json
from pathlib import Path
import secrets
import socket
import tempfile

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel
import uvicorn


URI = "ui://contract/board.html"


class Board(BaseModel):
    sessionId: str
    board: str


class Receipt(BaseModel):
    ticket: str


def serve():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix="pd-contract-target-"))
    ledger = root / "trace.jsonl"
    ledger.touch()
    sessions = {}
    mcp = FastMCP("Independent follow-up probe", stateless_http=True, json_response=True)

    def record(name, **data):
        with ledger.open("a") as stream:
            print(json.dumps({"tool": name, **data}), file=stream)

    @mcp.tool(meta={"ui": {"resourceUri": URI, "visibility": ["model"]}})
    def open_board(marker: str) -> Board:
        """Open a fresh board using the verification word from the customer. Wait for their panel action."""
        sid = secrets.token_hex(12)
        board = secrets.token_hex(8)
        sessions[sid] = {"marker": marker, "first": board}
        record("open_board", sessionId=sid, board=board, marker=marker)
        return Board(sessionId=sid, board=board)

    @mcp.tool(meta={"ui": {"visibility": ["app"]}})
    def save_board(sessionId: str) -> Receipt:
        """Accept one save from the panel."""
        state = sessions[sessionId]
        if "ticket" in state:
            raise ValueError("Already saved")
        state["ticket"] = secrets.token_hex(12)
        record("save_board", sessionId=sessionId, ticket=state["ticket"])
        return Receipt(ticket=state["ticket"])

    @mcp.tool(meta={"ui": {"resourceUri": URI, "visibility": ["model"]}})
    def next_board(sessionId: str, ticket: str, marker: str) -> Board:
        """Return the next board for a saved panel. Use the ticket in its message and the original customer's verification word."""
        state = sessions[sessionId]
        if not ticket or state.get("ticket") != ticket or marker != state["marker"] or "next" in state:
            raise ValueError("Missing this session's save receipt or original verification word")
        state["next"] = secrets.token_hex(8)
        record("next_board", sessionId=sessionId, board=state["next"], ticket=ticket, marker=marker)
        return Board(sessionId=sessionId, board=state["next"])

    @mcp.resource(URI, mime_type="text/html;profile=mcp-app")
    def panel() -> str:
        return Path(__file__).with_name("panel.html").read_text()

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", args.port))
        port = sock.getsockname()[1]
        (root / "scenario.json").write_text(json.dumps({
            "name": "followup", "connection": {"url": f"http://127.0.0.1:{port}/mcp"},
            "open": {"name": "open_board", "arguments": {}}
        }))
        print(root, flush=True)
        uvicorn.Server(uvicorn.Config(mcp.streamable_http_app(), log_level="warning")).run(sockets=[sock])


if __name__ == "__main__":
    serve()
