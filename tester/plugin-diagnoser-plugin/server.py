# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==2.3.0"]
# ///
"""Local plugin tools. The browser service outlives each MCP client connection."""

import argparse
import base64
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations

mcp = MCPServer("plugin-diagnoser-plugin", version="0.1.10", instructions=(
    "Set up the test first. For each new bug report, test or repair request, turn the user's words "
    "into a reproducible case: starting state, ordered customer actions, and the observable change "
    "that would count as a pass. Infer these from context; ask only if a missing detail changes the "
    "verdict. For a question about an existing run, read its results. "
    "Call create_run with the original request and no scenario to inspect the registered checks. "
    "This is discovery only. The request text does not program the browser. "
    "Use the conversation to match BOTH the plugin and every requested action and outcome to the "
    "listed checks. If one journey covers them, call create_run again with its exact scenario and "
    "the original request. If several match, ask only what distinguishes them. If none cover the "
    "request but the target is listed, call register_journey(target) to inspect its template. "
    "Adapt its opening, actions and visible assertions to the exact request. Call register_journey "
    "again with the plan, then create_run with its returned scenario. Do this in the current chat "
    "without asking for a checkout, starting services, or offering a neighboring demo. "
    "Only for an unconnected plugin, reuse the repo or disposable MCP endpoint already supplied. "
    "Ask for one only if neither is known. With access to the tester machine, discover the real "
    "widget opener and arguments, connect the mock host, add a first route for the creator's "
    "visible assertion to the intended tester, and confirm its name through create_run discovery. "
    "Then run that scenario and report the screenshot and verdict. With only remote tester tools, "
    "send one filled-in workspace handoff with the repo or endpoint, actions and expected result. "
    "Resume in this chat after its tester lists the target. For a requested "
    "repair, reproduce, edit the writable target checkout and verify the same check in a fresh run, "
    "or hand off the evidence if source access is missing. Distinguish suggested and verified fixes. "
    "Only after receiving a runId, call open_viewer once in this conversation. Use drive_run "
    "without a driver for the normal local browser test. For explicitly requested native Computer "
    "Use, operate the existing browser with that capability; if unavailable, say so. Select "
    "gpt-computer-use only for a requested API driver. Never switch drivers after a blocker "
    "without the user's choice. Use run_results for the final verdict."
))


VIEW_HTML = Path(__file__).with_name("live-view.html").read_bytes()
VIEW_URI = f"ui://plugin-journey-tester/live-view-{hashlib.sha256(VIEW_HTML).hexdigest()}.html"
VIEW_TOOL = {"ui": {"resourceUri": VIEW_URI}, "openai/outputTemplate": VIEW_URI}
TERMINAL = {"passed", "failed", "interrupted"}
MAX_FRAME_BYTES = 5 * 1024 * 1024


@mcp.resource(
    VIEW_URI,
    name="Journey viewer",
    mime_type="text/html;profile=mcp-app",
    meta={
        "ui": {
            "prefersBorder": True,
            "csp": {"connectDomains": [], "resourceDomains": []},
        },
        "openai/ui": {
            "availableDisplayModes": ["inline", "fullscreen"],
            "preferredDisplayMode": "inline",
        },
    },
)
def viewer() -> str:
    """Display this run's tester-controlled browser and its recorded outcome."""
    return VIEW_HTML.decode("utf-8")


def service_url(path):
    return os.environ.get("PD_TESTER_URL", "http://127.0.0.1:8878").rstrip("/") + path


def service(path, method="GET", body=None, timeout=55):
    req = Request(
        service_url(path),
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=timeout) as response:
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
def create_run(request: str, scenario: str | None = None) -> dict[str, Any]:
    """Set up the test before starting a run. Omit scenario for discovery. Supply a registered scenario only after checking its steps and visible assertions cover the requested case. A new case needs a registered plan. Open the viewer once if a run ID is returned."""
    run = service("/runs", "POST", {"request": request, "scenario": scenario})
    if run.get("status") == "needs_journey":
        return run
    return {**run, "nextAction": {"tool": "open_viewer", "arguments": {"run_id": run["runId"]}}}


