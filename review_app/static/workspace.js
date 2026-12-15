"use strict";

const tasksState = {items: [], cursor: null, current: null, capabilities: null, mutation: null, loading: false};
function detailLine(parent, label, value) {
  const line = node("p", "metadata-line"); line.append(node("strong", "", label + ": "), document.createTextNode(value ?? "Unknown")); parent.append(line);
}
function coverageBox(target, coverage) {
  target.replaceChildren(node("h3", "", "Source coverage"));
  detailLine(target, "Status", coverage.status.replaceAll("_", " "));
  detailLine(target, "Observed", date(coverage.observed_at));
  detailLine(target, "Detected revision", coverage.detected_revision);
  detailLine(target, "Imported revision", coverage.imported_revision);
  detailLine(target, "Fully analysed revision", coverage.analysis_coverage_revision);
  detailLine(target, "Pending analysis / failed / pending review", [coverage.pending_analysis_count, coverage.failed_unit_count, coverage.pending_review_count].map((x) => x ?? "Unknown").join(" / "));
  for (const message of coverage.notices) target.append(node("p", "coverage-notice", message));
}
// The questions a visitor asks first; the exact revisions stay one click away.
function coverageOverview(coverage) {
  const short = (revision) => revision ? revision.slice(0, 7) : "Unknown", count = (value) => String(value ?? "Unknown");
  const complete = coverage.status === "known" && coverage.detected_revision && coverage.detected_revision === coverage.analysis_coverage_revision && coverage.pending_analysis_count === 0 && coverage.failed_unit_count === 0;
  const headline = coverage.status !== "known" ? "Source coverage is unknown" : complete ? "All detected changes are analysed" : "Some changes are not analysed yet";
  const facts = node("dl", "facts");
  for (const [label, value] of [["Latest commit found", short(coverage.detected_revision)], ["Analysed up to", short(coverage.analysis_coverage_revision)], ["Waiting for analysis", count(coverage.pending_analysis_count)], ["Failed", count(coverage.failed_unit_count)], ["Waiting for review", count(coverage.pending_review_count)]]) {
    const fact = node("div"); fact.append(node("dt", "", label), node("dd", "", value)); facts.append(fact);
  }
  const exact = node("div", "coverage-box"); coverageBox(exact, coverage);
  // Anything unusual is stated openly; only the standing note on how reviews are counted stays in the closed details.
  const notes = coverage.notices.filter((message) => !message.startsWith("Pending review count covers")).map((message) => node("p", "coverage-notice", message));
  $("#coverage-summary").replaceChildren(node("h2", "", headline), facts, ...notes, disclosure("Exact revisions and notes", exact));
}
async function openAuxiliaryView(view) {
  const {data} = await api("/api/v1/workspace");
  tasksState.capabilities = data.services;
  if (view === "questions") {
    $("#answer-connection").textContent = data.services.answers_connected ? "Answer service connected · approved context only" : "Answer service not connected · approved history remains available";
    $("#answer-connection").hidden = data.services.answers_connected;
  } else {
    $("#task-connection").textContent = data.services.tasks_connected ? "Task service connected" : "Task service not connected · no worker is running through this page";
    $("#sync-source").disabled = !data.services.tasks_connected || !data.services.configuration_reference || Boolean(tasksState.mutation);
    $("#refresh-tasks").disabled = tasksState.loading;
    $("#task-connection").hidden = data.services.tasks_connected;
    try { coverageOverview((await api("/api/v1/coverage")).data); }
    catch (error) { $("#coverage-summary").replaceChildren(node("p", "", "Coverage unknown. " + error.message)); }
    if (data.services.tasks_connected) await loadTasks();
    else { $("#task-list").replaceChildren(node("p", "", "No task data is available until C connects the task service.")); $("#more-tasks").hidden = true; }
  }
}
async function askQuestion(event) {
  event.preventDefault();
  if (state.busy) return;
  const question = $("#question-text").value.trim();
  if (!question) return;
  state.busy = true; $("#ask-question").disabled = true;
  const result = $("#question-result"); result.scrollTop = 0; result.replaceChildren(node("p", "", "Reading approved evidence…"));
  try {
    const {data} = await api("/api/v1/questions", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({question})});
    result.replaceChildren(node("h3", "", {answered: "Answer", insufficient_evidence: "No answer in the approved history", empty_history: "No approved history yet", context_limit: "Approved context exceeds the local limit"}[data.status]));
    // A's provider puts its process notes after "About this answer:"; show only the caveat before it.
    const limitation = data.limitation || "", marker = limitation.indexOf("About this answer:");
    const caveat = (marker < 0 ? limitation : limitation.slice(0, marker)).trim();
    const about = marker < 0 ? "" : limitation.slice(marker).trim();
    for (const claim of data.claims) {
      const section = node("section", "answer-claim"); section.append(node("p", "claim-text", claim.text));
      for (const reference of claim.citations) {
        const record = data.context.entries.find((entry) => entry.id === reference.candidate_id);
        const source = record.evidence.find((evidence) => evidence.id === reference.evidence_id);
        const body = node("div", "");
        body.append(node("pre", "evidence-code", source.content));
        detailLine(body, "Approved candidate / version", `${reference.candidate_id} / ${reference.candidate_version}`);
        detailLine(body, "Review", reference.review_id); detailLine(body, "Revision", reference.revision);
        detailLine(body, "Content SHA-256", reference.content_digest);
        detailLine(body, "Reason provenance", record.current_content.reason.status);
        detailLine(body, "Source availability", source.availability);
        if (source.limitation) body.append(node("p", "coverage-notice", source.limitation));
        section.append(disclosure("Source: " + record.title + " · " + source.kind, body));
      }
      result.append(section);
    }
    if (caveat) result.append(node("p", "answer-caveat", caveat));
    const how = node("div", "");
    if (about) how.append(node("p", "", about));
    for (const message of data.notices) how.append(node("p", "coverage-notice", message));
    detailLine(how, "Snapshot captured", date(data.context.captured_at));
    detailLine(how, "Approved records supplied / total", `${data.context.entries.length} / ${data.context.approved_total}`);
    const coverage = node("div", "coverage-box"); coverageBox(coverage, data.context.coverage); how.append(coverage);
    result.append(disclosure("How this answer was made", how));
  } catch (error) { result.replaceChildren(node("p", "coverage-notice", error.message)); }
  finally { state.busy = false; $("#ask-question").disabled = false; }
}
async function loadTasks(append = false) {
  if (tasksState.loading) return;
  tasksState.loading = true; $("#refresh-tasks").disabled = true;
  try {
    const {data, meta} = await api("/api/v1/tasks" + (append && tasksState.cursor ? "?cursor=" + encodeURIComponent(tasksState.cursor) : ""));
    tasksState.items = append ? tasksState.items.concat(data) : data; tasksState.cursor = meta.next_cursor;
    renderTasks();
    if (tasksState.current) await selectTask(tasksState.current.id);
    else if (tasksState.items.length) await selectTask(tasksState.items[0].id);
  } finally { tasksState.loading = false; $("#refresh-tasks").disabled = false; }
}
function renderTasks() {
  const list = $("#task-list"); list.replaceChildren();
  for (const task of tasksState.items) {
    const button = node("button", "task-card" + (tasksState.current?.id === task.id ? " active" : ""));
    button.append(node("span", "state " + task.state.toLowerCase(), task.state), node("span", "task-when", task.synthetic ? "Synthetic test task" : date(task.queued_at)));
    button.addEventListener("click", () => selectTask(task.id).catch((error) => taskNotice(error.message))); list.append(button);
  }
  if (!tasksState.items.length) list.append(node("p", "", "No tasks recorded."));
  $("#more-tasks").hidden = !tasksState.cursor;
}
function renderAttempts(target, page, append = false) {
  if (!append) target.replaceChildren();
  target.querySelector(".older-attempts")?.remove();
  for (const attempt of page.items) {
    const row = node("div", "review-event"); row.append(node("strong", "", `Attempt ${attempt.number} · ${attempt.state}`));
    detailLine(row, "Started", date(attempt.started_at)); detailLine(row, "Finished", date(attempt.finished_at));
    if (attempt.error) row.append(node("p", "", attempt.error)); target.append(row);
  }
  if (!page.items.length && !append) target.append(node("p", "", "No attempts recorded."));
  if (page.next_before_number) {
    const more = node("button", "button older-attempts", "Load older attempts");
    const id = tasksState.current.id;
    more.addEventListener("click", async () => {
      more.disabled = true;
      try { const {data} = await api(`/api/v1/tasks/${encodeURIComponent(id)}/attempts?before_number=${page.next_before_number}`); if (tasksState.current?.id === id) renderAttempts(target, data, true); }
      catch (error) { more.disabled = false; taskNotice(error.message); }
    }); target.append(more);
  }
}
async function selectTask(id) {
  const {data} = await api("/api/v1/tasks/" + encodeURIComponent(id));
  const changed = tasksState.current?.id !== id;
  tasksState.current = data; renderTasks();
  const detail = $("#task-detail"); if (changed) detail.scrollTop = 0;
  detail.replaceChildren(node("h3", "", data.kind + " · " + data.state));
  for (const [label, value] of [["Progress", `${data.completed_units ?? "Unknown"} of ${data.required_units ?? "Unknown"} units`], ["Started", date(data.started_at)], ["Finished", date(data.finished_at)]]) detailLine(detail, label, value);
  if (data.synthetic) detail.append(node("p", "coverage-notice", "Synthetic test task; no real worker execution."));
  if (data.error) detail.append(node("p", "coverage-notice", data.error));
  if (data.state === "Failed") {
    const retry = node("button", "button retry-task", "Retry failed task"); retry.disabled = Boolean(tasksState.mutation);
    retry.addEventListener("click", () => taskAction({url: `/api/v1/tasks/${encodeURIComponent(id)}/retry`, body: {mutation_id: crypto.randomUUID(), expected_version: data.version}})); detail.append(retry);
  }
  detail.append(node("h3", "", "Attempts")); const attempts = node("div", "attempt-history"); detail.append(attempts); renderAttempts(attempts, data.attempts);
  const exact = node("div");
  for (const [label, value] of [["Task", data.id], ["Version", data.version], ["Source", data.repo_id + " / " + data.branch], ["Target revision", data.target_revision], ["Manifest", data.manifest_id], ["Configuration digest", data.config_digest], ["Queued", date(data.queued_at)]]) detailLine(exact, label, value);
  detail.append(disclosure("Technical details", exact));
}
function taskNotice(message) { $("#task-notice").hidden = !message; $("#task-notice").textContent = message; }
async function taskAction(request) {
  if (state.busy) return;
  state.busy = true; tasksState.mutation = request;
  state.taskUncertain = true;
  $("#sync-source").disabled = true; $("#confirm-task-action").hidden = true; $(".retry-task")?.setAttribute("disabled", "");
  let confirmed = false;
  try {
    const {data} = await api(request.url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(request.body)});
    confirmed = true; tasksState.mutation = null; state.taskUncertain = false;
    taskNotice(`Source request: ${data.outcome.replaceAll("_", " ")}${data.task_id ? " · " + data.task_id : ""}.`);
    await loadTasks();
    coverageOverview((await api("/api/v1/coverage")).data);
  } catch (error) {
    if (!confirmed && error.uncertain) { taskNotice("The task action was not confirmed. Confirm the same request before starting another action. " + error.message); $("#confirm-task-action").hidden = false; }
    else { tasksState.mutation = null; state.taskUncertain = false; taskNotice((confirmed ? "The task action was confirmed; refreshing its saved state failed. " : "") + error.message); }
  } finally { state.busy = false; $("#sync-source").disabled = Boolean(tasksState.mutation) || !tasksState.capabilities?.configuration_reference || !tasksState.capabilities?.tasks_connected; if (!tasksState.mutation) $(".retry-task")?.removeAttribute("disabled"); }
}
for (const view of ["timeline", "questions", "tasks"]) $("#nav-" + view).addEventListener("click", () => changeView(view));
$("#question-form").addEventListener("submit", askQuestion);
$("#refresh-tasks").addEventListener("click", () => openAuxiliaryView("tasks").catch((error) => taskNotice(error.message)));
$("#more-tasks").addEventListener("click", () => loadTasks(true).catch((error) => taskNotice(error.message)));
$("#sync-source").addEventListener("click", () => taskAction({url: "/api/v1/tasks/sync", body: {mutation_id: crypto.randomUUID(), configuration_reference: tasksState.capabilities.configuration_reference}}));
$("#confirm-task-action").addEventListener("click", () => { if (tasksState.mutation) taskAction(tasksState.mutation); });
