# B design outline and delivery plan

Status: Proposed design v0.1, recorded 2026-10-23, Europe/London. The requester confirmed responsibility for role B and authorized elaborating the outline. This is not A/C review, technology selection, application implementation or runtime verification. The requester's identifying name remains unconfirmed.

Implementation note, 2026-10-29: the starting-point and delivery sections below preserve the original plan. B's review/storage/history/timeline now exists, and integrated `develop` at `8cde777` connects A analysis through C's real worker/task service. Approved-history answering and full-system backup remain open. Current behavior and acceptance limits are in the [runtime guide](../runbooks/C_RUNTIME.md) and [implemented contract boundary](../architecture/B_DATA_AND_API_CONTRACT.md#9-implemented-subset-and-adapter-boundary). Implementation does not convert proposed design choices into formally accepted team decisions.

Read with the [team work plan](PLANO_TRABALHO_EQUIPA_PT.md), [engineering package](../PL2_Engineering_Package_v2.1.xlsx), [architecture](../architecture/ARCHITECTURE.md) and [acceptance plan](../validation/ACCEPTANCE.md). Detailed proposed fields, operations and examples are in the [B data and API contract](../architecture/B_DATA_AND_API_CONTRACT.md). These two documents form one proposal.

## 1. Verified starting point and scope

Local baseline: develop at `8e3a933f1407daeae7df5d8f88f252a95af1bca2`, with a clean working tree at intake. Local history contains the work-plan commit `d2548d1` and its merge at `8e3a933`. This corrects the older pre-commit handoff; it does not establish fresh remote status, teammate approval or CI enforcement.

At this 2026-10-23 planning baseline only the Git-history extractor, its tests and packaging source existed. Seven extractor checks had a previous passing record; no new application check had run. Database, Web/API, review, AI analysis, worker, timeline, questions and polling were unimplemented at that checkpoint.

The PoC covers one configured small repository/branch, one host, Web/API, one serial worker and an independent database. Web and worker share one codebase and have separate entry points. Source access is read-only; review edits change internal records. Multi-repository support and live discussion connectors stay outside this scope.

| Area | Lead | B's boundary |
| --- | --- | --- |
| Acquisition, grouping, candidate extraction | A | Store and expose A's source identities, content, proposals and analysis metadata |
| R-04 review, R-05 persistence, R-09 Web | B | Maintain shared schema, storage services, review flow and Web/API |
| R-06 retrieval and answers | A | Supply approved record versions; expose the question operation and display citations/coverage |
| Tasks, polling, configuration and operation | C | Persist agreed task records; expose actions and render actual states/errors |
| Analysis completion and recovery | B/C, with A's result contract | Agree identities, unit manifest, transaction boundaries, reuse and failure behavior |

## 2. M0: decisions needed before implementation

| ID | Item to settle | Proposed working rule | Participants / exit evidence |
| --- | --- | --- | --- |
| M0-01 | Delivery stage and capacity | Separate PL2 design deliverables from later implementation; dates remain unknown | B/requester and team: actual deadline, availability and stage |
| M0-02 | Demonstration source and cases | One named repo/branch; documented reason, unknown reason, zero candidates, approval and rejection | A leads; B/C confirm usable source snapshots and expected results |
| M0-03 | Data and payload contract | Use the linked contract as v0.1; change shared fields only through reviewed contract changes | B coordinates A/C; annotated examples and version agreed |
| M0-04 | Work identity and atomicity | Immutable analysis units, stable input/configuration key; per-unit result plus completion saved together | A defines source/group meaning; C defines manifest/execution; B defines integrity/transactions |
| M0-05 | Reviewer identity and exposure | Server resolves the reviewer; record whether identity is authenticated or only declared for a controlled demo | B/C: actual identity mechanism and network boundary; no identity inferred from Git/OS |
| M0-06 | Review lifecycle | Save keeps pending; approve/reject are explicit; terminal reviews are immutable in M1 | B with A: transition examples, unknown reasons and human additions understood |
| M0-07 | Coverage semantics | A processed head alone does not prove all input units were analysed or reviewed | A/B/C: manifest, pending/error counts and notices agreed |
| M0-08 | Technology criteria | Evaluate interface/storage/retrieval/task needs before choosing products | B leads TN-03/TN-04; A/C review shared constraints |

Unresolved items have a proposed role and next evidence, rather than invented names, dates or acceptance. Design can be reviewed before these deployment-specific choices are settled.

## 3. B-01: data model and shared contract

Deliverables:

- A logical relationship diagram and data dictionary for Evidence, ChangeSet, AnalysisRun, Candidate, Review, Task and RevisionCoverage. Nested memberships, attempts and citations may become child tables; seven logical records do not mandate seven tables.
- Stable identity, foreign-key, uniqueness, nullability and version rules, including missing/truncated source material and zero-candidate results.
- Separate original source content, immutable AI proposals and append-only human review events. Keep source, recording, analysis and review times distinct.
- A versioned logical operation contract and labelled synthetic examples for A/B/C.
- A migration policy: versioned schema changes, preserved IDs/provenance, checked fresh initialization and upgrade of retained data; C owns startup orchestration.

The initial proposal uses one candidate identity plus review state. An approved decision is an approved projection of that candidate, not an independently copied record. This avoids two editable versions of the same content; independent decision identities can be revisited if a demonstrated need appears.

Exit: A can map a real or labelled synthetic result into the contract, C can describe task/unit identity, and B can trace a candidate to its run, change set, evidence and human review version.

## 4. B-02: storage and transaction services

Implement storage only after the shared keys and operations are agreed. The extractor's current JSON is an acquisition input, not the complete domain schema; A provides the explicit adaptation.

Required behavior:

- Preserve immutable evidence and successful analysis results; verify references before accepting a candidate.
- Reuse a completed unit with identical source/configuration identity without inserting candidates or modifying review events.
- Save each unit result, zero-or-more candidates and completion marker in one transaction. Mark the enclosing task Completed only when its frozen required-unit manifest is satisfied.
- Retain successful units if a later unit fails. On retry, reuse those results and execute only unfinished units.
- Validate current task attempt/version before committing; an obsolete interrupted attempt cannot publish a late result.
- Append review events and update the candidate projection/version atomically. Reject stale edits instead of silently overwriting them.

Exit: defined storage contracts and later actual checks demonstrate zero results, rollback, retry, duplicate submission, interruption and retained approved edits. Storage failures must never be reported as an empty healthy history.

## 5. B-03: candidate and evidence browsing

| View | Content and actions | Empty/error behavior |
| --- | --- | --- |
| Candidate list | Review state, title, source-time availability and analysed revision; filter by state | Distinguish no candidates, zero-candidate analysis and load failure |
| Candidate detail | Current review projection, original AI proposal, review events, linked change set/run | Missing record is explicit; pending/rejected remain available here |
| Evidence panel | Captured content, original locator/revision, source time, missing/skip/truncation markers | Never invent missing content or silently substitute a later revision |
| Analysis metadata | Source/configuration identity, analysed revision/time, model and prompt versions, result count | Distinguish synthetic/demo analysis from a real service result |

The evidence API resolves stored IDs, not client-supplied filesystem paths. Render source text as text, with Unicode filenames intact. Use labelled synthetic fixtures while A develops; replace them with real integrated results for M1 evidence.

Exit: another member can open a candidate and identify exactly which captured evidence and analysis produced it, without a live AI call.

## 6. B-04: human review

Proposed M1 lifecycle: `pending -> pending` when saving edits; `pending -> approved` or `pending -> rejected` only through an explicit action. M1 does not reopen or edit terminal reviews; that would require a later explicit versioned workflow. Retrying the same request returns its original outcome.

Review accepts title, description and reason edits. Save, approve and reject each record the actor, identity assurance, server review time, action, content snapshot and resulting version. The server derives field origin; the browser cannot relabel a human addition as original AI/source content.

An unknown reason can be approved: absence of a documented reason does not justify inventing one. A supplied human explanation remains labelled reviewer-supplied. Approval changes inclusion in approved-history queries, not the historical origin of content.

Use a shared candidate version across sessions to prevent stale submissions. Approval applies to the exact visible version and submitted content. On conflict preserve the user's unsaved text and require reloading/comparing the current record.

Exit: edit/save alone does not publish; approval publishes exactly once; rejection excludes the candidate; original evidence/proposal and all review events remain inspectable. Check AC-04/AC-05.

## 7. B-05: approved history, questions and tasks

| Feature | Proposed behavior | Handoff |
| --- | --- | --- |
| Approved-history query | One storage query/projection used by timeline and A's retrieval; include exact approved versions | A consumes frozen approved records and source references |
| Timeline | Earliest linked commit timestamp; review time separate; unknown source time remains unknown | A supplies commit membership and source timestamps |
| Single-question page | Show A's answer, exact citations, snapshot coverage and outstanding-update notices | A owns relevance and generation; B checks cited IDs/versions belong to the supplied context |
| Task list/detail | Queued, Running, Completed, Failed; attempts, error and source snapshot | C owns transitions, startup recovery and execution |
| Sync/retry actions | Invoke C's task service; return identified work or an explicit unchanged/reused result | B supplies Web/API and shared persistence |
| Coverage display | Last observed detected/imported revision, completed manifest coverage, pending analysis/review and failures | C provides observations/manifests; B computes consistent projections; A uses notices |

Both times in the timeline are labelled; neither is a verified historical decision date. Query coverage describes the known source snapshot, never an unverified current code/deployment state. If no records are approved, return that result explicitly rather than generating an uncited history.

Exit: AC-06/AC-07/AC-09 with real A/C integration, including a newer detected update and a failed task. Simulated answers/tasks demonstrate interface behavior only.

## 8. B-06: acceptance and operating documentation

All application checks below are Not run at this design checkpoint.

| Design scenario | Existing acceptance link | Expected later evidence |
| --- | --- | --- |
| Save, approve and reject; pending/rejected excluded from history | AC-04 | UI/API sequence with exact candidate/review versions |
| Inspect source, original proposal and human changes separately | AC-05 | Before/after snapshots and provenance labels |
| Approved timeline with distinct source/review times | AC-07 | Known/unknown time cases and evidence navigation |
| Restart Web/worker without losing records | AC-11 | Persisted counts, contents and statuses before/after restart |
| Same key repeated; completed zero result reused; approved edits retained | AC-12 | Stable result/candidate counts and review snapshots |
| Fail midway, lose a response after commit, interrupt/retry worker | AC-13 | Atomic results, retained successful units, fenced old attempt, manual retry |
| Disable AI while browsing and reviewing | AC-14 | Saved-record operations work; AI-dependent question/analysis reports unavailable |
| Trace candidate to source, run and configuration | AC-15 | Complete revision/model/prompt/config identifiers |
| Cited question and outstanding updates | AC-06 | Citations restricted to supplied approved versions; coverage notices visible |
| Sync, failure details and retry | AC-09 | Four real task states and attempt history |
| Another member starts the integrated package | AC-17 | C-led reproducible startup with B's data initialization/upgrade notes |
| Review never changes source repository/discussions | AC-19 | Source snapshot/ref comparison; internal edits only |

Supplementary contract checks: stale review conflict, duplicate mutation ID, different payload under the same mutation ID, invalid evidence references, storage outage and partially missing source times. These refine existing requirements; they are not additional course requirement IDs.

For each executed check record the actual version, configuration, tester, inputs, procedure, expected/actual result and limitations. Synthetic fixtures and real-source/service checks remain distinguishable.

## 9. Delivery increments and gates

| Increment | Work | Dependency / exit gate |
| --- | --- | --- |
| B-D0 / M0 | Review these two documents; close shared identity/state/atomicity questions | Agreed examples and decisions; delivery stage, technology and identity choice recorded |
| B-D1 | Minimal schema/storage and labelled synthetic inputs | B-01/B-02; a successful empty result and a stored candidate can be retrieved |
| B-D2 | Candidate/evidence pages and review | B-03/B-04; original retained, save/approve/reject and stale-write behavior work |
| B-D3 / M1 | Connect real A results through C's worker | Real import-analysis-storage-review cycle; unknown reason and zero-candidate cases included |
| B-D4 / M2 | Timeline, question page, tasks and coverage | A-06/C task/polling contracts integrated; exact citations and newer-update notice shown |
| B-D5 / M3 | Recovery, persistence and AI-off checks | Joint B/C interruption/retry/restart evidence; independent startup reproduction |
| B-D6 / M4 | Module documentation, demo and contribution evidence | Each member can explain the complete flow and its limitations |

Dates and effort estimates await actual capacity/deadlines. Do not defer identity, atomicity, reuse or preservation design until M3. Proposed review remains A reviews B; shared-contract changes also include C. No review or merge approval is claimed here.

## 10. Traceability and design choices

BD IDs below are local proposed design choices, not new workbook requirement/ADR IDs. Section 11 preserves the original B implementation checkpoint; the current integration mapping is in the note above and [acceptance](../validation/ACCEPTANCE.md).

| Choice | Proposed rule | Requirement -> responsibility -> view | Technology need / criterion | Later evidence |
| --- | --- | --- | --- | --- |
| BD-01 | One candidate identity; approved projection; immutable original and review events | FR-04/FR-05 -> R-04/R-05 -> VIEW-PROC and supporting data view in the contract | TN-03/SC-03, TN-04/SC-04 | AC-04/AC-05 |
| BD-02 | Stable per-unit keys, atomic completion and preserved approved edits | NFR-01/NFR-02/NFR-03 -> R-05/R-08 -> VIEW-PROC/VIEW-DEP | TN-04/SC-04, TN-06/SC-06 | AC-11/AC-12/AC-13 |
| BD-03 | Version-checked explicit review; no terminal reopening in M1 | FR-04/FR-05 -> R-04/R-09 -> VIEW-PROC | TN-03/SC-03, TN-04/SC-04 | AC-04/AC-05 and stale-write cases |
| BD-04 | Shared approved-only projection and exact citation versions | FR-06/FR-07/NFR-05 -> R-06/R-09 -> VIEW-PROC | TN-03/SC-03, TN-05/SC-05 | AC-06/AC-07/AC-15 |
| BD-05 | Frozen source manifest and explicit coverage notices | FR-06/FR-08/FR-09 -> R-06/R-07/R-08/R-09 -> VIEW-PROC | TN-03/SC-03, TN-06/SC-06, TN-10/SC-10 | AC-06/AC-08/AC-09 |
| BD-06 | Stored browsing/review independent of AI | NFR-04 -> R-04/R-05/R-09 -> VIEW-DEP | TN-03/SC-03, TN-04/SC-04 | AC-14 |

Alternatives to revisit deliberately: copying approved candidates into a separate mutable Decision record versus the shared projection; overwriting edits versus append-only review events; batch-wide rollback versus durable completed units; terminal reopening versus a later versioned amendment workflow. The proposal chooses the latter rules described above to keep one inspectable history and resumable work. These are design arguments, not measured comparisons.

Before implementation, A/C must review their contracts and B/C must select the actual identity/exposure mechanism and transaction-capable storage. If the current deliverable is PL2 only, stop at product-independent needs, criteria and reviewed drawings; retain concrete HTTP/field proposals as supporting design rather than claiming product selection.

## 11. First implementation checkpoint

The requester approved the first B flow, then asked to finish independent B work before A/C handoff. B-D1/B-D2 and the B-side B-D4 interfaces now cover stored analyses, review, history/timeline, cited questions and task/coverage pages. The [implementation record](../decisions/ADR-0002-b-review-implementation.md) retains Python Web/API and relational storage. PostgreSQL 17.10 behavior is now tested independently of Docker; SQLite remains the separate local demo/test adapter. Additive migration, recovery, shared-transaction composition, schemas and key vectors are available.

The B Web/PostgreSQL container harness subsequently passed nine actual build/runtime/browser/recovery/persistence groups; see the [Docker session](../memory/sessions/2026-10-23-b-docker-verification.md). At that B checkpoint real acquisition/AI, C task storage/manifests/fencing/polling/coverage, authenticated exposure and full three-runtime reproduction remained pending. C later implemented the task/runtime boundary and the real analysis-to-storage path was exercised; real answering, full-system recovery and complete PoC acceptance still require work. See the [dated handoff](B_TO_AC_HANDOFF.md), [integration examples](../runbooks/B_INTEGRATION.md), [runbook](../runbooks/LOCAL_RUN.md) and [acceptance](../validation/ACCEPTANCE.md). Neither synthetic checks nor later implementation establish formal acceptance of all shared design choices.
