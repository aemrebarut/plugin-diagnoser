"""Drive a fresh customer context. All target writes originate in the app or assistant."""
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import expect


class CheckFailed(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CheckFailed(message)


def read_jsonl(path):
    # A target may be appending the last line when an observer takes a snapshot.
    data = Path(path).read_bytes().splitlines(keepends=True)
    return [json.loads(line) for line in data if line.endswith(b"\n")]


class Run:
    def __init__(self, browser, host, scenario, prompt, output, timeout):
        self.context = browser.new_context(viewport={"width": 1280, "height": 900})
        self.page = self.context.new_page()
        self.output = output
        self.timeout = timeout
        self.proof = {"driver": "Playwright", "scenario": scenario, "checks": {}}
        self.step = "create a disposable run"
        self.url = None
        self.html = {}
        self.page.on("response", self._resource)
        try:
            response = self.context.request.post(f"{host}/runs", data={"scenario": scenario, "request": prompt})
            require(response.ok, f"POST /runs returned {response.status}")
            created = response.json()
            self.id = created["runId"]
            self.url = urljoin(host, created["url"])
            require(urlsplit(self.url).netloc == urlsplit(host).netloc and
                    urlsplit(self.url).path == f"/runs/{self.id}", "watch URL does not identify created run")
            self.proof["runId"] = self.id
            require(created.get("state") != "failed", "target discovery failed")
            self.page.goto(self.url)
            self.frame = self.page.frame_locator('[data-testid="widget"]')
            self.page.get_by_test_id("composer").fill(prompt)
            self.page.get_by_test_id("send").click()
        except Exception as error:
            self.proof["error"] = str(error)
            self.save("failed")
            self.context.close()
            raise

    def _resource(self, response):
        if response.request.resource_type == "document" and response.frame.parent_frame:
            self.html[response.url] = hashlib.sha256(response.body()).hexdigest()

    def events(self):
        response = self.context.request.get(self.url + "/events")
        require(response.ok, "could not read host timeline")
        rows = response.json()
        require(all(row["runId"] == self.id for row in rows), "foreign run in timeline")
        seq = [row["seq"] for row in rows]
        require(seq == sorted(set(seq)), "timeline sequence missing order or uniqueness")
        return rows

    def until(self, label, predicate, seconds=None):
        self.step = label
        deadline = time.monotonic() + (self.timeout if seconds is None else seconds)
        while True:
            value = predicate()
            if value:
                self.proof["checks"][label] = value
                self.save("running")
                return value
            if time.monotonic() >= deadline:
                raise CheckFailed(label)
            self.page.wait_for_timeout(250)

    def initialized(self):
        def observed():
            rows = self.events()
            ready = next((e for e in rows if e["kind"] == "widget.ready"), None)
            if not ready:
                if any(e["kind"] in {"assistant.error", "assistant.finished"} for e in rows) and not any(
                        e["kind"] == "widget.published" for e in rows):
                    self.proof["assistantToolCalls"] = [e["data"]["name"] for e in rows if e["kind"] == "tool.call"]
                    raise CheckFailed("assistant turn ended before publishing a panel")
                return
            elem = self.page.get_by_test_id("widget")
            expect(elem).to_be_visible()
            sandbox = elem.get_attribute("sandbox")
            require(sandbox is not None and "allow-scripts" in sandbox.split() and
                    "allow-same-origin" not in sandbox.split(), "expected an opaque script-enabled sandbox")
            init = [e for e in rows if e["kind"] == "bridge.request" and e["data"]["method"] == "ui/initialize"]
            acks = [e for e in rows if e["kind"] == "bridge.ack" and e["data"]["method"] == "ui/initialize"]
            require(any(a["data"]["requestSeq"] == q["seq"] < a["seq"] < ready["seq"]
                        for q in init for a in acks), "initialized without matched handshake")
            source = elem.evaluate("element => element.src")
            digest = self.html.get(source)
            require(digest, "did not capture the active iframe document response")
            return {"uri": ready["data"]["uri"], "sandbox": sandbox, "seq": ready["seq"], "sha256": digest}
        return self.until("registered panel initialized", observed)

    def screenshot(self, label):
        name = self.id + "-" + label + ".png"
        self.page.screenshot(path=self.output / name)
        self.proof.setdefault("screenshots", []).append(name)

    def save(self, status):
        self.proof.update(status=status, checkpoint=self.step)
        (self.output / (getattr(self, "id", "startup") + ".json")).write_text(
            json.dumps(self.proof, indent=2) + "\n")

    def finish(self, status):
        if status == "failed":
            self.proof["firstFailedCheck"] = self.step
            relevant = {"tool.call", "tool.error", "assistant.error", "assistant.delegation.completed",
                        "bridge.error", "assistant.finished", "widget.ready", "assistant.backend.started"}
            try:
                rows = self.events()
            except Exception:
                rows = []
            self.proof["recentEvents"] = [
                {"seq": e["seq"], "kind": e["kind"], **{k: e["data"][k] for k in
                    ("name", "ok", "count", "reason", "message", "cliVersion") if k in e["data"]}}
                for e in rows if e["kind"] in relevant and e["data"].get("name") != "taste.status"
            ][-12:]
        try:
            self.screenshot(status)
        finally:
            self.save(status)


def calls(rows, name, caller):
    return [e for e in rows if e["kind"] == "tool.call" and e["data"].get("name") == name and
            e["data"].get("caller") == caller]


def result(rows, call):
    return next((e["data"]["result"].get("structuredContent") for e in rows
                 if e["kind"] == "tool.result" and e["data"].get("callSeq") == call["seq"]
                 and not e["data"].get("isError")), None)


def model_evidence(rows, call):
    """Tie an assistant-issued call to the recorded live backend and its discovered catalog."""
    prior = [e for e in rows if e["seq"] < call["seq"]]
    backend = next((e["data"] for e in reversed(prior) if e["kind"] == "assistant.backend.started"), {})
    turn = backend.get("turnId")
    require(turn and backend.get("backend") and (backend.get("provider") or backend.get("providerThreadId")) and any(
        e["kind"] == "assistant.mcp.tools_list" and e["data"]["turnId"] == turn and
        call["data"]["name"] in e["data"]["names"] for e in prior),
        "missing backend or model-side tool discovery for assistant call")
    proof = {k: backend[k] for k in ("provider", "backend", "cliVersion", "providerThreadId") if k in backend}
    if "providerThreadId" in proof:
        started = next((e["data"] for e in reversed(prior) if e["kind"] == "assistant.provider.turn_started"), {})
        require(started.get("providerThreadId") == proof["providerThreadId"] and started.get("providerTurnId"),
                "missing provider turn on the original backend thread")
        proof["providerTurnId"] = started["providerTurnId"]
    return proof
