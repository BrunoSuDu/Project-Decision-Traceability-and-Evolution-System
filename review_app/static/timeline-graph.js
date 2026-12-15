"use strict";

// Timeline graph: approved records on an ordinal time axis, arcs for shared evidence files,
// and a folder-by-decision matrix. The server supplies the facts; this file only lays them out.
const graphState = {data: null, hover: null, token: 0};
const SVG_NS = "http://www.w3.org/2000/svg";
const GRAPH = {left: 190, step: 62, dayGap: 58, nodeY: 150, laneY: 238, laneHeight: 23, maxLanes: 12};

function svgNode(tag, attrs = {}, text) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  if (text !== undefined) el.textContent = text;
  return el;
}
function fileArea(path) {
  const parts = path.split("/");
  return parts.length === 1 ? "(root)" : parts.slice(0, Math.min(2, parts.length - 1)).join("/");
}
function utcDay(value) {
  const parsed = value ? new Date(value) : null;
  return parsed && !Number.isNaN(parsed.getTime()) ? parsed.toISOString().slice(0, 10) : null;
}
function dayLabel(day) {
  return new Date(day + "T00:00:00Z").toLocaleDateString("en-GB", {timeZone: "UTC", day: "2-digit", month: "short", year: "numeric"});
}
function plural(count, word) { return `${count} ${word}${count === 1 ? "" : "s"}`; }

function graphLayout(nodes) {
  const xs = [], days = [], gaps = [];
  let x = GRAPH.left + 34, separator = null, previous;
  nodes.forEach((item, index) => {
    const day = utcDay(item.source_time);
    if (index > 0 && day === previous) x += GRAPH.step;
    else if (index > 0) {
      const middle = x + (GRAPH.step + GRAPH.dayGap) / 2;
      if (day === null) separator = middle;
      else gaps.push({x: middle, days: Math.round((Date.parse(day) - Date.parse(previous)) / 86400000)});
      x += GRAPH.step + GRAPH.dayGap;
    }
    if (index === 0 && day === null) separator = x - 40;
    if (!days.length || days[days.length - 1].day !== day) days.push({day, first: x, last: x});
    days[days.length - 1].last = x; xs.push(x); previous = day;
  });
  if (separator === null) separator = (xs.length ? x : GRAPH.left) + (GRAPH.step + GRAPH.dayGap) / 2;
  const undatedX = nodes.some((item) => !utcDay(item.source_time)) ? null : separator + 60;
  return {xs, days, gaps, separator, undatedX, width: Math.max(x, undatedX ?? 0, separator + 60) + 70};
}

function graphLanes(nodes) {
  const perNode = nodes.map((item) => {
    const counts = new Map();
    for (const path of item.files) counts.set(fileArea(path), (counts.get(fileArea(path)) || 0) + 1);
    return counts;
  });
  const reach = new Map();
  for (const counts of perNode) for (const area of counts.keys()) reach.set(area, (reach.get(area) || 0) + 1);
  let kept = [...reach.keys()];
  const folded = kept.length > GRAPH.maxLanes;
  if (folded) kept = kept.sort((a, b) => reach.get(b) - reach.get(a) || a.localeCompare(b)).slice(0, GRAPH.maxLanes - 1);
  kept.sort((a, b) => (a === "(root)" ? -1 : b === "(root)" ? 1 : a.localeCompare(b)));
  const lanes = folded ? kept.concat("Other folders") : kept;
  const laneOf = (area) => (kept.includes(area) ? area : "Other folders");
  const cells = perNode.map((counts) => {
    const merged = new Map();
    for (const [area, count] of counts) merged.set(laneOf(area), (merged.get(laneOf(area)) || 0) + count);
    return merged;
  });
  return {lanes, cells, laneOf};
}

