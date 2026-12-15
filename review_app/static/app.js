"use strict";

const $ = (selector) => document.querySelector(selector);
const state = {view: "review", filter: "pending", items: [], nextCursor: null, current: null, dirty: false, busy: false, uncertain: null, loadToken: 0};
const labels = {pending: "Pending review", approved: "Approved", rejected: "Rejected"};

function node(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}
function date(value) {
  if (!value) return "Unknown";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "Unknown" : parsed.toLocaleString("en-GB", {timeZone: "UTC", day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit"}) + " UTC";
}
function notice(message, error = false, uncertain = false) {
  $("#notice").hidden = !message;
  $("#notice").classList.toggle("error", error);
  $("#notice").setAttribute("role", error ? "alert" : "status");
  $("#notice-text").textContent = message;
  $("#retry-action").hidden = !uncertain;
  $("#reload-action").hidden = !error || !state.current;
}
async function api(url, options = {}) {
  let response;
  try { response = await fetch(url, {cache: "no-store", ...options}); }
  catch (_) { const error = new Error("The server did not confirm the request. Your text is still here."); error.uncertain = options.method === "POST"; throw error; }
  let payload;
  try { payload = await response.json(); }
  catch (_) { const error = new Error("The server response could not be read. Reload or retry the same action."); error.uncertain = options.method === "POST"; throw error; }
  if (!response.ok) {
    const error = new Error(payload.error?.message || "The request could not be completed.");
    error.code = payload.error?.code;
    error.uncertain = options.method === "POST" && response.status >= 500;
    if (payload.error?.details?.fields) error.message += " " + payload.error.details.fields.map((field) => field.field.replace("body.content.", "") + ": " + field.message).join("; ");
    throw error;
  }
  return payload;
}
function canLeave() {
  if (state.busy) return false;
  return !(state.dirty || state.uncertain) || window.confirm("Discard unsaved text and reload the saved record? If an action was not confirmed, its result will be checked on reload.");
}
async function totals() {
  const {data} = await api("/api/v1/workspace");
  for (const name of ["pending", "approved", "rejected"]) $("#count-" + name).textContent = data.counts[name];
  $("#reviewer-name").textContent = data.reviewer.name;
  $("#sample-badge").hidden = !data.synthetic_only;
  $("#analysis-summary").textContent = `${data.total} proposals · ${data.completed_analyses} completed analyses`;
}
async function loadList(append = false) {
  const token = ++state.loadToken;
  const url = state.view === "timeline" ? "/api/v1/timeline" : state.view === "history" ? "/api/v1/history" : "/api/v1/candidates?state=" + state.filter;
  const cursor = append && state.nextCursor ? (url.includes("?") ? "&" : "?") + "cursor=" + encodeURIComponent(state.nextCursor) : "";
  const result = await api(url + cursor);
  if (token !== state.loadToken) return;
  state.items = append ? state.items.concat(result.data) : result.data;
  state.nextCursor = result.meta.next_cursor;
  renderList();
  if (!append && !state.items.some((item) => item.id === state.current?.id)) {
    state.current = null;
    if (state.items.length) await select(state.items[0].id, true);
    else renderEmpty();
  }
}
function renderList() {
  const list = $("#candidate-list"); list.replaceChildren();
  for (const item of state.items) {
    const card = node("button", "candidate-card" + (item.id === state.current?.id ? " active" : ""));
    card.type = "button"; card.dataset.id = item.id;
    card.setAttribute("aria-pressed", String(item.id === state.current?.id));
    const kicker = node("div", "card-kicker");
    kicker.append(node("span", "", item.repo_id), node("span", "", item.analysed_revision.slice(0, 7)));
    const footer = node("div", "card-footer"); footer.append(node("i", "status-dot " + item.review_state), node("span", "", labels[item.review_state]));
    card.append(kicker, node("span", "card-title", item.title), footer);
    if (state.view === "timeline") card.append(node("p", "timeline-time", "Source: " + date(item.source_time)), node("p", "timeline-time", "Reviewed: " + date(item.reviewed_at)));
    card.addEventListener("click", () => select(item.id)); list.append(card);
  }
  if (!state.items.length) list.append(node("p", "queue-empty", state.view === "history" ? "No approved records yet." : "No candidates in this view."));
  $("#load-more").hidden = !state.nextCursor;
}
function renderEmpty() {
  const box = node("div", "empty-detail");
  box.append(node("span", "empty-mark", "↗"), node("h2", "", state.view === "history" ? "A history you can trace" : "The inbox is clear"),
    node("p", "", state.view === "history" ? "Approve a proposal in the review inbox to add it here, with its sources and review record." : "Choose another filter or refresh to check for saved candidates."));
  $("#detail").replaceChildren(box);
}
async function select(id, force = false) {
  if (!force && !canLeave()) return;
  const token = ++state.loadToken;
  try {
    const {data} = await api("/api/v1/candidates/" + encodeURIComponent(id));
    if (token !== state.loadToken) return;
    state.current = data; state.dirty = false; state.uncertain = null;
    notice(""); renderList(); renderDetail();
    if (state.view === "timeline" && typeof renderGraph === "function") renderGraph();
  } catch (error) { notice(error.message, true); }
}
function disclosure(title, content, open = false) {
  const details = node("details", "disclosure"); details.open = open;
  details.append(node("summary", "", title));
  const body = node("div", "disclosure-body"); body.append(content); details.append(body); return details;
}
function renderDetail() {
  const item = state.current, terminal = item.review_state !== "pending";
  const detail = $("#detail"); detail.replaceChildren();
  const heading = node("header", "detail-heading"), kicker = node("div", "detail-kicker");
  kicker.append(node("span", "record-label", "PROPOSAL / VERSION " + item.version), node("span", "badge " + item.review_state, labels[item.review_state]));
  const source = node("div", "source-line");
  source.append(node("span", "", item.repo_id), node("code", "", item.branch), node("span", "", "· Source time: " + date(item.source_time)));
  heading.append(kicker, node("h2", "", item.title), source); detail.append(heading);
  const body = node("div", "detail-body"), edit = node("section", "edit-section");
  edit.append(node("h3", "section-label", "Your review"));
  const form = node("form"); form.id = "review-form";
  for (const [field, label, tag] of [["title", "Title", "input"], ["description", "What changed", "textarea"], ["reason", "Why it changed", "textarea"]]) {
    const wrapper = node("div", "field"), fieldLabel = node("label", "", label); fieldLabel.htmlFor = "edit-" + field;
    const human = item.field_origins[field] === "human_edit";
    fieldLabel.append(node("span", "origin" + (human ? " human" : ""), human ? "Human edit" : "AI proposal"));
    const input = node(tag); input.id = "edit-" + field; input.name = field; input.disabled = terminal;
    input.value = field === "reason" ? item.current_content.reason.text || "" : item.current_content[field];
    input.maxLength = field === "title" ? 240 : 20000; input.required = field !== "reason";
    if (field === "title") input.type = "text";
    if (field === "reason") input.placeholder = "Leave blank when the historical reason is unknown.";
    input.addEventListener("input", () => { state.dirty = true; $("#action-hint").textContent = "Unsaved changes"; });
    wrapper.append(fieldLabel);
    if (field === "reason" && item.current_content.reason.status === "unknown") wrapper.append(node("div", "unknown-note", "Reason not documented in the source"));
    if (field === "reason" && item.current_content.reason.status === "reviewer_supplied") wrapper.append(node("div", "unknown-note", "Reviewer-supplied explanation"));
    wrapper.append(input);
    if (field === "reason") wrapper.append(node("p", "field-help", "Your explanation stays labelled as a human addition. Approval does not make it original source evidence."));
    form.append(wrapper);
  }
  form.addEventListener("submit", (event) => { event.preventDefault(); persistReview("save"); });
  edit.append(form);
  const original = node("div");
  for (const [label, value] of [["Title", item.original_proposal.title], ["Description", item.original_proposal.description], ["Reason", item.original_proposal.reason.text || "Unknown — no documented reason"]]) {
    const row = node("div", "original-item"); row.append(node("strong", "", label), node("p", "", value)); original.append(row);
  }
  const originalBox = disclosure("Original AI proposal · preserved", original, true); originalBox.id = "original-proposal"; edit.append(originalBox);
  const sourceCol = node("section", "source-column"); sourceCol.append(node("h3", "section-label", "Source evidence"));
  if (item.synthetic) sourceCol.append(node("p", "synthetic-source", "Synthetic examples for demonstration; no real project history was analysed."));
  for (const evidence of item.evidence) {
    const card = node("div", "evidence-card"), top = node("div", "evidence-top");
    let label = evidence.locator.path || evidence.locator.url || evidence.id;
    if (evidence.kind === "document" && Array.isArray(evidence.locator.lines) && evidence.locator.lines.length === 2) {
      label += ` · lines ${evidence.locator.lines[0]}\u2013${evidence.locator.lines[1]}`;
    }
    top.append(node("strong", "", label), node("span", "", evidence.kind.replaceAll("_", " ")));
    card.append(top, node("pre", "evidence-code", evidence.content ?? "Source text unavailable."));
    if (evidence.limitation) card.append(node("div", "evidence-limit", evidence.availability + ": " + evidence.limitation));
    const meta = node("div", "evidence-meta");
    meta.append(node("span", "", "Exact source revision"), node("code", "", evidence.revision || "Unversioned export"), node("p", "", "Source time: " + date(evidence.source_time)));
    card.append(meta); sourceCol.append(card);
  }
  const analysis = node("dl", "analysis-grid");
  const config = item.analysis.analysis_config;
  for (const [label, value] of [["Repository", item.repo_id], ["Branch", item.branch], ["Revision", item.analysed_revision], ["Analysed at", date(item.analysis.analysed_at)], ["Model", config.requested_model], ["Prompt", config.prompt_version], ["Analysis key", item.analysis.analysis_key]]) {
    analysis.append(node("dt", "", label), node("dd", "", value || "Unknown"));
  }
  sourceCol.append(disclosure("Analysis provenance", analysis));
  const raw = node("pre", "raw-output", item.original_ai_output); sourceCol.append(disclosure("Original model output", raw));
  const log = node("div"); log.id = "review-log"; renderEvents(log, item.review_page.items);
  const logBox = disclosure("Review log", log, item.review_page.items.length > 0); sourceCol.append(logBox);
  if (item.review_page.next_before_version) addOlderButton(log, item.review_page.next_before_version);
  body.append(edit, sourceCol); detail.append(body);
  const actions = node("footer", "review-actions");
  const hint = node("span", "action-hint", "Saving does not publish this record."); hint.id = "action-hint"; actions.append(hint);
  if (!terminal) {
    for (const [action, label, css] of [["save", "Save edits", ""], ["reject", "Reject", "reject"], ["approve", "Approve decision", "primary"]]) {
      const button = node("button", "button " + css, label); button.type = "button"; button.dataset.action = action;
      button.addEventListener("click", () => persistReview(action)); actions.append(button);
    }
  } else {
    hint.hidden = true;
    const latest = item.review_page.items[0];
    actions.append(node("p", "terminal-note", `${labels[item.review_state]}${latest ? " by " + latest.reviewer_name + " · Review time: " + date(latest.reviewed_at) : ""}. This review is read-only.`));
  }
  detail.append(actions);
}
function renderEvents(container, events) {
  if (!events.length && !container.children.length) container.append(node("p", "field-help", "No review has been recorded yet."));
  for (const event of events) {
    const row = node("div", "review-event");
    row.append(node("strong", "", `${event.reviewer_name} · ${event.action === "save" ? "Saved edits" : labels[event.resulting_state]} · v${event.resulting_version}`),
      node("p", "", date(event.reviewed_at)), node("p", "", "Declared demo identity · " + (event.changed_fields.length ? "Changed: " + event.changed_fields.join(", ") : "Content unchanged")));
    const snapshot = node("details", "event-snapshot"); snapshot.append(node("summary", "", "Inspect review snapshot"), node("pre", "", JSON.stringify(event.content_snapshot, null, 2))); row.append(snapshot);
    container.append(row);
  }
}
function addOlderButton(log, before) {
  const button = node("button", "history-more", "Load older reviews");
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const {data} = await api(`/api/v1/candidates/${encodeURIComponent(state.current.id)}/reviews?before_version=${before}`);
      button.remove(); renderEvents(log, data.items);
      if (data.next_before_version) addOlderButton(log, data.next_before_version);
    } catch (error) { notice(error.message, true); button.disabled = false; }
  }); log.append(button);
}
function setBusy(value) {
  state.busy = value;
  document.querySelectorAll("[data-action]").forEach((button) => button.disabled = value || Boolean(state.uncertain));
  document.querySelectorAll("#review-form input, #review-form textarea").forEach((field) => field.disabled = value || Boolean(state.uncertain) || state.current?.review_state !== "pending");
  $("#retry-action").disabled = value;
}
async function persistReview(action, retry = false) {
  if (state.busy || !state.current || (!retry && state.uncertain)) return;
  if (!retry && !$("#review-form").reportValidity()) return;
  const current = state.current;
  const request = retry ? state.uncertain : {id: current.id, body: {
    expected_version: current.version, mutation_id: crypto.randomUUID(), action,
    content: {title: $("#edit-title").value, description: $("#edit-description").value,
      reason: {text: $("#edit-reason").value || null, evidence_ids: current.current_content.reason.evidence_ids}, evidence_ids: current.current_content.evidence_ids}
  }};
  setBusy(true);
  let committed = false;
  try {
    await api(`/api/v1/candidates/${encodeURIComponent(request.id)}/reviews`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(request.body)});
    committed = true;
    state.uncertain = null; state.dirty = false;
    // Keep the reviewed record visible until the user selects another proposal.
    const {data} = await api("/api/v1/candidates/" + encodeURIComponent(request.id));
    state.current = data; renderDetail();
    await totals();
    const url = state.view === "history" ? "/api/v1/history" : "/api/v1/candidates?state=" + state.filter;
    const list = await api(url); state.items = list.data; state.nextCursor = list.meta.next_cursor; renderList();
    const message = request.body.action === "save" ? "Edits saved. The proposal is still pending and has not entered approved history." : request.body.action === "approve" ? "Decision approved. It is now available in approved history." : "Proposal rejected. It remains inspectable and is excluded from approved history.";
    notice(message);
  } catch (error) {
    if (error.uncertain || committed) state.uncertain = request;
    notice(committed ? "The review was saved, but the refreshed view could not be loaded. Retry the same action or reload latest." : error.message, true, Boolean(state.uncertain));
  } finally { setBusy(false); }
}
async function changeView(view, filter = "pending") {
  if (!canLeave()) return;
  ++state.loadToken;
  state.view = view; state.filter = filter; state.current = null; state.dirty = false; state.uncertain = null;
  const history = view === "history", timeline = view === "timeline", auxiliary = ["questions", "tasks"].includes(view);
  const titles = {review: "Decision review", history: "Approved history", timeline: "Decision timeline", questions: "Questions & evidence", tasks: "Tasks & coverage"};
  for (const name of Object.keys(titles)) { $("#nav-" + name).classList.toggle("active", name === view); $("#nav-" + name).setAttribute("aria-current", name === view ? "page" : "false"); }
  $("#page-title").textContent = titles[view];
  $("#page-description").textContent = timeline ? "Approved records ordered by earliest linked commit time. Undated records appear last; source time is not a verified decision date." : history ? "Reviewed decisions with their original sources and preserved review records." : auxiliary ? "Explore saved decisions and the state of source updates." : "Check the evidence, refine the proposal, and decide what enters the history.";
  $("#breadcrumb").textContent = $("#queue-title").textContent = view === "review" ? "Review inbox" : titles[view];
  $("#filters").hidden = history || timeline;
  $(".workbench").hidden = auxiliary;
  $("#timeline-graph").hidden = !timeline;
  if (timeline) loadGraph();
  $("#questions-panel").hidden = view !== "questions";
  $("#tasks-panel").hidden = view !== "tasks";
  document.querySelectorAll("[data-state]").forEach((button) => { const active = button.dataset.state === filter; button.classList.toggle("selected", active); button.setAttribute("aria-pressed", String(active)); });
  notice(""); renderEmpty();
  try { await totals(); if (auxiliary) await openAuxiliaryView(view); else await loadList(); } catch (error) { notice(error.message, true); }
}
$("#nav-review").addEventListener("click", () => changeView("review"));
$("#nav-history").addEventListener("click", () => changeView("history"));
document.querySelectorAll("[data-filter]").forEach((button) => button.addEventListener("click", () => changeView(button.dataset.filter === "approved" ? "history" : "review", button.dataset.filter)));
document.querySelectorAll("[data-state]").forEach((button) => button.addEventListener("click", () => changeView("review", button.dataset.state)));
$("#refresh").addEventListener("click", () => changeView(state.view, state.filter));
$("#load-more").addEventListener("click", () => loadList(true).catch((error) => notice(error.message, true)));
$("#retry-action").addEventListener("click", () => persistReview(null, true));
$("#reload-action").addEventListener("click", async () => { if (state.current && canLeave()) await select(state.current.id, true); });
window.addEventListener("beforeunload", (event) => { if (state.dirty || state.uncertain || state.taskUncertain) { event.preventDefault(); event.returnValue = ""; } });
changeView("review");
