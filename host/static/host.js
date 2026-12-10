"use strict";
const runPath = location.pathname;
const el = id => document.getElementById(id);
let cursor = 0;
let active = null;
let reportsNotifications = false;

function node(tag, cls, text) {
  const value = document.createElement(tag);
  value.className = cls;
  value.textContent = text;
  return value;
}
function badge(id, text, state) {
  el(id).textContent = text;
  el(id).dataset.state = state;
}
function showError(message) {
  el("error").hidden = false;
  el("error").textContent = message;
}
async function api(path, payload) {
  const options = payload === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
  };
  const res = await fetch(runPath + path, options);
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error || "Run host returned HTTP " + res.status);
  return json;
}
function drawEvent(event) {
  const d = event.data;
  const panel = el("panel");
  if (event.kind === "widget.published") panel.dataset.published = "true";
  if (event.kind === "chat.message") {
    const log = el("messages");
    const follow = log.scrollHeight - log.scrollTop - log.clientHeight < 100;
    log.querySelector(":scope > .empty-state")?.remove();
    const row = node("article", "message", "");
    row.dataset.role = d.role;
    row.append(node("div", "message-role", d.role === "assistant" ? "Assistant" : d.source === "widget" ? "Plugin panel" : "You"),
               node("p", "message-content", d.content));
    row.dataset.seq = event.seq;
    const parent = Number.isSafeInteger(d.userMessageSeq) && log.querySelector('[data-seq="' + d.userMessageSeq + '"]');
    if (parent) {
      const anchor = parent.nextElementSibling === panel && panel.dataset.published ? panel : parent;
      anchor.after(row);
    } else if (panel.parentElement === log && !panel.dataset.published) {
      panel.before(row);
    } else {
      log.append(row);
    }
    if (follow) log.scrollTop = log.scrollHeight;
  }
  const detail = [d.caller, d.method || d.name || d.message || d.uri || d.source, d.isError ? "Failed" : ""].filter(Boolean).join(" · ");
  const row = node("li", "event", "");
  row.dataset.kind = event.kind;
  row.append(node("span", "event-seq", String(event.seq).padStart(3, "0")),
             node("span", "event-kind", event.kind), node("span", "event-detail", detail));
  el("events").prepend(row);
  // The full append-only trace remains available through the run events API.
  if (el("events").children.length > 150) el("events").lastElementChild.remove();
  el("latest-event").textContent = "Latest: " + event.kind;
  el("event-count").textContent = event.seq + " events";
  if (["assistant.error", "widget.error", "target.error", "bridge.error", "bridge.unsupported"].includes(event.kind)) {
    if (event.kind === "widget.error") badge("panel-status", "Panel error", "failed");
    showError(d.message || "Unsupported host method: " + d.method);
  }
}
function post(panel, data) {
  if (panel === active) panel.frame.contentWindow.postMessage({jsonrpc: "2.0", ...data}, "*");
}
function deliver(panel) {
  if (panel.phase !== "ready") return;
  for (const model of panel.queue.splice(0)) {
    post(panel, {method: "ui/notifications/tool-input", params: model.input});
    post(panel, {method: "ui/notifications/tool-result", params: model.result});
    if (reportsNotifications) api("/notified", {revision: model.revision}).catch(e => showError(e.message));
  }
}
function mount(model) {
  el("panel").dataset.published = "true";
  if (active?.model.uri === model.uri) {
    active.model = model;
    active.queue.push(model);
    deliver(active);
    return;
  }
  if (active) {
    clearTimeout(active.timeout);
    active.frame.remove();
  }
  const frame = document.createElement("iframe");
  frame.dataset.testid = "widget";
  frame.title = "Connected plugin panel";
  frame.setAttribute("sandbox", "allow-scripts");
  frame.src = runPath + "/widget?uri=" + encodeURIComponent(model.uri);
  const panel = {frame, model, queue: [model], phase: "opening", ready: null};
  active = panel;
  el("panel-empty").hidden = true;
  badge("panel-status", "Connecting", "loading");
  document.querySelector(".panel-body").append(frame);
  panel.timeout = setTimeout(() => {
    if (active === panel && panel.phase !== "ready") {
      badge("panel-status", "Handshake timed out", "failed");
      api("/panel-error", {message: "Panel did not complete initialization within 15 seconds", uri: model.uri}).catch(e => showError(e.message));
    }
  }, 15000);
}
window.addEventListener("message", async event => {
  const panel = active;
  const msg = event.data;
  if (!panel || event.source !== panel.frame.contentWindow || event.origin !== "null" ||
      msg?.jsonrpc !== "2.0" || typeof msg.method !== "string") return;
  const hasId = typeof msg.id === "string" || Number.isSafeInteger(msg.id);
  try {
    if (msg.method === "ui/initialize" && hasId && panel.phase === "opening") {
      panel.phase = "initializing";
      const reply = await api("/bridge", msg);
      panel.phase = reply.error ? "error" : "negotiated";
      post(panel, {id: msg.id, ...reply});
    } else if (msg.method === "ui/notifications/initialized" && !hasId && panel.phase === "negotiated") {
      panel.phase = "acknowledging";
      panel.ready = api("/bridge", msg);
      await panel.ready;
      if (panel !== active) return;
      panel.phase = "ready";
      clearTimeout(panel.timeout);
      badge("panel-status", "Connected", "ready");
      deliver(panel);
    } else {
      if (panel.phase === "acknowledging") await panel.ready;
      if (panel.phase !== "ready" || msg.method === "ui/initialize") throw new Error("Invalid bridge handshake sequence");
      if (!hasId && !msg.method.includes("/notifications/")) throw new Error("Request requires a JSON-RPC ID");
      const reply = await api("/bridge", msg);
      if (hasId) post(panel, {id: msg.id, ...reply});
    }
  } catch (e) {
    if (hasId) post(panel, {id: msg.id, error: {code: -32000, message: e.message}});
    showError(e.message);
  }
});

