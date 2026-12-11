"""Loopback owner of the live browser. MCP clients may disconnect independently."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, web
from browser import Browser
from checks import FIRST, HANDOFF, NEXT, OPEN, SAVE, evaluate
from driver import computer_drive, playwright_drive
from failure_report import build_failure_report
from playwright.async_api import Error as PlaywrightError
from plan import check_plan, load_plan, validate_plan


async def watch(request):
    run = get_run(request)
    html = (Path(__file__).parent / "watch.html").read_text()
    html = html.replace("RUN_ID", run["runId"]).replace(
        "VIEW_MODE", "Recorded" if "archive" in run else "Live", 2
    )
    # The JS comparison gets the same mode as the heading.
    html = html.replace(
        "IS_FIXTURE", json.dumps("checks" not in run and "archive" not in run)
    )
    return web.Response(
        text=html, content_type="text/html", headers={"Cache-Control": "no-store"}
    )


def get_run(request):
    run = request.app["runs"].get(request.match_info["id"])
    if run:
        return run
    rid = request.match_info["id"]
    if request.method != "GET" or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", rid):
        raise web.HTTPNotFound(text="Unknown live run")
    directory = request.app["artifacts"] / rid
    path = directory / "result.json"
    if not path.is_file():
        raise web.HTTPNotFound(text="Unknown run")
    saved = json.loads(path.read_text())
    if saved["runId"] != rid or saved["status"] not in (
        "failed",
        "passed",
        "interrupted",
    ):
        raise web.HTTPGone(text="No live browser is attached")
    # Read terminal evidence without launching or navigating a second browser.
    base = request.app["base"] + "/watch/" + rid
    previous = saved["watchUrl"]
    saved["watchUrl"], saved["timelineUrl"] = base, base + "/timeline"
    for shot in saved["evidence"]:
        if shot["url"].startswith(previous + "/evidence/"):
            shot["url"] = base + shot["url"][len(previous) :]
    archive = {"runId": rid, "archive": saved, "dir": directory}
    saved["failureReport"] = (
        failure_report(saved, timeline(archive))
        if saved["status"] == "failed"
        else None
    )
    return archive


async def frame(request):
    run = get_run(request)
    if "archive" in run:
        images = run["archive"]["evidence"]
        if not images:
            raise web.HTTPNotFound(text="No captured frame")
        return web.FileResponse(run["dir"] / images[-1]["url"].rsplit("/", 1)[-1])
    return web.Response(
        body=await run["page"].screenshot(),
        content_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


async def register(app, run_id, url):
    page, cdp = await app["browser"].attach(run_id, url)
    run = dict(runId=run_id, url=url, cdp=cdp, page=page)
    app["runs"][run_id] = run
    return run


def result(run):
    if "archive" in run:
        return run["archive"]
    remaining = [check for check in run["checks"] if check not in run["passed"]]
    data = dict(
        runId=run["runId"],
        scenario=run["scenario"],
        status=run["status"],
        watchUrl=run["watch"],
        driveInstructions=run["instructions"],
        nonce=run["nonce"],
        requestedDriver=run["requestedDriver"],
        actors=sorted(run["actors"]),
        expectedChecks=run["checks"],
        passed=run["passed"],
        lastSuccessful=next(reversed(run["passed"]), None),
        nextExpected=next(iter(remaining), None),
        firstFailed=remaining[0] if remaining and run["status"] == "failed" else None,
        detail=run["detail"],
        diagnostics=diagnostics(run["events"]),
        comparison=run.get("comparison"),
        evidence=run["images"],
        timelineUrl=run["watch"] + "/timeline",
        nativeChatGPTInvocation="unverified",
    )
    data["failureReport"] = (
        failure_report(data, timeline(run)) if run["status"] == "failed" else None
    )
    return data


def failure_report(data, rows):
    comparison = data.get("comparison") or {}
    if comparison.get("source") != "widget-click" or comparison["check"] != data.get(
        "firstFailed"
    ):
        return build_failure_report(data, rows)
    # The shared reporter interprets comparisons as tool-result fields. Here
    # the expected text comes from the operator's plan and the evidence is UI.
    report = build_failure_report({**data, "comparison": None}, rows)
    expected = comparison["expected"]
    observed = comparison["observed"]
    selected = comparison["control"]
    observed_text = repr(observed) if observed is not None else "no visible result"
    report["whatHappened"].append(
        f"After clicking {selected}, expected {expected!r} at {comparison['selector']}; observed {observed_text}."
    )
    if observed == expected == comparison["before"]:
        report["whatHappened"].append("That text was already visible before the click.")
    report["potentialFixes"] = [comparison["suggestion"]]
    return report


def diagnostics(events):
    return [
        {
            "seq": e["seq"],
            "kind": e["kind"],
            **{
                k: e["data"][k]
                for k in ("name", "count", "ok", "isError", "callId")
                if k in e["data"]
            },
        }
        for e in events
        if e["kind"].endswith(".error")
        or e["data"].get("ok") is False
        or e["data"].get("isError") is True
    ][-12:]


def note(run, kind, data):
    run["notes"].append(
        {
            "at": datetime.now(UTC).isoformat(),
            "runId": run["runId"],
            "kind": kind,
            "data": data,
        }
    )
    if kind == "driver.action":
        run["actors"].add(data["driver"])


def timeline(run):
    if "archive" in run:
        return json.loads((run["dir"] / "timeline.json").read_text())
    rows = sorted(run["events"] + run["notes"], key=lambda row: row["at"])
    return [dict(row, timelineSeq=i) for i, row in enumerate(rows, 1)]


def write_result(run):
    for name, value in (("result.json", result(run)), ("timeline.json", timeline(run))):
        path = run["dir"] / name
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(value, indent=2) + "\n")
        temp.replace(path)


async def picture(run, label):
    name = f"step-{len(run['images']):02}.png"
    await run["page"].screenshot(path=run["dir"] / name)
    url = run["watch"] + "/evidence/" + name
    run["images"].append({"label": label, "url": url})
    note(run, "observer.screenshot", {"label": label, "url": url})


async def observe(app, run):
    async with run["lock"]:
        async with app["http"].get(run["url"] + "/events") as resp:
            resp.raise_for_status()
            events = await resp.json()
        if not isinstance(events, list) or any(
            e["runId"] != run["runId"] or e["seq"] != i for i, e in enumerate(events, 1)
        ):
            raise RuntimeError(
                "Host event timeline did not match the assigned run and sequence"
            )
        run["events"] = events
        evaluator = check_plan if run.get("plan") else evaluate
        for check, proof in (await evaluator(run, events)).items():
            if check not in run["passed"]:
                run["passed"][check] = proof
                note(run, "observer.check", {"check": check, "proof": proof})
                await picture(run, check)
                write_result(run)
        for e in events:
            if e["kind"] in ("target.error", "assistant.error", "widget.error"):
                raise RuntimeError(
                    f"Host {e['kind']} at event {e['seq']}; see timeline"
                )


async def execute(app, run, actor):
    action = None
    outcome, detail = "interrupted", "Tester service stopped"

    def record(kind, data):
        note(run, kind, data)

    try:
        action = asyncio.create_task(
            computer_drive(run, record)
            if actor == "gpt-computer-use"
            else playwright_drive(run, record, lambda: observe(app, run))
        )
        async with asyncio.timeout(run["timeout"]):
            while True:
                await observe(app, run)
                if action.done():
                    await action
                if len(run["passed"]) == len(run["checks"]) and run["actors"]:
                    if actor == "playwright" and "click_witnesses" in run:
                        await action  # Record the driver's completed click before sealing evidence.
                    outcome, detail = "passed", None
                    break
                await asyncio.sleep(0.35)
    except asyncio.CancelledError:
        raise
    except TimeoutError:
        outcome, detail = "failed", "Timed out waiting for the next observable check"
        comparison = run.get("comparison") or {}
        if (
            comparison.get("source") == "widget-click"
            and comparison["check"] not in run["passed"]
        ):
            detail = f"The widget did not show the expected change before the {run['timeout']}-second run deadline."
    except Exception as exc:
        # SDK and target error text can carry payloads. Only expose our own diagnostic messages.
        detail = (
            str(exc)
            if type(exc) is RuntimeError
            else f"{type(exc).__name__} during driver or observation"
        )
        outcome = "failed"
    finally:
        if action:
            action.cancel()
            await asyncio.gather(action, return_exceptions=True)
        try:
            await picture(run, outcome)
        except (PlaywrightError, OSError) as exc:
            note(
                run,
                "observer.capture_unavailable",
                {"atStatus": outcome, "error": type(exc).__name__},
            )
        finally:
            run.update(status=outcome, detail=detail)
            note(run, "tester.finished", {"status": outcome, "detail": detail})
            write_result(run)


def journey_options(routes):
    builtins = {
        "tasting-loops": (
            "Name a plugin, rank the first three names, save once, and see the next three.",
            ["Naming panel opens", "Three names appear", "The ranking is saved once", "A different board appears"],
        ),
        "handoff": (
            "Check that a message sent in the test browser appears in that same conversation.",
            ["The exact message appears in the conversation"],
        ),
    }
    options = []
    for name, (_, plan) in routes.items():
        if plan is not None:
            checks = [check["label"] for check in plan["checks"]]
            description = plan.get("description") or plan.get("request") or " → ".join(checks)
        else:
            description, checks = builtins[name]
        options.append({"scenario": name, "description": description, "checks": checks})
    return options


def journey_store(app):
    directory = app["artifacts"]
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(directory / "journeys.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS journeys (id TEXT PRIMARY KEY, target TEXT, plan TEXT)")
    return db


async def register_journey(request):
    body = await request.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="Expected a target and optional plan")
    target = body.get("target")
    routes = request.app["routes"]
    if not isinstance(target, str) or target not in routes:
        raise web.HTTPBadRequest(text="Select a connected target from availableJourneys")
    plan = body.get("plan")
    if plan is None:
        return web.json_response({"target": target, "template": routes[target][1],
            "guidance": "Supply a plan with a customer opening request and ordered checks. Adapt the template to the exact requested behavior."})
    if not isinstance(plan, dict) or set(plan) - {"request", "checks", "clicks", "timeoutSeconds", "scenario", "description"}:
        raise web.HTTPBadRequest(text="Expected plan fields: request, checks, optional clicks and timeoutSeconds")
    if not isinstance(plan.get("request"), str) or not plan["request"].strip():
        raise web.HTTPBadRequest(text="The plan needs an opening customer message in request")
    checks = plan.get("checks")
    if not isinstance(checks, list) or not 1 <= len(checks) <= 40:
        raise web.HTTPBadRequest(text="Provide between 1 and 40 ordered checks")
    try:
        # The registered handle identifies the test. The connected target owns the host URL.
        plan = validate_plan({**plan, "scenario": "custom"})
        for check in checks:
            if "afterClick" in check:
                allowed = {"label", "afterClick", "selector", "expectedText", "suggestion"}
            elif "expectedLabels" in check:
                allowed = {"label", "tool", "caller", "selector", "expectedLabels",
                           "resultJsonField", "followUp", "renderTimeoutSeconds"}
            else:
                allowed = {"label", "tool", "caller", "selector", "resultField"}
            if set(check) - allowed:
                raise ValueError("Unknown check fields: " + ", ".join(sorted(set(check) - allowed)))
            for field in set(check) - {"expectedLabels", "renderTimeoutSeconds"}:
                if not isinstance(check[field], str):
                    raise ValueError(f"Expected text for {field}")
        if not isinstance(plan.get("clicks", []), list):
            raise ValueError("Expected a list of widget clicks")
        for click in plan.get("clicks", []):
            if set(click) != {"after", "selector"} or not isinstance(click["selector"], str):
                raise ValueError("Each click needs only after and selector as text")
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise web.HTTPBadRequest(text=f"Invalid journey plan: {exc}") from exc
    encoded = json.dumps(plan, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256((target + "\0" + encoded).encode()).hexdigest()
    scenario = "journey-" + digest
    with closing(journey_store(request.app)) as db, db:
        db.execute("INSERT OR IGNORE INTO journeys VALUES (?, ?, ?)", (scenario, target, encoded))
    return web.json_response({"status": "registered", "scenario": scenario, "target": target,
                              "checks": [check["label"] for check in checks]})


def needs_journey(routes, journey):
    return web.json_response({
        "status": "needs_journey",
        "request": journey,
        "availableJourneys": journey_options(routes),
        "ifNoMatch": {
            "connectedTarget": "Call register_journey(target) for its template, then register_journey(target, plan) with the exact customer messages and visible assertions. Use its returned scenario in create_run.",
            "guide": "https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/agent-setup.md#bring-your-own-plugin",
            "workspaceAgentTask": (
                f"Set up a reproducible browser test for this request: {journey}\n"
                "Connect the supplied checkout or disposable MCP endpoint on the tester machine. Discover its real widget opener and required arguments. "
                "Define the starting state, ordered customer actions and expected visible result. Write the "
                "first plan, start its mock host and add a route on the intended tester. Confirm create_run discovery lists the new target there, then run "
                "it and return the scenario name, tester connection "
                "and evidence of the visible result. If a repair was requested, use the writable source and "
                "rerun the same check on the corrected build."
            ),
        },
        "guidance": (
            "Match the requested plugin, actions and outcome to the listed checks using the original "
            "conversation. If one journey covers them, call create_run with that scenario and the "
            "same request. If several checks fit, ask only what distinguishes them. If none fits, follow "
            "ifNoMatch.connectedTarget when the target is already connected. Only for an unconnected target, use workspace tools when available; "
            "otherwise give the user the filled-in task for their agent. Ask for the repo or test "
            "endpoint only when the target cannot be identified from context."
        ),
    })


async def create(request):
    body = await request.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="Expected a JSON object")
    scenario, journey = body.get("scenario"), body.get("request")
    routes = request.app["routes"]
    if not isinstance(journey, str) or not journey.strip():
        raise web.HTTPBadRequest(text="Describe what you want to test")
    app = request.app
    target = scenario
    if isinstance(scenario, str) and scenario in routes:
        host_url, plan = routes[scenario]
    elif isinstance(scenario, str) and re.fullmatch(r"journey-[a-f0-9]{64}", scenario):
        with closing(journey_store(app)) as db:
            row = db.execute("SELECT target, plan FROM journeys WHERE id=?", (scenario,)).fetchone()
        if not row or row[0] not in routes:
            return needs_journey(routes, journey)
        target, encoded = row
        host_url, plan = routes[target][0], json.loads(encoded)
    else:
        return needs_journey(routes, journey)
    async with app["http"].post(
        host_url + "/runs",
        json={"scenario": target, "request": journey},
        allow_redirects=False,
    ) as res:
        if res.status == 400 and res.content_type == "application/json":
            rejection = await res.json()
            if rejection.get("error") == "Unknown scenario":
                # Legacy built-in routes share an origin. Its host serves one scenario.
                # If it rejects that name, offer only the routes that still match.
                remaining = {
                    name: route for name, route in routes.items()
                    if route[0] != host_url or name == rejection.get("available")
                }
                return needs_journey(remaining, journey)
        if res.status not in (200, 201):
            raise web.HTTPBadGateway(text=f"The selected plugin could not start the test (HTTP {res.status}).")
        host = await res.json()
    run_id = host["runId"]
    url = host_url + "/runs/" + run_id
    if (
        not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", run_id)
        or host["url"] != url
        or run_id in app["runs"]
    ):
        raise web.HTTPBadGateway(text="Host returned an unexpected run ID or URL")
    try:
        run = await register(app, run_id, url)
        directory = app["artifacts"] / run_id
        directory.mkdir(parents=True, mode=0o700)
        nonce = "pd-" + secrets.token_hex(12) if scenario == "handoff" else None
        instructions = (
            f"Type exactly {nonce} in the composer and send once." if nonce else journey
        )
        run.update(
            scenario=scenario,
            request=journey,
            nonce=nonce,
            plan=plan,
            watch=app["base"] + "/watch/" + run_id,
            instructions=instructions,
            status="ready",
            requestedDriver=None,
            actors=set(),
            passed={},
            detail=None,
            events=[],
            notes=[],
            images=[],
            dir=directory,
            lock=asyncio.Lock(),
            task=None,
            checks=[HANDOFF] if nonce else [OPEN, FIRST, SAVE, NEXT],
            timeout=min(app["timeout"], (plan or {}).get("timeoutSeconds", app["timeout"])),
        )
        if run["plan"]:
            run["checks"] = [check["label"] for check in plan["checks"]]
        (directory / "observer.json").write_text(
            json.dumps({"runId": run_id, "url": url, "cdp": run["cdp"]}) + "\n"
        )
        note(
            run,
            "tester.created",
            {"scenario": scenario, "browser": "fresh persistent context"},
        )
        await picture(run, "initial")
        write_result(run)
    except BaseException:
        app["runs"].pop(run_id, None)
        if run_id in app["browser"].runs:
            await app["browser"].close(run_id)
        async with app["http"].delete(url):
            pass
        raise
    return web.json_response(result(run), status=201)


async def status(request):
    return web.json_response(result(get_run(request)))


async def drive(request):
    run = get_run(request)
    body = await request.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="Expected a JSON object")
    actor = body.get("driver", run.get("requestedDriver") or "playwright")
    if actor not in ("playwright", "gpt-computer-use"):
        raise web.HTTPBadRequest(text="Unknown driver")
    if run.get("closing") or run["status"] not in ("ready", "blocked"):
        raise web.HTTPConflict(text="Run already started or finished")
    run["requestedDriver"] = actor
    if actor == "gpt-computer-use" and not (
        os.environ.get("OPENAI_API_KEY") and os.environ.get("PD_COMPUTER_MODEL")
    ):
        run.update(
            status="blocked",
            detail="The requested Computer Use API driver is not enabled on this tester. No browser actions were taken.",
        )
        note(run, "driver.blocked", {"requestedDriver": actor, "detail": run["detail"]})
        write_result(run)
    else:
        run.update(status="running", detail=None)
        note(run, "driver.started", {"requestedDriver": actor})
        run["task"] = asyncio.create_task(execute(request.app, run, actor))
    return web.json_response(result(run))


async def evidence(request):
    run = get_run(request)
    name = request.match_info["name"]
    if not re.fullmatch(r"step-[0-9]+\.png", name) or not (run["dir"] / name).is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(run["dir"] / name)


async def trace(request):
    return web.json_response(timeline(get_run(request)))


async def release(request):
    run = get_run(request)
    if run.get("closing"):
        raise web.HTTPConflict(text="Run is closing")
    task = run.get("task")
    if task and not task.done():
        raise web.HTTPConflict(text="Driver still running")
    run["closing"] = True
    try:
        async with request.app["http"].delete(run["url"]) as res:
            if res.status not in (200, 204, 404):
                raise web.HTTPBadGateway(
                    text="Host failed to dispose target connection"
                )
        await request.app["browser"].close(run["runId"])
    finally:
        run["closing"] = False
    del request.app["runs"][run["runId"]]
    return web.json_response(
        {"released": run["runId"], "evidenceDirectory": str(run["dir"])}
    )


@web.middleware
async def local_only(request, handler):
    if (
        request.host not in request.app["allowed"]
        or request.headers.get("Origin", "http://" + request.host)
        != "http://" + request.host
    ):
        raise web.HTTPForbidden()
    if request.method == "POST" and request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        return await handler(request)
    except ClientError as exc:
        raise web.HTTPBadGateway(
            text="Host connection failed: " + type(exc).__name__
        ) from exc


def loopback_origin(url):
    host = urlsplit(url)
    if (
        host.scheme != "http"
        or host.hostname not in ("localhost", "127.0.0.1")
        or host.path not in ("", "/")
        or host.query
        or host.fragment
        or host.username is not None
        or host.port == 0
    ):
        raise ValueError("Expected a loopback HTTP origin")
    return f"http://{host.netloc}"


def scenario_routes(host_url, default_plan, extra_routes):
    origin = loopback_origin(host_url)
    routes = {"handoff": (origin, None), "tasting-loops": (origin, None)}
    plans = ([(origin, default_plan)] if default_plan else []) + list(extra_routes)
    for url, path in plans:
        plan = load_plan(Path(path))
        scenario = plan["scenario"]
        if scenario in routes:
            raise ValueError(f"Duplicate route for scenario {scenario!r}")
        routes[scenario] = (loopback_origin(url), plan)
    return routes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8878)
    parser.add_argument("--host-url", default="http://127.0.0.1:8876")
    parser.add_argument(
        "--plan",
        type=Path,
        help="Local JSON with ordered checks and Playwright clicks for another host scenario",
    )
    parser.add_argument(
        "--route",
        action="append",
        nargs=2,
        default=[],
        metavar=("HOST_ORIGIN", "PLAN_FILE"),
        help="Route the scenario named in a local plan to a loopback host. Repeat for other scenarios.",
    )
    parser.add_argument("--timeout", type=int, default=180, help="seconds per journey")
    parser.add_argument("--artifacts", type=Path, default=Path("runs/tester"))
    parser.add_argument(
        "--canary-url",
        help="Attach to an existing loopback /runs/{id} reviewer fixture",
    )
    args = parser.parse_args()
    try:
        routes = scenario_routes(args.host_url, args.plan, args.route)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    app = web.Application(middlewares=[local_only])
    app.update(
        routes=routes,
        runs={},
        browser=Browser(),
        timeout=args.timeout,
        base=f"http://127.0.0.1:{args.port}",
        allowed={f"127.0.0.1:{args.port}", f"localhost:{args.port}"},
        artifacts=args.artifacts.resolve(),
    )

    async def startup(app):
        await app["browser"].start()
        app["http"] = ClientSession(timeout=ClientTimeout(total=40))
        if args.canary_url:
            parsed = urlsplit(args.canary_url)
            if parsed.hostname != "127.0.0.1" or not re.fullmatch(
                "/runs/[a-zA-Z0-9_-]+", parsed.path
            ):
                raise ValueError("Expected a local reviewer fixture run URL")
            run = await register(app, parsed.path.split("/")[-1], args.canary_url)
            print(json.dumps({k: v for k, v in run.items() if k != "page"}), flush=True)

    async def cleanup(app):
        tasks = [r["task"] for r in app["runs"].values() if r.get("task")]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for run in app["runs"].values():
            if "checks" in run:
                try:
                    async with app["http"].delete(run["url"], timeout=3):
                        pass
                except (ClientError, TimeoutError):
                    pass
        await app["browser"].stop()
        await app["http"].close()

    app.on_startup.append(startup)
    app.on_cleanup.append(cleanup)
    app.add_routes([web.get("/watch/{id}", watch), web.get("/watch/{id}/frame", frame)])
    if not args.canary_url:
        app.add_routes(
            [
                web.post("/runs", create),
                web.post("/journeys", register_journey),
                web.get("/runs/{id}", status),
                web.post("/runs/{id}/drive", drive),
                web.get("/watch/{id}/evidence/{name}", evidence),
                web.get("/watch/{id}/timeline", trace),
                web.delete("/runs/{id}", release),
            ]
        )
    web.run_app(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