function renderGraph() {
  const data = graphState.data, canvas = $("#graph-canvas");
  if (!data) return;
  const nodes = data.nodes, selected = nodes.findIndex((item) => item.id === state.current?.id);
  const summary = $("#graph-summary"), status = $("#graph-status");
  $("#open-record").hidden = selected < 0;
  if (!nodes.length) {
    summary.textContent = "No approved records yet. Approve a proposal to place it on the map.";
    canvas.replaceChildren(); status.textContent = ""; renderGraphNotes(data); return;
  }
  const layout = graphLayout(nodes), {lanes, cells, laneOf} = graphLanes(nodes);
  const index = new Map(nodes.map((item, i) => [item.id, i]));
  const links = data.links.map((link) => ({...link, a: index.get(link.source), b: index.get(link.target)}));
  summary.textContent = `${plural(nodes.length, "approved record")} · ${plural(links.length, "link")} · ${plural(lanes.length, "folder")}` +
    (data.truncated ? ` · showing the first ${nodes.length} of ${data.approved_total}` : "") + " · placed by commit time, which may differ from the decision date";
  const height = GRAPH.laneY + lanes.length * GRAPH.laneHeight + 8;
  const svg = svgNode("svg", {width: layout.width, height, viewBox: `0 0 ${layout.width} ${height}`, role: "group",
    "aria-label": `Decision map with ${nodes.length} approved records ordered by source time and ${links.length} shared-file links`});
  const hover = graphState.hover === null ? null : links[graphState.hover];
  const focus = hover ? [hover.a, hover.b] : selected >= 0 ? [selected] : [];
  const hoverLanes = new Set(hover ? hover.shared_files.map((path) => laneOf(fileArea(path))) : []);

  for (const group of layout.days) {
    if (group.day === null) continue;
    svg.append(svgNode("text", {x: (group.first + group.last) / 2, y: 22, "text-anchor": "middle", class: "g-label"}, dayLabel(group.day)));
  }
  const undated = layout.days.find((group) => group.day === null);
  svg.append(svgNode("text", {x: undated ? (undated.first + undated.last) / 2 : layout.undatedX, y: 22, "text-anchor": "middle", class: "g-label"}, "Undated"));
  svg.append(svgNode("line", {x1: layout.separator, y1: 32, x2: layout.separator, y2: height - 4, class: "g-separator"}));
  if (layout.undatedX !== null) svg.append(svgNode("text", {x: layout.undatedX, y: GRAPH.nodeY + 4, "text-anchor": "middle", class: "g-label"}, "None"));
  for (const [y, text] of [[96, "Shared-file links"], [GRAPH.nodeY + 4, "Approved decisions"], [GRAPH.laneY - 24, "Evidence files by folder"]]) {
    svg.append(svgNode("text", {x: GRAPH.left - 12, y, "text-anchor": "end", class: "g-label"}, text));
  }
  for (const x of layout.xs) svg.append(svgNode("line", {x1: x, y1: 202, x2: x, y2: height - 8, class: "g-guide"}));
  const dated = layout.xs.filter((x) => x < layout.separator);
  if (dated.length) {
    let start = GRAPH.left;
    for (const gap of layout.gaps) {
      svg.append(svgNode("line", {x1: start, y1: GRAPH.nodeY, x2: gap.x - 8, y2: GRAPH.nodeY, class: "g-axis"}));
      svg.append(svgNode("path", {d: `M${gap.x - 9} ${GRAPH.nodeY + 7} L${gap.x - 3} ${GRAPH.nodeY - 7} M${gap.x + 3} ${GRAPH.nodeY + 7} L${gap.x + 9} ${GRAPH.nodeY - 7}`, class: "g-break"}));
      svg.append(svgNode("text", {x: gap.x, y: GRAPH.nodeY + 28, "text-anchor": "middle", class: "g-label"}, plural(gap.days, "day")));
      start = gap.x + 8;
    }
    svg.append(svgNode("line", {x1: start, y1: GRAPH.nodeY, x2: Math.max(...dated) + 20, y2: GRAPH.nodeY, class: "g-axis"}));
  }

  links.forEach((link, k) => {
    const x1 = Math.min(layout.xs[link.a], layout.xs[link.b]), x2 = Math.max(layout.xs[link.a], layout.xs[link.b]);
    const rx = (x2 - x1) / 2, ry = Math.min(16 + (x2 - x1) * 0.3, 108), y = GRAPH.nodeY - 9;
    const d = `M${x1} ${y} A${rx} ${ry} 0 0 1 ${x2} ${y}`;
    const active = graphState.hover === k || (!hover && (link.a === selected || link.b === selected));
    const dim = (hover || selected >= 0) && !active;
    svg.append(svgNode("path", {d, class: "g-arc" + (active ? " active" : "") + (dim ? " dim" : ""),
      "stroke-width": Math.min(1.2 + 1.4 * Math.max(link.shared_files.length, 1), 8)}));
    svg.append(svgNode("path", {d, class: "g-hit", "data-link": k}));
  });

  nodes.forEach((item, i) => {
    const x = layout.xs[i], when = item.source_time ? new Date(item.source_time).toISOString().slice(11, 16) + " UTC" : "No source time";
    const group = svgNode("g", {class: "g-node", tabindex: "0", role: "button", "data-node": item.id,
      "aria-label": `${i + 1}. ${item.title}. Source time ${date(item.source_time)}. Reviewed ${date(item.reviewed_at)}. Reason ${item.reason_status.replaceAll("_", " ")}.`,
      "aria-pressed": String(i === selected)});
    group.append(svgNode("title", {}, `${item.title}\nSource: ${date(item.source_time)}\nReviewed: ${date(item.reviewed_at)}`));
    if (i === selected) group.append(svgNode("circle", {cx: x, cy: GRAPH.nodeY, r: 13, class: "g-ring"}));
    group.append(svgNode("circle", {cx: x, cy: GRAPH.nodeY, r: 8, class: "g-dot " + item.reason_status}));
    group.append(svgNode("text", {x, y: GRAPH.nodeY + 27, "text-anchor": "middle", class: "g-number"}, String(i + 1)));
    group.append(svgNode("text", {x, y: GRAPH.nodeY + 42, "text-anchor": "middle", class: "g-label"}, x < layout.separator ? when.slice(0, 5) : ""));
    svg.append(group);
  });

  lanes.forEach((lane, li) => {
    const y = GRAPH.laneY + li * GRAPH.laneHeight;
    const label = svgNode("text", {x: GRAPH.left - 12, y: y + 4, "text-anchor": "end", class: hoverLanes.has(lane) ? "g-number" : "g-label"},
      lane.length > 24 ? "…" + lane.slice(-23) : lane);
    label.append(svgNode("title", {}, lane)); svg.append(label);
    svg.append(svgNode("line", {x1: GRAPH.left - 4, y1: y + 10, x2: layout.width - 10, y2: y + 10, class: "g-grid"}));
    nodes.forEach((item, i) => {
      const count = cells[i].get(lane);
      if (!count) return;
      const linked = hover && hoverLanes.has(lane) && focus.includes(i), chosen = !hover && i === selected;
      const dim = (hover && !linked) || (!hover && selected >= 0 && !chosen);
      const cell = svgNode("circle", {cx: layout.xs[i], cy: y, r: Math.min(2.5 + 1.6 * Math.sqrt(count), 9).toFixed(1),
        class: "g-cell" + (linked ? " linked" : chosen ? " selected" : "") + (dim ? " dim" : "")});
      cell.append(svgNode("title", {}, `${i + 1}. ${plural(count, "file")} in ${lane}`)); svg.append(cell);
    });
  });
  const focused = document.activeElement?.closest?.("[data-node]")?.dataset.node;
  canvas.replaceChildren(svg);
  if (focused) canvas.querySelector(`[data-node="${CSS.escape(focused)}"]`)?.focus();

  if (hover) {
    status.textContent = `${hover.a + 1} and ${hover.b + 1}` + (hover.same_change_set ? " come from the same change set" : "") +
      (hover.shared_files.length ? ` · ${plural(hover.shared_files.length, "shared file")}: ${hover.shared_files.join(", ")}` : "");
  } else if (selected >= 0) {
    const own = links.filter((link) => link.a === selected || link.b === selected).map((link) => (link.a === selected ? link.b : link.a) + 1).sort((a, b) => a - b);
    status.replaceChildren(node("strong", "", `${selected + 1}. ${nodes[selected].title}`),
      node("span", "", own.length ? `Linked to ${own.join(", ")}. Point at a line to see the shared files.` : "No shared-file links."));
  } else status.textContent = "Select a decision to open its evidence and see which decisions name the same files. Hover a line to list its files.";
  renderGraphNotes(data);
}

