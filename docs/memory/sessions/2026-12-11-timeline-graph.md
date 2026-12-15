# Session: 2026-12-11, timeline graph (decision map)

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-11T00:40+00:00, Europe/London.
- Occurred at: 2026-12-11.
- Requester: Unconfirmed in chat. The GitHub CLI login on this machine is BrunoSuDu; that does not establish who made the request or their team role.
- Contributors / assistant: Claude Code (Opus 5.5) designed, implemented and checked at the requester's direction.
- User objective and allowed actions: the requester said the planned timeline graph had not been built and asked to think about how to visualise it. The assistant showed an interactive mock-up over the five approved records of the local manual A run; the requester replied that it looked good, which the assistant took as approval to implement that design. No commit, push or PR was requested.
- Explicit exclusions: reviewer-declared relations between decisions (supersedes, refines) were discussed and left out because they need a schema and review-flow change. Nothing in the main checkout (`docs/sync-answer-provider-status`, uncommitted) or the K8s branch was touched.
- Original evidence and relevant requirement/decision IDs: FR-07 / AC-07 (approved timeline), the [B contract](../../architecture/B_DATA_AND_API_CONTRACT.md) rules on approved-only views, separate source and review times and undated-last order; AGENTS.md rules that a commit time is not a verified decision date and that file churn alone does not establish a decision.

## Baseline

New Git worktree `D:\Desktop\IACD\Project-Decision-Traceability-timeline` on the new branch `feat/timeline-graph`, created from develop at 8d9520a ("Merge pull request #10 from BrunoSuDu/feat/a-answer-provider"), equal to origin/develop in the local snapshot. Before the change the Timeline view was the review card list ordered by source time, backed by the paginated `GET /api/v1/timeline`; no graph existed. No earlier record of how the graph was meant to look was found in the repository documents or the saved sessions searched, so the design below was made from the data model.

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| T1 | assistant | Read the timeline projection, the B contract, the evidence locators and a copy of the local manual A run's review database (7 candidates: 5 approved, 2 rejected; 9 commit-message and 78 diff evidence items over 31 paths) | Records carry source time, review time, reason status and change-set evidence; no relation between decisions is stored. Every approved record's evidence names README.md, OPEN_FINDINGS.md and PROJECT_STATE.md |
| T2 | assistant | Interactive mock-up in chat over those 5 records | Requester: "感觉不错" (looks good) |
| T3 | assistant | `timeline_graph()` in `review_app/projections.py`; `GET /api/v1/timeline/graph` in `review_app/web.py` | Over the scratch copy: 5 nodes, 6 links, the 3 files above listed as common |
| T4 | assistant | `review_app/static/timeline-graph.js`, the graph panel in `index.html`, hooks in `app.js` (load on Timeline, redraw on selection), styles in `app.css` | Checked in the in-app browser over the scratch copy: hover lists a link's shared files, click opens the record, no console errors |
| T5 | assistant | `tests/test_timeline_graph.py` (3 tests); graph checks added to `scripts/verify_workspace_browser.py`; `scripts/export_b_contracts.py` regenerated `docs/contracts/b-api.openapi.json` | All passed on the first run; see Validation |
| T6 | assistant | Contract section 6.2, README, ACCEPTANCE and PROJECT_STATE entries, this record | Earlier entries unchanged |

## Decisions and reasoning

Implemented, proposed design; team acceptance pending.

- **Links mean shared evidence files only.** That is the only relation the stored data supports. The link notice in the API and the page says it does not show cause or replacement, in line with the rule that file churn alone does not establish a decision.
- **Common files are set aside.** In this repository every change updates README.md and the memory files, so naive linking joins every pair of records. A path named by at least max(3, ceil(0.8 n)) of n records is listed but not used for links. The minimum of 3 keeps small histories from losing all their links. Alternative considered: a fixed list of ignored paths, rejected because it is repository-specific.
- **Equal spacing, not a linear time scale.** Three of the five real records fall within five hours and the next two come two days later; a linear scale squeezes them together. Source time is not a verified decision date, so exact intervals would claim precision the data lacks. Gaps between days are marked with their length instead.
- **Undated records after a separator; review time in the detail and tooltip,** not on the axis, so the two times stay separate (FR-07).
- **Files grouped by their first two directory levels,** at most 12 rows, the rest folded into "Other folders". A generic rule; no repository-specific grouping.
- **One request without a cursor, bounded to 100 (maximum 200) records,** because links need the whole set; `truncated` and `approved_total` report what was left out.
- **Hand-written SVG in the existing vanilla JavaScript,** no chart library or CDN, so the page keeps working offline in Compose and Kubernetes.
- **Not done: reviewer-declared relations** (supersedes, refines). They would give real evolution links but need a schema change, review UI and migration.

## Validation and handoff

- Actual checks, environment, source/configuration version and results (Windows, Python 3.10.11 from the main checkout's `.venv`, SQLite, working tree of `feat/timeline-graph`):
  - `.venv/Scripts/python.exe -B -X utf8 -m unittest tests.test_timeline_graph -v`: 3 passed.
  - `.venv/Scripts/python.exe -B -X utf8 scripts/verify_workspace_browser.py`: passed, no JavaScript errors; screenshots under the git-ignored `.local/`.
  - `.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s tests -t .`: 114 run, all passed, 4 PostgreSQL-only skipped.
- Changed paths: `review_app/projections.py`, `review_app/web.py`, `review_app/static/{app.css,app.js,index.html,timeline-graph.js}`, `tests/test_timeline_graph.py`, `scripts/verify_workspace_browser.py`, `docs/contracts/b-api.openapi.json`, `docs/architecture/B_DATA_AND_API_CONTRACT.md`, `docs/validation/ACCEPTANCE.md`, `docs/memory/PROJECT_STATE.md`, `README.md`, this record.
- Final branch and working-tree status: `feat/timeline-graph`. After being told the open K8s PR and this branch overlap only in appended sections of PROJECT_STATE.md and ACCEPTANCE.md and in different README lines, the requester authorized one commit, a push and a PR to develop with BossCat9099 as reviewer. Not authorized: merging.
- Additional manual check: a scratch database of 40 synthetic approved records (15 folders, 3 undated) in the in-app browser at 1500 px. The graph scrolled sideways inside its panel without widening the page, folded the extra folders into "Other folders", put the undated records last and logged no console errors. The folder names scroll out of view with the graph, and long-span arcs crowd the upper area.
- Open findings, next steps and confirmed owners: not run on PostgreSQL, Docker or Kubernetes. Teammate review of the design is pending. Possible follow-ups: keep folder labels visible while scrolling, and a reviewer-declared relation between decisions.
- Git/external operations actually performed: `git worktree add -b feat/timeline-graph`; then the authorized commit, push and PR.
- Deferred outcomes/backfill, if any: the commit hash and PR number, reported in chat, to be backfilled at the next authorized write.
