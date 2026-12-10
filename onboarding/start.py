# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["mcp==1.30.0", "httpx==0.28.1", "jsonschema==4.25.1"]
# ///
"""Discover the opening tool and check its MCP response and registered widget."""
import argparse
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile

from jsonschema import validators
from jsonschema.exceptions import SchemaError
from referencing import Registry
from referencing.exceptions import Unresolvable

from target import Target, TargetError, widget_uri


def choose(tools, name):
    choices = {tool["name"]: tool for tool in tools if widget_uri(tool)}
    if not choices:
        raise TargetError("discovery: advertise a model-visible widget tool with a ui:// resource URI.")
    if name in choices:
        return choices[name]
    if not name:
        entries = []
        for tool in choices.values():
            ui = tool["_meta"].get("openai/ui") or {}
            points = ui.get("entrypoints") if isinstance(ui, dict) else None
            if isinstance(points, list) and any(isinstance(e, dict) and e.get("type") == "thread" for e in points):
                entries.append(tool)
        if len(entries) == 1:
            return entries[0]
        if len(choices) == 1:
            return next(iter(choices.values()))
    raise TargetError("discovery: choose --open from " + ", ".join(sorted(choices)) + ".")


def validate_args(tool, arguments):
    schema = tool["inputSchema"]
    try:
        validator = validators.validator_for(schema)
        validator.check_schema(schema)
        error = next(validator(schema, registry=Registry()).iter_errors(arguments), None)
    except (Unresolvable, SchemaError):
        raise TargetError("inputSchema: supply a valid schema with self-contained references.") from None
    if not isinstance(arguments, dict) or error:
        keys = ", ".join(schema.get("properties", {})) or "(none)"
        raise TargetError(f"opening arguments: --args must match {tool['name']}'s inputSchema. "
                          f"Advertised properties: {keys}. Check tools/list for required fields and types.")


async def first_open(target, name, arguments):
    tools = await target.tools()
    tool = choose(tools, name)
    validate_args(tool, arguments)
    uri = widget_uri(tool)
    html = (await target.read(uri)).encode("utf-8")
    result = await target.call(tool["name"], arguments)
    if result.get("isError"):
        raise TargetError(f"first open: {tool['name']} returned isError. Check the test account, arguments and target log.")
    return {
        "toolCount": len(tools), "opener": tool["name"], "resourceUri": uri,
        "htmlBytes": len(html), "htmlSha256": hashlib.sha256(html).hexdigest(),
        "firstOpen": "MCP tool succeeded",
    }


def write_new(path, value):
    # Publish complete JSON and preserve an existing scenario, including on concurrent setup.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
        temp = Path(tmp.name)
        try:
            json.dump(value, tmp, indent=2, ensure_ascii=False)
            tmp.write("\n")
            tmp.flush()
            os.link(temp, path)
        except FileExistsError:
            raise TargetError("scenario: output exists. Use check or choose a new --out path.") from None
        finally:
            temp.unlink()


async def run(args):
    if args.command == "connect":
        if args.out.exists():
            raise TargetError("scenario: output exists. Use check or choose a new --out path.")
        connection = {"url": args.url}
        if args.auth_env:
            connection["bearerEnv"] = args.auth_env
        target = Target(connection)
        try:
            arguments = json.loads(args.args)
        except ValueError:
            raise TargetError("opening arguments: --args must be a JSON object.") from None
        name = args.open
    else:
        target = Target.from_file(args.scenario)
        opener = json.loads(args.scenario.read_text())["open"]
        name, arguments = opener["name"], opener["arguments"]
    try:
        evidence = await first_open(target, name, arguments)
    finally:
        await target.aclose()
    if args.command == "connect":
        write_new(args.out, {"name": args.out.stem, "connection": connection, "prompt": args.goal,
                            "open": {"name": evidence["opener"], "arguments": arguments},
                            "expectedOutcome": args.expect, "steps": []})
    print(json.dumps(evidence, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    connect = commands.add_parser("connect", help="discover and call the opener, then save a local scenario")
    connect.add_argument("url", help="disposable Streamable HTTP endpoint")
    connect.add_argument("--auth-env", help="name of the test bearer environment variable")
    connect.add_argument("--open", help="widget-backed tool name (default: advertised thread entrypoint)")
    connect.add_argument("--args", default="{}", help="JSON opening arguments")
    connect.add_argument("--goal", required=True, help="the creator's customer request")
    connect.add_argument("--expect", required=True, help="an observable pass condition")
    connect.add_argument("--out", type=Path, required=True, help="new local scenario file")
    check = commands.add_parser("check", help="repeat discovery, widget retrieval and first open")
    check.add_argument("scenario", type=Path)
    args = parser.parse_args()
    logging.getLogger("mcp").setLevel(logging.CRITICAL)
    try:
        asyncio.run(run(args))
    except TargetError as exc:
        parser.exit(1, f"Onboarding: {exc}\n")
    except OSError:
        parser.exit(1, "Onboarding: check local scenario path and directory permissions.\n")


if __name__ == "__main__":
    main()
