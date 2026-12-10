"""Delegate the real Work plan. Only the parent model calls the target's submit tool."""

import asyncio
from copy import deepcopy
import json
import re

from .codex_backend import ConversationError, RateLimited


CLAIMS = {"taste.batch": "taste.submitBatch", "taste.feedBatch": "taste.submitFeed"}
DELEGATE = {
    "name": "delegate_assignments",
    "description": "Delegate the latest claimed Tasting Loops plan(s). Separate model calls write each "
                   "assigned name, then independently score the actual names with each assigned rubric. "
                   "Returns the exact completed submit arguments. Use the named target tool to submit.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
}


def requested_refill(result):
    # The target currently returns this route in MCP text rather than structuredContent.
    for item in result.get("content", []):
        if item.get("type") == "text":
            match = re.search(r"In this same turn call taste\.feedBatch with version 1, sessionId "
                              r"([\w-]+) and groupId ([\w-]+)\.", item.get("text", ""))
            if match:
                return {"sessionId": match[1], "groupId": match[2]}
    return None


def _object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


class Work:
    def __init__(self, assignment, emit):
        self.assignment = assignment
        self.emit = emit
        self.workers = 0
        self.slots = asyncio.Semaphore(2)
        self.submit = None
        self.plans = []
        self.authorized = False
        self.failed = False

    def claim(self, name, arguments, result):
        self.submit = None
        self.plans = []
        self.authorized = False
        data = result.get("structuredContent") or {}
        if result.get("isError") or not data.get("submit"):
            return
        submit = data["submit"]
        target = submit["arguments"]
        if submit["tool"] != CLAIMS[name] or target.get("sessionId") != arguments.get("sessionId"):
            return
        if name == "taste.batch":
            plan = data["plan"]
            if plan["batchId"] != arguments.get("batchId") or target["result"]["batchId"] != plan["batchId"]:
                return
            plans = [plan]
        else:
            plans = data["plans"]
            if target.get("groupId") != arguments.get("groupId") or (
                [p["batchId"] for p in plans] != [r["batchId"] for r in target["results"]]
            ):
                return
        if 1 <= len(plans) <= 2:
            self.plans = plans
            self.submit = deepcopy(submit)

    async def phase(self, call_id, plan, role, jobs):
        count = len(jobs)
        if not count:
            return {}
        self.workers += count
        if self.workers > 64:
            raise ConversationError("Turn worker limit reached.")
        receipt = {"callId": call_id, "batchId": plan["batchId"], "role": role, "count": count}
        await self.emit("assistant.delegation.started", receipt)

        async def run(key, task, schema):
            for attempt in range(1, 4):
                try:
                    async with self.slots:
                        reply = await self.assignment(json.dumps(task, ensure_ascii=False), schema)
                    break
                except RateLimited as exc:
                    if attempt == 3:
                        raise
                    delay = 3 * 2**(attempt - 1)
                    await self.emit("assistant.delegation.retry", {**receipt, "assignmentId": key,
                                    "attempt": attempt, "delaySeconds": delay, "reason": str(exc)})
                    await asyncio.sleep(delay)
            output = json.loads(reply)
            if not isinstance(output, dict) or output.keys() != schema["properties"].keys():
                raise ConversationError("Worker output lacked the requested fields.")
            for field, value in output.items():
                if schema["properties"][field]["type"] == "integer":
                    if type(value) is not int or not 1 <= value <= 5:
                        raise ConversationError("Judge did not return a valid score.")
                elif not isinstance(value, str) or not value.strip():
                    raise ConversationError("Writer did not return a name.")
            return output

        replies = await asyncio.gather(*(run(key, *job) for key, job in jobs.items()), return_exceptions=True)
        failures = [str(r) if isinstance(r, ConversationError) else "Invalid worker output."
                    for r in replies if not isinstance(r, dict)]
        await self.emit("assistant.delegation.completed", {**receipt, "ok": not failures, "failed": len(failures),
                                                          "reasons": sorted(set(failures))})
        if failures:
            raise ConversationError("Delegation failed. Nothing from this claim was submitted.")
        return dict(zip(jobs, replies))

    async def fill(self, call_id, plan, result):
        names = plan.get("names", {})
        if "names" in result:
            jobs = {w["candidateId"]: ({"assignment": plan["writerInstruction"], "brief": plan["brief"],
                                        "instructions": w["instructions"]}, _object({"name": {"type": "string"}}))
                    for w in plan["writers"]}
            outputs = await self.phase(call_id, plan, "writer", jobs)
            names = {key: output["name"] for key, output in outputs.items()}
            if names.keys() != result["names"].keys():
                raise ConversationError("Writer outputs did not match the claimed candidate IDs.")
            result["names"] = names
        jobs = {}
        for judge in plan["judges"]:
            order = judge["order"]
            jobs[judge["rubricId"]] = (
                {"assignment": plan["judgeInstruction"], "brief": plan["brief"], "rubric": judge["rubric"],
                 "candidates": [{"id": key, "name": names[key]} for key in order]},
                _object({key: {"type": "integer", "minimum": 1, "maximum": 5} for key in order}),
            )
        scores = await self.phase(call_id, plan, "judge", jobs)
        if scores.keys() != result["scores"].keys() or any(
            row.keys() != result["scores"][rubric].keys()
            for rubric, row in scores.items()
        ):
            raise ConversationError("Judge outputs did not match the claimed rubric and candidate IDs.")
        result["scores"] = scores

    async def delegate(self, call_id):
        if self.failed or not self.submit:
            raise ConversationError("A matching live claim is required for delegation.")
        if not self.authorized:
            arguments = self.submit["arguments"]
            results = arguments["results"] if "results" in arguments else [arguments["result"]]
            try:
                for plan, result in zip(self.plans, results, strict=True):
                    await self.fill(call_id, plan, result)
            except Exception:
                self.failed = True
                raise
            self.authorized = True
        return {"content": [{"type": "text", "text": json.dumps(self.submit, separators=(",", ":"))}]}

    def permits(self, name, arguments):
        return (self.authorized and not self.failed and self.submit["tool"] == name
                and json.dumps(self.submit["arguments"], sort_keys=True) == json.dumps(arguments, sort_keys=True))