@mcp.tool()
def register_journey(target: str, plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Prepare a reusable browser test on an existing connected target. Omit plan to inspect its template. Supply plan.request (first customer message), ordered checks and optional clicks. Adapt real tool names and widget selectors from the template. For a diagram revision use a second check with followUp and expectedLabels. Pass the returned scenario to create_run. No host restart or local checkout is needed."""
    return service("/journeys", "POST", {"target": target, "plan": plan})


@mcp.tool()
def drive_run(
    run_id: str, driver: Literal["gpt-computer-use", "playwright"] | None = None
) -> dict:
    """Drive this run using the local Playwright browser by default. Specify gpt-computer-use only for an explicit API Computer Use request. An omitted driver preserves a previously blocked choice."""
    path = path_for(run_id)
    if driver is None:
        # Older tester services default an empty drive request to the paid API.
        # Send a concrete choice even when the client and service update separately.
        state = service(path)
        driver = state.get("requestedDriver") or "playwright"
    return service(path + "/drive", "POST", {"driver": driver})


@mcp.tool(title="Read test results")
def run_results(run_id: str) -> Annotated[CallToolResult, dict[str, Any]]:
    """Read checks and the final verdict for the existing run. The open viewer updates itself; leave it mounted. The recorded screenshot is attached for finished runs."""
    run = service(path_for(run_id))
    if run.get("runId") != run_id:
        raise ValueError("Tester returned a different run ID")
    content = [TextContent(type="text", text=json.dumps(run))]
    if run["status"] in TERMINAL:
        shot = recorded_frame(run, "/watch/" + run_id)
        if shot:
            try:
                content.append(png_content(read_png(shot[0])))
            except (OSError, ValueError):
                pass  # The result remains available if its screenshot was removed.
    return CallToolResult(content=content, structuredContent=run)


@mcp.tool()
def close_run(run_id: str) -> dict:
    """Release the finished browser and host connection. The local evidence directory remains available."""
    return service(path_for(run_id), "DELETE")


def read_png(path):
    # Only service-relative paths built below reach the network. The viewer never
    # dereferences URLs supplied by the host, a target plugin, or an archived report.
    with urlopen(service_url(path), timeout=6) as response:
        if response.headers.get_content_type() != "image/png":
            raise ValueError("Unexpected frame format")
        data = response.read(MAX_FRAME_BYTES + 1)
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > MAX_FRAME_BYTES:
        raise ValueError("Invalid or oversized frame")
    return data


def png_content(data):
    return ImageContent(type="image", mimeType="image/png", data=base64.b64encode(data).decode("ascii"))


def recorded_frame(run, prefix):
    evidence = run.get("evidence") or []
    if not evidence:
        return None
    if run["status"] == "failed":
        shot = (run.get("failureReport") or {}).get("screenshot") or {}
        url, label = shot.get("url"), shot.get("status")
        if shot.get("step"):
            label = f"{label}: {shot['step']}"
        if not any(item.get("url") == url for item in evidence):
            return None
    else:
        url, label = evidence[-1].get("url"), evidence[-1].get("label")
    if not isinstance(url, str):
        return None
    path = urlsplit(url).path
    if not re.fullmatch(re.escape(prefix) + r"/evidence/step-[0-9]+\.png", path):
        return None
    return path, label


@mcp.tool(
    meta={
        "ui": {"visibility": ["app"]},
        "openai/visibility": "private",
        "openai/widgetAccessible": True,
    },
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ),
)
def read_viewer_frame(run_id: str) -> CallToolResult:
    """Read the assigned browser frame or its terminal evidence and current run status."""
    path = path_for(run_id)
    prefix = "/watch/" + run_id

    def read_status():
        state = service(path, timeout=5)
        if state.get("runId") != run_id:
            raise ValueError("Tester returned a different run ID")
        return state

    run = read_status()
    frame = {"source": "unavailable", "label": "No frame available"}
    image = None
    if run["status"] not in TERMINAL:
        try:
            image = read_png(prefix + "/frame")
            frame = {"source": "live", "label": "Tester-controlled browser"}
        except (OSError, ValueError):
            pass
        # The run can finish or be released during capture. Never label an
        # archived screenshot as live, or an unrelated later frame as the failure.
        run = read_status()
    if run["status"] in TERMINAL:
        image = None
        frame = {"source": "unavailable", "label": "No recorded frame available"}
        shot = recorded_frame(run, prefix)
        if shot:
            try:
                image = read_png(shot[0])
                frame = {"source": "evidence", "label": shot[1], "path": shot[0]}
            except (OSError, ValueError):
                pass
    content = []
    if image is not None:
        frame["sha256"] = hashlib.sha256(image).hexdigest()
        content.append(png_content(image))
    state = {
        k: run.get(k)
        for k in (
            "runId",
            "status",
            "actors",
            "lastSuccessful",
            "nextExpected",
            "detail",
            "failureReport",
            "driveInstructions",
            "expectedChecks",
            "firstFailed",
            "comparison",
            "diagnostics",
        )
    }
    return CallToolResult(content=content, structuredContent={
        **state, "completedChecks": list(run.get("passed") or {}), "frame": frame,
    })


@mcp.tool(
    title="Run viewer",
    meta={**VIEW_TOOL, "openai/ui": {"entrypoints": [{"type": "thread"}]}},
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
)
def open_viewer(run_id: str | None = None) -> Annotated[CallToolResult, dict[str, Any]]:
    """Open the Run viewer inside this conversation. Use this when the user asks to see the browser or screenshot of an existing run. Pass the run ID if known."""
    if run_id is None:
        return CallToolResult(content=[], structuredContent={"chooseRun": True})
    result = read_viewer_frame(run_id)
    image = next((part for part in result.content if part.type == "image"), None)
    return CallToolResult(
        content=[TextContent(type="text", text="Opened Run viewer.")],
        structuredContent=result.structured_content,
        _meta={"viewerPng": image.data} if image else {},
    )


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