function renderGraphNotes(data) {
  const notes = $("#graph-notes"); notes.replaceChildren(node("p", "", data.time_notice), node("p", "", data.link_notice));
  if (data.common_files.length) {
    notes.append(node("p", "", `Not used for links (named by at least ${data.common_file_rule.threshold} of ${data.nodes.length} records): ` +
      data.common_files.map((file) => `${file.path} (${file.decision_count})`).join(", ")));
  }
}

async function loadGraph() {
  const token = ++graphState.token;
  graphState.data = null; graphState.hover = null; $("#open-record").hidden = true;
  $("#graph-summary").textContent = "Loading approved records…";
  $("#graph-canvas").replaceChildren(); $("#graph-status").textContent = ""; $("#graph-notes").replaceChildren();
  try {
    const {data} = await api("/api/v1/timeline/graph");
    if (token !== graphState.token) return;
    graphState.data = data; renderGraph();
  } catch (error) {
    if (token === graphState.token) $("#graph-summary").textContent = "The graph could not be loaded. " + error.message;
  }
}

const graphCanvas = $("#graph-canvas");
graphCanvas.addEventListener("mousemove", (event) => {
  const target = event.target.closest("[data-link]"), hover = target ? Number(target.dataset.link) : null;
  if (hover !== graphState.hover) { graphState.hover = hover; renderGraph(); }
});
graphCanvas.addEventListener("mouseleave", () => { if (graphState.hover !== null) { graphState.hover = null; renderGraph(); } });
graphCanvas.addEventListener("click", (event) => {
  const target = event.target.closest("[data-node]");
  if (target) select(target.dataset.node);
});
graphCanvas.addEventListener("keydown", (event) => {
  const target = event.target.closest("[data-node]");
  if (target && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); select(target.dataset.node); }
});
