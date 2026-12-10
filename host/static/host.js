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
// Host turns are serialized. Widget traffic can interleave with a turn.
let activity = null;
const calls = new Map();
const activityBar = node("div", "activity-bar", "");
const activityStatus = node("span", "activity-status", "");
activityStatus.setAttribute("role", "status");
const viewReply = node("button", "view-reply", "View reply");
viewReply.type = "button";
viewReply.hidden = true;
activityBar.append(activityStatus, viewReply);
document.querySelector(".composer").before(activityBar);
viewReply.addEventListener("click", () => {
  const replies = el("messages").querySelectorAll('.message[data-role="assistant"]');
  replies[replies.length - 1]?.scrollIntoView({block: "center"});
});

function progress(text) {
  activityStatus.textContent = text;
  activity.summary.textContent = text;
}
function assistantEvent(event) {
  const d = event.data;
  if (event.kind === "assistant.started") {
    const box = document.createElement("details");
    box.className = "turn-activity";
    box.open = true;
    const summary = node("summary", "", "");
    box.append(summary);
    el("messages").querySelector('[data-seq="' + d.userMessageSeq + '"]')?.after(box);
    activity = {box, summary, count: 0, userSeq: d.userMessageSeq};
    calls.clear();
    activityBar.dataset.state = "working";
    viewReply.hidden = true;
    progress("Assistant is working…");
    return;
  }
  if (!activity) return;
  if (event.kind === "tool.call" && d.caller === "assistant") {
    const item = document.createElement("details");
    const title = node("summary", "", d.name + " · running");
    const input = node("pre", "", "Input\n" + JSON.stringify(d.arguments, null, 2));
    item.append(title, input);
    activity.box.append(item);
    calls.set(event.seq, {item, title});
    activity.count++;
    progress("Calling " + d.name + "…");
  } else if (["tool.result", "tool.error"].includes(event.kind) && calls.has(d.callSeq)) {
    const {item, title} = calls.get(d.callSeq);
    const failed = d.isError || event.kind === "tool.error";
    title.textContent = d.name + (failed ? " · failed" : " · returned");
    const result = d.result || {};
    const output = d.message || {
      content: (result.content || []).map(part => part.type === "text" ? part.text : "[" + part.type + "]"),
      structuredContent: result.structuredContent
    };
    const detail = node("pre", "", "");
    item.append(detail);
    const render = () => { if (item.open) detail.textContent = "Output\n" + JSON.stringify(output, null, 2); };
    item.addEventListener("toggle", render);
    render();
    progress("Assistant is working · " + title.textContent);
  } else if (event.kind === "assistant.delegation.started" || event.kind === "assistant.delegation.completed") {
    const label = d.count + " " + d.role + (d.count === 1 ? "" : "s");
    const state = event.kind.endsWith("started") ? "working" : d.ok ? "finished" : "returned an error";
    activity.box.append(node("p", "", label + " · " + state));
    progress("Assistant is working · " + label + " " + state);
  } else if (event.kind === "assistant.commentary" && d.text) {
    activity.box.before(node("p", "turn-commentary", d.text));
  } else if (event.kind === "assistant.finished" || event.kind === "assistant.error") {
    const failed = event.kind === "assistant.error";
    activityBar.dataset.state = failed ? "failed" : "finished";
    activity.summary.textContent = (failed ? "Assistant stopped" : "Assistant activity") +
      (activity.count ? " · " + activity.count + " tool call" + (activity.count === 1 ? "" : "s") : "");
    activityStatus.textContent = failed ? "Assistant stopped · " + d.message : "Assistant replied";
    viewReply.hidden = failed;
    if (!activity.count && activity.box.childElementCount === 1 && !failed) activity.box.remove();
    activity = null;
    calls.clear();
  }
}
function drawEvent(event) {
  assistantEvent(event);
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
      let anchor = activity?.userSeq === d.userMessageSeq ? activity.box : parent;
      if (anchor.nextElementSibling === panel && panel.dataset.published) anchor = panel;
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
    // Older run histories contain resize hints classified as unsupported.
    if (event.kind !== "bridge.unsupported" || d.method !== "ui/notifications/size-changed") {
      showError(d.message || "Unsupported host method: " + d.method);
    }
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
function revealInlinePanel() {
  if (document.body.dataset.panelLayout !== "inline") return;
  const transcript = el("messages");
  const panel = el("panel");
  const windowBox = transcript.getBoundingClientRect();
  const widgetBox = panel.getBoundingClientRect();
  if (widgetBox.bottom > windowBox.bottom) transcript.scrollTop += widgetBox.bottom - windowBox.bottom;
  else if (widgetBox.top < windowBox.top) transcript.scrollTop += widgetBox.top - windowBox.top;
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
  delete el("panel").dataset.contentHeight;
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
  revealInlinePanel();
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
  if (!hasId && msg.method === "ui/notifications/size-changed") {
    const height = msg.params?.height;
    if (Number.isFinite(height) && height > 0) {
      el("panel").style.setProperty("--widget-content-height", Math.ceil(height) + "px");
      el("panel").dataset.contentHeight = "true";
    }
    return;
  }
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
    syncComposerModel(state);
    el("request").textContent = state.request;
    const title = state.scenario.replace(/[-_]+/g, " ").replace(/\b\w/g, c => c.toUpperCase());
    el("topic").textContent = title;
    el("scenario").textContent = title;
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
  layoutToggle.addEventListener("click", () => {
    setPanelLayout(document.body.dataset.panelLayout !== "side");
    revealInlinePanel();
  });
}
const form = document.querySelector(".composer");
const composer = form.querySelector("textarea");
const send = form.querySelector('[data-testid="send"]');
const modelSelect = el("composer-model");
let catalogKey = null;
let draftModel = null;

function syncComposerModel(state) {
  const options = state.modelOptions;
  const supported = !state.handoffOnly && Array.isArray(options) && options.length > 0;
  modelSelect.parentElement.hidden = !supported;
  if (!supported) {
    draftModel = null;
    return;
  }
  const key = JSON.stringify(options);
  if (key !== catalogKey) {
    const entries = options.map(model => new Option(model.label, model.id));
    if (!entries.some(option => option.value === "")) {
      entries.unshift(new Option("Configured default", ""));
    }
    modelSelect.replaceChildren(...entries);
    catalogKey = key;
  }
  const selected = state.selectedModel || "";
  if (draftModel === selected || !Array.from(modelSelect.options).some(option => option.value === draftModel)) {
    draftModel = null;
  }
  const value = draftModel ?? selected;
  if (modelSelect.value !== value) modelSelect.value = value;
}
modelSelect.addEventListener("change", () => { draftModel = modelSelect.value; });

const actions = form.querySelector(".composer-actions");
actions.addEventListener("keydown", event => {
  if (event.key === "Escape" && actions.open) {
    actions.open = false;
    actions.querySelector("summary").focus();
  }
});
actions.addEventListener("click", event => {
  if (event.target.closest("a")) actions.open = false;
});
actions.addEventListener("focusout", event => {
  if (!actions.contains(event.relatedTarget)) actions.open = false;
});
document.addEventListener("pointerdown", event => {
  if (actions.open && !actions.contains(event.target)) actions.open = false;
});
function resizeComposer() {
  send.hidden = !composer.value.trim();
  composer.style.height = "auto";
  composer.style.height = "min(" + (composer.scrollHeight + composer.offsetHeight - composer.clientHeight) + "px, 8rem)";
}
new ResizeObserver(() => {
  // The mobile dock reserves room for the composer, including a multiline draft.
  document.documentElement.style.setProperty("--composer-height", form.offsetHeight + "px");
}).observe(form);
composer.addEventListener("input", resizeComposer);
resizeComposer();
form.addEventListener("submit", async event => {
  event.preventDefault();
  if (send.disabled || !composer.value.trim()) return;
  const content = composer.value;
  send.disabled = true;
  try {
    const message = {content};
    if (!modelSelect.parentElement.hidden) message.model = modelSelect.value;
    await api("/messages", message);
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
