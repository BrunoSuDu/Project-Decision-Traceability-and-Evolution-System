"use strict";

const $ = (selector) => document.querySelector(selector);
// Wide windows keep the page still and scroll each column; small ones scroll the page itself (same query as app.css).
const fixedLayout = window.matchMedia("(min-width: 761px) and (min-height: 560px)");
const state = {view: "review", filter: "pending", items: [], nextCursor: null, current: null, dirty: false, busy: false, uncertain: null, loadToken: 0, index: 0};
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
function day(value) { const text = date(value); return text === "Unknown" ? text : text.slice(0, text.indexOf(",")); }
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
  $("#analysis-summary").textContent = `${data.completed_analyses} analysed changes produced ${data.total} proposals.`;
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
  const list = $("#candidate-list"), scrolled = list.scrollTop, focused = document.activeElement?.closest?.(".candidate-card")?.dataset.id;
  const mixed = state.view === "review" && state.filter === "all", repositories = new Set(state.items.map((item) => item.repo_id)).size;
  list.replaceChildren();
  for (const item of state.items) {
    const card = node("button", "candidate-card" + (item.id === state.current?.id ? " active" : ""));
    card.type = "button"; card.dataset.id = item.id;
    card.setAttribute("aria-pressed", String(item.id === state.current?.id));
    card.append(node("span", "card-title", item.title));
    // Only what tells records apart: the state where states are mixed, the repository where there are several.
    const footer = node("div", "card-footer");
    if (mixed) footer.append(node("span", "state " + item.review_state, labels[item.review_state]));
    if (state.view !== "timeline") footer.append(node("span", "", item.source_time ? day(item.source_time) : "No source time"));
    if (repositories > 1) footer.append(node("span", "card-repo", item.repo_id));
    if (footer.children.length) card.append(footer);
    if (state.view === "timeline") card.append(node("p", "timeline-time", "Source: " + date(item.source_time)), node("p", "timeline-time", "Reviewed: " + date(item.reviewed_at)));
    card.addEventListener("click", () => openRecord(item.id)); list.append(card);
  }
  if (!state.items.length) list.append(node("p", "queue-empty", state.view === "history" ? "No approved records yet." : "No candidates in this view."));
  $("#load-more").hidden = !state.nextCursor;
  list.scrollTop = scrolled;
  const index = state.items.findIndex((item) => item.id === state.current?.id);
  if (index >= 0) {
    state.index = index;
    const card = list.querySelectorAll(".candidate-card")[index], top = card.offsetTop - list.offsetTop;
    if (top < list.scrollTop) list.scrollTop = top - 8;
    else if (top + card.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = top + card.offsetHeight - list.clientHeight + 8;
  }
  if (focused) list.querySelector(`[data-id="${CSS.escape(focused)}"]`)?.focus({preventScroll: true});
  updateStepper();
}
// A record decided in the inbox has left the pending list; the next one now has its old position.
function neighbour(delta) {
  const listed = state.items.some((item) => item.id === state.current?.id);
  return state.index + (listed ? delta : delta > 0 ? 0 : -1);
}
function updateStepper() {
  const stepper = $("#stepper");
  if (!stepper) return;
  const listed = state.items.some((item) => item.id === state.current?.id), more = Boolean(state.nextCursor);
  $("#step-position").textContent = listed ? `${state.index + 1} of ${state.items.length}${more ? "+" : ""}` : `${state.items.length}${more ? "+" : ""} left`;
  $("#step-previous").disabled = neighbour(-1) < 0;
  const last = neighbour(1) >= state.items.length && !more;
  $("#step-next").disabled = last;
  if ($("#review-next")) $("#review-next").hidden = last;
}
async function step(delta) {
  if (!canLeave()) return;
  try {
    if (neighbour(delta) >= state.items.length && state.nextCursor) await loadList(true);
    const item = state.items[neighbour(delta)];
    if (item) await select(item.id, true);
  } catch (error) { notice(error.message, true); }
}
async function openRecord(id) {
  await select(id);
  if (!fixedLayout.matches && state.current?.id === id) $("#detail").scrollIntoView();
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
    if (state.view === "timeline") renderGraph();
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
  const heading = node("header", "detail-heading");
  const summary = node("div", "source-line");
  if (terminal || state.filter === "all") summary.append(node("span", "state " + item.review_state, labels[item.review_state]));
  summary.append(node("span", "", "Source time: " + date(item.source_time)), node("span", "record-label", "Version " + item.version));
  heading.append(node("h2", "", item.title), summary); detail.append(heading);
  const body = node("div", "detail-body"), edit = node("section", "edit-section");
  const human = (field) => item.field_origins[field] === "human_edit", reason = item.current_content.reason;
  const read = node("div", "read-view");
  const passage = (label, text, note) => {
    const title = node("h3", "", label); if (note) title.append(node("span", "origin human", note));
    read.append(title, text ? node("p", "", text) : node("p", "missing", "Not documented in the source."));
  };
  passage("What changed", item.current_content.description, human("description") ? "Edited by a person" : "");
  passage("Why", reason.text, reason.status === "reviewer_supplied" ? "Added by the reviewer, not in the source" : human("reason") ? "Edited by a person" : "");
  read.append(node("p", "byline", Object.values(item.field_origins).includes("human_edit") ? "Proposed by AI, then edited by a person." : "Proposed by AI."));
  edit.append(read);
  const form = node("form"); form.id = "review-form";
  for (const [field, label, tag] of [["title", "Title", "input"], ["description", "What changed", "textarea"], ["reason", "Why it changed", "textarea"]]) {
    const wrapper = node("div", "field"), fieldLabel = node("label", "", label); fieldLabel.htmlFor = "edit-" + field;
    const input = node(tag); input.id = "edit-" + field; input.name = field; input.disabled = terminal;
    input.value = field === "reason" ? item.current_content.reason.text || "" : item.current_content[field];
    input.maxLength = field === "title" ? 240 : 20000; input.required = field !== "reason";
    if (field === "title") input.type = "text";
    if (field === "reason") input.placeholder = "Leave blank when the historical reason is unknown.";
    input.addEventListener("input", () => { state.dirty = true; $("#action-hint").hidden = false; });
    wrapper.append(fieldLabel);
    wrapper.append(input);
    if (field === "reason") wrapper.append(node("p", "field-help", "A reason you add stays labelled as yours, not as source evidence."));
    form.append(wrapper);
  }
  form.addEventListener("submit", (event) => { event.preventDefault(); persistReview("save"); });
  edit.append(form);
  const original = node("div");
  for (const [label, value] of [["Title", item.original_proposal.title], ["Description", item.original_proposal.description], ["Reason", item.original_proposal.reason.text || "Unknown — no documented reason"]]) {
    const row = node("div", "original-item"); row.append(node("strong", "", label), node("p", "", value)); original.append(row);
  }
  const originalBox = disclosure("Original AI proposal", original); originalBox.id = "original-proposal";
  const records = node("div"); records.append(originalBox);
  const sourceCol = node("section", "source-column"), sourceHead = node("div", "source-head"), cards = [];
  sourceHead.append(node("h3", "section-label", `Source evidence (${item.evidence.length})`)); sourceCol.append(sourceHead);
  if (item.synthetic) sourceCol.append(node("p", "synthetic-source", "Synthetic examples for demonstration; no real project history was analysed."));
  for (const evidence of item.evidence) {
    const card = node("details", "evidence-card"), top = node("summary", "evidence-top");
    card.open = !cards.length || item.evidence.length <= 2; cards.push(card);
    // Closing a long file from its middle would otherwise leave the reader further down the list.
    card.addEventListener("toggle", () => { if (!card.open && card.getBoundingClientRect().top < sourceHead.getBoundingClientRect().bottom) card.scrollIntoView(); });
    let label = evidence.locator.path || evidence.locator.url || (evidence.revision ? "Commit " + evidence.revision.slice(0, 7) : evidence.id);
    if (evidence.kind === "document" && Array.isArray(evidence.locator.lines) && evidence.locator.lines.length === 2) {
      label += ` · lines ${evidence.locator.lines[0]}\u2013${evidence.locator.lines[1]}`;
    }
    const cut = evidence.locator.path ? label.lastIndexOf("/") + 1 : 0, kind = evidence.kind.replaceAll("_", " ");
    top.title = kind; top.append(node("strong", "", label.slice(cut)), node("span", "", evidence.locator.path ? label.slice(0, Math.max(cut - 1, 0)) : kind));
    card.append(top, node("pre", "evidence-code", evidence.content ?? "Source text unavailable."));
    if (evidence.limitation) card.append(node("div", "evidence-limit", evidence.availability + ": " + evidence.limitation));
    const meta = node("div", "evidence-meta");
    meta.append(node("code", "", evidence.revision || "Unversioned export"), node("span", "", "Source time: " + date(evidence.source_time)));
    card.append(meta); sourceCol.append(card);
  }
  if (cards.length > 2) {
    const toggle = node("button", "link-button", "Expand all"); toggle.type = "button";
    toggle.addEventListener("click", () => {
      const open = toggle.textContent === "Expand all";
      for (const card of cards) card.open = open;
      toggle.textContent = open ? "Collapse all" : "Expand all";
    });
    sourceHead.append(toggle);
  }
  const back = node("button", "link-button", "↑ Top"); back.type = "button"; back.hidden = true; sourceHead.append(back);
  back.addEventListener("click", () => { sourceCol.scrollTop = 0; body.scrollTop = 0; });
  for (const box of [sourceCol, body]) box.addEventListener("scroll", () => { back.hidden = Math.max(sourceCol.scrollTop, body.scrollTop) < 160; });
  const analysis = node("dl", "analysis-grid");
  const config = item.analysis.analysis_config;
  for (const [label, value] of [["Repository", item.repo_id], ["Branch", item.branch], ["Revision", item.analysed_revision], ["Analysed at", date(item.analysis.analysed_at)], ["Model", config.requested_model], ["Prompt", config.prompt_version], ["Analysis key", item.analysis.analysis_key]]) {
    analysis.append(node("dt", "", label), node("dd", "", value || "Unknown"));
  }
  const raw = node("pre", "raw-output", item.original_ai_output);
  const log = node("div"); log.id = "review-log"; renderEvents(log, item.review_page.items);
  const logBox = disclosure("Review log", log, item.review_page.items.length > 0);
  records.append(logBox, disclosure("Analysis provenance", analysis), disclosure("Original model output", raw));
  edit.append(disclosure("Original proposal, review log and provenance", records));
  if (item.review_page.next_before_version) addOlderButton(log, item.review_page.next_before_version);
  body.append(edit, sourceCol); detail.append(body);
  const actions = node("footer", "review-actions"), stepper = node("div", "stepper"); stepper.id = "stepper";
  for (const [id, label, mark, delta] of [["step-previous", "Previous record", "‹", -1], ["step-next", "Next record", "›", 1]]) {
    const button = node("button", "", mark); button.type = "button"; button.id = id; button.title = label; button.setAttribute("aria-label", label);
    button.addEventListener("click", () => step(delta)); stepper.append(button);
  }
  const position = node("span", ""); position.id = "step-position"; stepper.insertBefore(position, stepper.lastChild);
  actions.append(stepper);
  if (!terminal) {
    const hint = node("span", "action-hint", "Unsaved changes"); hint.id = "action-hint"; hint.hidden = true; actions.append(hint);
    const toggle = node("button", "button quiet", "Edit"); toggle.type = "button"; toggle.id = "edit-toggle";
    toggle.addEventListener("click", () => {
      if (!detail.classList.contains("editing")) { setEditing(true); $("#edit-description").focus(); }
      else if (!state.dirty || window.confirm("Discard unsaved text?")) { state.dirty = false; renderDetail(); }
    }); actions.append(toggle);
    for (const [action, label, css] of [["save", "Save edits", ""], ["reject", "Reject", "reject"], ["approve", "Approve decision", "primary"]]) {
      const button = node("button", "button " + css, label); button.type = "button"; button.dataset.action = action;
      button.addEventListener("click", () => persistReview(action)); actions.append(button);
    }
  } else {
    const latest = item.review_page.items[0];
    actions.append(node("p", "terminal-note", `${labels[item.review_state]}${latest ? " by " + latest.reviewer_name + " · " + date(latest.reviewed_at) : ""}`));
    if (state.view === "review" && state.filter === "pending") {
      const next = node("button", "button primary", "Review next proposal"); next.type = "button"; next.id = "review-next";
      next.addEventListener("click", () => step(1)); actions.append(next);
    }
  }
  detail.append(actions); setEditing(false); updateStepper();
}
// A record opens as text to read; the form appears only when the reviewer chooses to edit.
function setEditing(on) {
  $("#detail").classList.toggle("editing", on);
  if ($("#edit-toggle")) $("#edit-toggle").textContent = on ? "Cancel" : "Edit";
  if ($("[data-action=save]")) $("[data-action=save]").hidden = !on;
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
  document.querySelectorAll("[data-action], #edit-toggle").forEach((button) => button.disabled = value || Boolean(state.uncertain));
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
// The timeline shows either the map or the records, so neither has to be scrolled past to reach the other.
function showTimelineMode(mode) {
  $("#timeline-graph").hidden = mode !== "map";
  $(".workbench").hidden = mode === "map";
  document.querySelectorAll("[data-mode]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.mode === mode)));
}
async function changeView(view, filter = "pending") {
  if (!canLeave()) return;
  ++state.loadToken;
  state.view = view; state.filter = filter; state.current = null; state.dirty = false; state.uncertain = null;
  const history = view === "history", timeline = view === "timeline", auxiliary = ["questions", "tasks"].includes(view);
  const titles = {review: "Decision review", history: "Approved history", timeline: "Decision timeline", questions: "Questions", tasks: "Source updates"};
  for (const name of Object.keys(titles)) { $("#nav-" + name).classList.toggle("active", name === view); $("#nav-" + name).setAttribute("aria-current", name === view ? "page" : "false"); }
  $("#page-title").textContent = titles[view];
  $("#queue-title").hidden = !(history || timeline);
  $("#filters").hidden = history || timeline;
  $("#timeline-mode").hidden = !timeline;
  showTimelineMode(timeline ? "map" : null);
  if (auxiliary) $(".workbench").hidden = true;
  window.scrollTo(0, 0);
  if (timeline) loadGraph();
  $("#questions-panel").hidden = view !== "questions";
  $("#tasks-panel").hidden = view !== "tasks";
  document.querySelectorAll("[data-state]").forEach((button) => { const active = button.dataset.state === filter; button.classList.toggle("selected", active); button.setAttribute("aria-pressed", String(active)); });
  notice(""); renderEmpty();
  try { await totals(); if (auxiliary) await openAuxiliaryView(view); else await loadList(); } catch (error) { notice(error.message, true); }
}
$("#nav-review").addEventListener("click", () => changeView("review"));
$("#nav-history").addEventListener("click", () => changeView("history"));
document.querySelectorAll("[data-state]").forEach((button) => button.addEventListener("click", () => changeView("review", button.dataset.state)));
$("#refresh").addEventListener("click", () => changeView(state.view, state.filter));
$("#load-more").addEventListener("click", () => loadList(true).catch((error) => notice(error.message, true)));
$("#retry-action").addEventListener("click", () => persistReview(null, true));
$("#reload-action").addEventListener("click", async () => { if (state.current && canLeave()) await select(state.current.id, true); });
document.querySelectorAll("[data-mode]").forEach((button) => button.addEventListener("click", () => showTimelineMode(button.dataset.mode)));
$("#open-record").addEventListener("click", () => { showTimelineMode("records"); renderList(); window.scrollTo(0, 0); });
$("#to-top").addEventListener("click", () => window.scrollTo(0, 0));
window.addEventListener("scroll", () => { $("#to-top").hidden = window.scrollY < 500; }, {passive: true});
window.addEventListener("beforeunload", (event) => { if (state.dirty || state.uncertain || state.taskUncertain) { event.preventDefault(); event.returnValue = ""; } });
changeView("review");