async function poll() {
  try {
    const state = await api("/state?after=" + cursor);
    el("request").textContent = state.request;
    el("scenario").textContent = state.scenario;
    el("run-id").textContent = "Run " + state.runId;
    document.title = "Plugin Diagnoser · " + state.runId.slice(0, 8);
    badge("status", state.handoffOnly ? "Handoff probe" : {ready: "Ready for input", failed: "Failed", responding: "Responding"}[state.state],
          state.state === "responding" ? "running" : state.state);
    for (const event of state.events) {
      drawEvent(event);
      cursor = event.seq;
    }
    reportsNotifications = Array.isArray(state.panels);
    for (const panel of state.panels ?? (state.panel ? [state.panel] : [])) mount(panel);
  } catch (e) {
    showError(e.message);
  } finally {
    setTimeout(poll, 400);
  }
}
for (const link of document.querySelectorAll('a[href="#timeline"]')) {
  link.addEventListener("click", () => {
    el("timeline").open = true;
    el("timeline").focus();
  });
}
if (location.hash === "#timeline") el("timeline").open = true;
const layoutToggle = el("panel-layout-toggle");
function setPanelLayout(side) {
  document.body.dataset.panelLayout = side ? "side" : "inline";
  layoutToggle.textContent = side ? "Return to chat" : "Open in side pane";
}
if (layoutToggle) {
  setPanelLayout(false);
  layoutToggle.addEventListener("click", () => setPanelLayout(document.body.dataset.panelLayout !== "side"));
}
const form = document.querySelector(".composer");
const composer = form.querySelector("textarea");
const send = form.querySelector("button");
function resizeComposer() {
  composer.style.height = "auto";
  composer.style.height = "min(" + (composer.scrollHeight + composer.offsetHeight - composer.clientHeight) + "px, 8rem)";
}
composer.addEventListener("input", resizeComposer);
resizeComposer();
form.addEventListener("submit", async event => {
  event.preventDefault();
  if (send.disabled || !composer.value.trim()) return;
  const content = composer.value;
  send.disabled = true;
  try {
    await api("/messages", {content});
    if (composer.value === content) {
      composer.value = "";
      resizeComposer();
    }
  } catch (e) { showError(e.message); }
  finally { send.disabled = false; composer.focus(); }
});
composer.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    form.requestSubmit();
  }
});
badge("panel-status", "Waiting", "pending");
poll();
