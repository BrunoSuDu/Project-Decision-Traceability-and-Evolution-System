# Current project state

Pre-publication checkpoint: 2026-10-28T16:10:33+00:00, Europe/London (GMT), after local reconciliation of A and B following A's merge of develop. See the [reconciliation and publication session](sessions/2026-10-28-ab-merge-reconciliation.md). Current source observations, earlier component results and the repair checks have different evidential scopes.

The current requester confirms role B; their identifying name remains unconfirmed. A's saved sessions identify their requester as BossCat9099, also the account associated with A's commits. C's identity and shared team acceptance remain unconfirmed. After the local repair, the user explicitly authorized committing and pushing fix/reconcile-a-b-merge and opening a repair PR into feat/a-evidence-analysis. They also authorized a retrospective summary beginning with the report about the clean Git merge and omitted B findings, plus a Discord message draft for them to send. No merge, deployment or external teammate message is authorized. Commit/push/PR outcomes are pending at this checkpoint and will be reported in chat and the PR, without an extra logging commit.

## Purpose and scope

Build an evidence-supported project-decision history system for IACD 2026/2027. The PoC remains one selected small repository/branch, one host, a Web/API runtime, one worker and a separate database. Analysis may produce zero candidates; only approved records enter history answers. The unchanged [engineering package](../PL2_Engineering_Package_v2.1.xlsx) supplies FR-01 through FR-10, NFR-01 through NFR-07, C-01/C-02, R-01 through R-11 and view/technology IDs. FR-10 is Not Now.

## Git and source provenance

| Revision / observation | Meaning |
| --- | --- |
| aec64cc / 7af26e7, integrated at a8b4d58 (PR #1) | Initial extractor and shared setup; four pipeline files were selectively reused from bosscat 0ae36f7, not a branch merge |
| d2548d1, integrated at 8e3a933 (PR #2) | Initial Portuguese A/B/C allocation; A and B both branched from this point |
| 4d46893, integrated at e761dbe (PR #3) | B review/storage/workspace implementation; GitHub recorded PR #3 merged on 2026-10-25 |
| e475cb6 / f2af075 / 31a07a3 / 06e74a0 | A evidence builder, LLM step, Docker pipeline and evaluation tooling, dated 2026-10-25 |
| a0859f9 | A merged e761dbe into feat/a-evidence-analysis on 2026-10-28; both component source trees are present |
| Local fix/reconcile-a-b-merge, based on a0859f9 | Current uncommitted repair, authorized for commit/push and a PR into A's branch; feat/b-review-flow remains at 4d46893 and local develop was not moved |

The targeted fetch refreshed origin/develop to e761dbe and added origin/feat/a-evidence-analysis at a0859f9. Publication preflight again found those same remote heads and no remote fix/reconcile-a-b-merge branch. Earlier GitHub inspection found PR #5 open, unmerged and mergeable; its merge base equals develop. This is an observed service checkpoint, not approval or proof of runtime correctness. Main was not modified. The two initialization-only review exceptions in earlier sessions do not waive later teammate review. The user-selected repair PR targets A's branch so that its reviewed merge can update existing PR #5 before that PR is reviewed for develop.

At repair intake, B's review_app, B tests/browser helpers and historical B publication session matched develop; A's pipeline, A tests and four historical sessions matched 06e74a0. The A merge omitted B findings OF-14 through OF-22 and retained inconsistent shared summaries. This repair restores those entries with dated qualifications, preserves A findings and keeps original sessions unchanged.

## Present implementation

| Component | Implementation and boundary |
| --- | --- |
| Git acquisition | extract_commits.py exports revisions, commit metadata, file changes/diffs and settings; first-parent and path-lifecycle limits remain |
| Evidence and grouping | build_units.py emits captured message/diff records, availability/limitations, stable unit IDs and explicit-reference groups with single-commit fallback |
| A analysis | analyze_units.py provides scripted and Ollama providers, file/commit/group stages, zero-or-more candidates, original output and explicit failures; quotation existence does not establish semantic support |
| A runtime | compose.analysis.yaml and the [A runbook](../runbooks/A_ANALYSIS_DOCKER.md) describe an independent pipeline plus Ollama, with a read-only source mount |
| A evaluation | score_analysis.py and a ground-truth template exist; the template has no authored real decisions, so no formal accuracy result exists |
| Demonstration source | A proposed git-CI-tutorial-LAIA, main at 0c2d00869f78d4291e921abaa418f81433635527, 15 commits; B/C source acceptance remains pending |
| B storage/API | Immutable evidence/proposals, versioned append-only reviews, idempotency/conflict checks, completed empty analyses, approved history and shared-transaction storage |
| B workspace | Review/evidence, timeline, cited-question interface, tasks/sync/retry/coverage ports; normal startup still reports real A/C adapters unavailable |
| B persistence | SQLite adapter, PostgreSQL target, additive v1 -> v2 migration and B-schema logical backup/restore |
| Shared boundary | A targets AnalysisInput 0.1; stable input/config/key vectors and citations need agreed semantics, not merely matching field names |
| Remaining A work | Selected documents/discussion exports, authored ground truth, quality evaluation/improvement and approved-history answer provider |
| Remaining C/system work | Task schema, worker, polling, manifests/fencing/coverage, actual adapter wiring, full recovery and teammate reproduction |

The repair also addresses two combined-tree issues: A's test container discovering B tests without B dependencies, and A proposals being marked completed while citing unavailable binary evidence that B refuses to store. A now cites only captured available/truncated text, keeps all source evidence and returns an explicit failure for unavailable citations. The new a-prompts-v1.1 / a-analyser-0.2 identity prevents reuse of old analysis keys. Synthetic checks pass through B's actual model/storage, preserving original output, human review and completed empty results. This does not connect the production adapters.

## Verification and limits

Historical evidence retains its original environment and scope:

- B, 2026-10-23: SQLite 43 discovered / 39 passed / four PostgreSQL-only skipped; native PostgreSQL 17.10 all 43 passed; two headless browser scripts each passed ten groups; Web + PostgreSQL 17.11 Docker harness passed nine groups. Adapter scenarios used synthetic inputs. See the [B extension](sessions/2026-10-23-b-independent-completion.md) and [Docker record](sessions/2026-10-23-b-docker-verification.md).
- A, 2026-10-25: final standalone host suite recorded 43 passed; earlier Docker suite recorded 34 passed before the scorer was added. Its real Linux/NVIDIA Ollama run completed 15 units in 327 seconds and emitted one candidate. This is one execution observation, not a ground-truth evaluation. See the [A Docker](sessions/2026-10-25-a-docker.md) and [scoring](sessions/2026-10-25-a-scoring.md) records.
- Current reconciliation, Windows/Python 3.10.11: combined suite discovered 83 tests, with 79 passing and four PostgreSQL-only cases skipped. A's separate standard-library-only selection passed all 44 tests. The three synthetic A -> B contract/storage tests are included in the combined count. Compose test/NVIDIA/AMD/CPU profiles parsed. Commands and limits are in [acceptance](../validation/ACCEPTANCE.md) and the reconciliation session. No real model, PostgreSQL cluster, browser or worker was run again. Docker's engine was unavailable and was not launched/repaired; configuration checks do not establish a container run.

Full PoC acceptance, real-answer semantics, source coverage and C worker recovery remain unverified. A's standalone model run does not establish a live A -> B -> C connection. Shared keys and product/identity choices remain proposals until affected-member agreement. The workbook, Portuguese plan, draft architecture/ADR-0001 and historical sessions remain intact.

## Next work

1. Complete the authorized repair commit/push and open fix/reconcile-a-b-merge -> feat/a-evidence-analysis. Another member reviews the repair before any merge; after it reaches A's branch, review the updated PR #5 separately for develop.
2. A/B/C confirm source cases, key/version rules, task contracts, identity/exposure and ownership using the [handoff](../planning/B_TO_AC_HANDOFF.md) and [integration guide](../runbooks/B_INTEGRATION.md).
3. A completes selected document/discussion import, real evaluation and approved-history answering; connect actual acquisition without changing provenance.
4. C implements task/manifest/fence/coverage persistence and worker/polling with atomic B storage composition and a versioned migration.
5. Verify actual import -> review -> timeline/question operation, source updates, interrupted/stale attempts and full recovery/reproduction before declaring the three-runtime PoC passed.

See [open findings](OPEN_FINDINGS.md), the [work plan](../planning/PLANO_TRABALHO_EQUIPA_PT.md), [acceptance](../validation/ACCEPTANCE.md) and the [runbook](../runbooks/LOCAL_RUN.md).

## Addendum: member C runtime, 2026-10-28 (Europe/Lisbon)

Member C (role confirmed by the requester) added `task_runtime/`: real `TaskService` for B's Web/API, a fenced serial worker with polling, frozen manifests, per-unit atomic completion via B's `store_analysis(session=...)`, analysis-key reuse, startup recovery and manual retry, plus `compose.poc.yaml` for Web + worker + PostgreSQL. Verified natively on PostgreSQL 16.15 (95/95 tests; end-to-end run with crash recovery); Docker images not yet built. See the [C session](sessions/2026-10-28-c-runtime.md), [runbook](../runbooks/C_RUNTIME.md) and [ADR-0003](../decisions/ADR-0003-c-task-execution.md). The A answer provider and a real-model run through the worker remain open.

## Addendum: member A answer provider, 2026-11-13 (Europe/London)

On the local task branch `feat/a-answer-provider` from develop 8a31bd1 (uncommitted at recording), member A's requester (BossCat9099) directed the addition of `pipeline/answer_questions.py`, A's approved-history answer provider for B's Questions port (FR-06, A-06). `task_runtime` connects it when `ANALYZER_PROVIDER=ollama`; the scripted provider still reports answers as not connected. The full suite ran 107 tests, all passing, with 4 PostgreSQL-only skipped; the A standard-library selection passed 53. Real-model answer quality, browser/Docker runs and teammate review remain open. See the [session](sessions/2026-11-13-a-answer-provider.md) and A-OF-10/A-OF-11.


## Addendum: Kubernetes deployment, 2026-12-05 (Europe/London)

On the task branch `feat/k8s-deployment` from develop 8d9520a (uncommitted at recording), the requester asked for a Kubernetes deployment after the course teacher recommended gaining Kubernetes experience; the agreed order is Kubernetes, then observability, then answer-quality evaluation. `k8s/` deploys the same image as Compose to minikube: PostgreSQL as a StatefulSet with a PVC, two Web replicas, one worker whose pod clones the configured branch by URL (optional read-only token in a git-ignored Secret file), generated ConfigMap/Secret. The worker heartbeat is now refreshed during long model calls (A-OF-13a). Verified with the scripted provider and a public sample repository: crash recovery and retry, database persistence across pod deletion, Web self-healing and long units without restarts. Not run: the private project repository, a real model (OF-27), another member's reproduction. See [ADR-0004](../decisions/ADR-0004-kubernetes-deployment.md), the [Kubernetes runbook](../runbooks/K8S_RUNTIME.md), the [session](sessions/2026-12-05-k8s-deployment.md) and OF-26 to OF-28.

Same day, after an independent AI review of that work: the worker heartbeat thread now runs only during a model call and only for its budget, so a worker stuck elsewhere is restarted rather than hidden (A-OF-13b); the sync sidecar stops promptly on SIGTERM; manifests were hardened and the cluster image got its own tag `iacd-runtime:k8s`. Re-verified in minikube; 117 tests pass. Missing PostgreSQL/Git timeouts in B's and A's modules are recorded as OF-29. Still uncommitted.

A second review the same day led to small fixes (sync-script trap and input checks, a warning when the source branch is rewritten, corrected restart timing) and recorded OF-30 (no heartbeat while a large plan is frozen). 117 tests pass; still uncommitted.

A third, narrower review on 2026-12-06 led to three small script fixes (oversized fetch intervals rejected, a failed rewrite check no longer reported as a force-push, a password check that never matched removed) and a correction: re-deploying to minikube after the second review had not been separately authorized. No cluster state was changed in this round. 117 tests pass; still uncommitted.

On 2026-12-10 the requester asked to push this work and have BossCat9099 review it: committed on `feat/k8s-deployment` and proposed to develop in a pull request (hash and PR number backfilled later). Not merged.

## Addendum: timeline graph, 2026-12-11 (Europe/London)

On the task branch `feat/timeline-graph` from develop 8d9520a (uncommitted at recording), the requester asked for the planned timeline graph after agreeing to a design mock-up. The Timeline view now opens with a decision map: approved records on an equally spaced time axis (undated last), arcs between records whose change-set evidence names the same files, and a folder-by-record matrix; selecting a record opens its usual detail. `GET /api/v1/timeline/graph` supplies the nodes, links and the files set aside as common. Links show shared files only, not causal or superseding relations; a reviewer-declared relation would need a schema change and is not planned. 114 tests and the workspace browser check pass. See the [session](sessions/2026-12-11-timeline-graph.md), [contract 6.2](../architecture/B_DATA_AND_API_CONTRACT.md#62-timeline-graph) and the acceptance entry.

## Addendum: task-linked diagnostic logs, 2026-12-11 (Europe/London)

On the task branch `feat/task-diagnostic-logs` branched from `feat/k8s-deployment` (`4a16e4d`, open as PR #11 to `develop`, not merged; uncommitted at recording), standard-library structured task-linked logging was added to `task_runtime/` for TN-09 / SC-09 (NFR-03 -> R-08 -> TN-09 -> SC-09, VIEW-DEP) without changing `pipeline/`, `review_app/` or the database schema. New operational-only settings `LOG_FORMAT` (`text` default locally, `json` set for Web and worker in `compose.poc.yaml` and `k8s/config.env`) and `LOG_LEVEL` (default `INFO`) are validated at startup; `contextvars` + `ContextFilter` propagate `task_id`/`attempt` (including into external loggers and the heartbeat thread during active model calls) and clean up on task exit; Web routes uvicorn loggers through the same formatter and correlates `request_id` on manual sync/retry via ASGI middleware in `build_app()`. Worker stages (`source`, `plan`, `analyse` with `file`/`commit`/`group` model step, `store`, `finish`, `recover`) and stable events (including a single ERROR `task_failed` per failed attempt with traceback only on unexpected errors) are covered by 14 new tests (`tests/test_task_logs.py`; full suite 131 run, 127 passed, 4 PostgreSQL-only skipped) and a local SC-09 demonstration in both `json` and `text` modes. Compose, Kubernetes and a real model were not run. See [ADR-0005](../decisions/ADR-0005-task-diagnostic-logs.md), the updated [Compose](../runbooks/C_RUNTIME.md#diagnose-a-failed-task) and [Kubernetes](../runbooks/K8S_RUNTIME.md#diagnose-a-failed-task) runbooks, [acceptance](../validation/ACCEPTANCE.md), [session](sessions/2026-12-11-task-diagnostic-logs.md) and OF-31 to OF-33.

## Addendum: runtime monitoring, 2026-12-15 (Europe/London)

On the local branch `feat/runtime-metrics` from develop 8d9520a (uncommitted at recording), a read-only metrics exporter (`task_runtime/metrics.py`), Prometheus and a Grafana dashboard were added in an optional `compose.monitoring.yaml`, after the requester relayed the teacher's advice to make the running state visible. Web, worker and schema are unchanged. 120 tests run, 116 passed, 4 PostgreSQL-only skipped. A Compose run the same day checked the dashboard, worker interruption and retry, a database outage and a real-model task on a synthetic four-commit source; it also found OF-34. See [ADR-0006](../decisions/ADR-0006-runtime-monitoring.md), the [runbook](../runbooks/MONITORING.md) and the [session](sessions/2026-12-15-runtime-monitoring.md).

## Addendum: local integration and NFR measurements, 2026-12-15 (Europe/London)

The requester asked to merge the open work locally and measure. Local branch `integration/final-demo` (not pushed) combines develop 8d9520a with `feat/k8s-deployment`, `feat/timeline-graph`, and the then-uncommitted diagnostic-log and monitoring changes. The only conflicts were sections appended to the same documents; both sides were kept. 143 tests pass on PostgreSQL, none skipped. NFR-02 and NFR-03 were measured repeatedly, see [acceptance](../validation/ACCEPTANCE.md) and the [session](sessions/2026-12-15-nfr-measurements.md). PRs #11 and #12 are unchanged and still unreviewed.

## Addendum: selected versioned document import, 2026-12-15 (Europe/London)

On the local task branch `feat/document-import` based on `integration/final-demo` (`ba95d31`, uncommitted at recording), minimal FR-01 / AC-01 support for explicitly selected, versioned repository documents was added without changing the database schema, HTTP API, contracts, or commit-unit prompts/keys. `SOURCE_DOCUMENTS` (off by default, max 20 sorted relative POSIX paths, no wildcards) is wired into `RuntimeConfig`, `compose.poc.yaml`, `.env.example` and `k8s/config.env`. `pipeline/extract_documents.py` reads selected files read-only from the frozen Git revision (attributed to each document's last-modifying commit, reporting five non-fatal `not_imported` reasons) and splits them into contiguous 1,200-character Markdown chunks; `pipeline/build_units.py` appends `selected-document` units after commit units; `pipeline/analyze_units.py` runs line-number selection (`a-document-prompts-v1` / `a-document-analyser-0.1`, step `document_part`, headings/tables/code/blank lines unnumbered, schema `enum` + programmatic validation, verbatim reason lines) and unifies `requested_configuration()` with `task_runtime/pipeline_bridge.py`. Structured `document_imported`/`document_not_imported` logs, `coverage()` notices, Review evidence line-range labels (`review_app/static/app.js`), and `ScriptedDemoProvider` support were added. Verified: exact commit-unit regression match on `demo-source`, 18 new tests in `tests/test_documents.py`, 161 run / 157 passed / 4 skipped on SQLite, 161/161 passed on disposable PostgreSQL 17.10, 57/57 stdlib-only pipeline tests, `node --check review_app/static/app.js`, and a Docker Compose + `qwen3.5:4b-q4_K_M` real-model run (`iacd-docs`) on a 3-commit fixture repo (ADR-0003: 1 candidate with verbatim reason, no rejected alternatives; `DOCKER_STARTUP_DIAGNOSIS.md`: 0 candidates; missing path surfaced in coverage; UI verified; repeat sync reused 5/5 units). Standalone discussion exports remain not implemented; known limits include re-analysis after document edits, possible commit/document duplicate proposals, and that real citations do not guarantee correct AI judgement. See [ADR-0007](../decisions/ADR-0007-selected-documents.md), [C_RUNTIME.md](../runbooks/C_RUNTIME.md), [ACCEPTANCE.md](../validation/ACCEPTANCE.md), and the [session](sessions/2026-12-15-selected-documents.md).

## Addendum: failed-task configuration-change fix (OF-37), 2026-12-15 (Europe/London)

On `feat/document-import` (after commit `b46321c`), `task_runtime/service.py` and `task_runtime/worker.py` were updated so a `Failed` task blocks polling and manual Sync (`retry_required`) only while `last.config_digest == config.config_digest` (shared `blocks_new_work()`), aligning with `B_DATA_AND_API_CONTRACT.md` §5.3 without changing schema, API paths, `config_digest` or analysis keys. `retry()` now refuses retrying an older failed task after settings change with HTTP 409 `task_configuration_changed` (still returning saved receipts for replayed `mutation_id`s). Verified with 5 new tests across `tests/test_c_runtime.py` and `tests/test_documents.py` (166 run / 162 passed / 4 skipped on SQLite; 166/166 on PostgreSQL 17.10), unchanged 6.1 commit-unit regression digest, and an isolated scripted Compose regression check (`iacd-fix`: 5/5 analysis-phase interruptions recovered with 0 duplicates; 5/5 repeats reused 80/80 units with 0 record changes; kept separate from formal NFR totals). See **OF-37**, [ADR-0003](../decisions/ADR-0003-c-task-execution.md#update-2026-12-15-europelondon-failed-tasks-block-only-matching-settings), [ACCEPTANCE.md](../validation/ACCEPTANCE.md), and the [session](sessions/2026-12-15-failed-task-config-fix.md).

## Addendum: local document-import integration, 2026-12-15 (Europe/London)

`feat/document-import` (`b46321c` selected versioned documents + `5352d46` OF-37 failed-task configuration-change fix) was merged locally into `integration/final-demo` (`--no-ff`, merge commit `0213c2b`) atop the NFR measurement commit (`c74bb39`). Only three append-only Markdown files conflicted (`OPEN_FINDINGS.md`, `PROJECT_STATE.md`, `ACCEPTANCE.md`); both sides were preserved with NFR measurements first and document import + OF-37 second (OF-34 through OF-37 each appear once, zero code conflicts). Post-merge checks passed: 166 run / 162 passed / 4 skipped on SQLite, 166/166 on disposable PostgreSQL 17.10, and exact 6.1 commit-unit regression digest match on `demo-source` (`8d9520a`). Not pushed.

## Addendum: interface navigation and typography, 2026-12-15 (Europe/London)

`feat/ui-navigation` (from `b46321c`) was merged locally into `integration/final-demo` twice: `14e7f35` with a simplified interface, then `84ae43a`, which restores the earlier layout at the requester's choice and keeps the one-screen columns, always visible review buttons, collapsible evidence, record stepping and the Map / Records switch, with one type scale. Only static files, the two browser checks and Markdown changed; there were no conflicts. After `84ae43a`: 166 tests run on SQLite (4 skipped) and 166 on disposable PostgreSQL, no failures; both browser checks passed without JavaScript errors; the commit-unit regression digest is unchanged. The local demo `iacd-demo` was rebuilt and its stored data is unchanged (26 analyses, 27 pending candidates, 11 completed tasks, no reviews). Checked only in headless Chrome. Not pushed and not reviewed by a teammate. See the [session](sessions/2026-12-15-ui-navigation.md).

## Addendum: final integration and acceptance, 2026-12-15 (Europe/London)

The requester merged PR #13 (`integration/final-demo`) into `develop` as 878a3a0; PRs #11 and #12 became merged with it. GitHub shows no review by another member. `main` is unchanged. The final version then ran from a fresh clone on the computer of David Fernandes, so AC-17 passed. The proposed result is 16 requirements satisfied, 2 partly satisfied (FR-01, FR-03) and 1 not in scope (FR-10). On `docs/final-acceptance` the README, acceptance plan and C runbook were updated and ADR-0008 was added; no code changed. Open: the acceptance of all ADRs by the three members (OF-39) and the known limits in [OPEN_FINDINGS](OPEN_FINDINGS.md). See the [session](sessions/2026-12-15-final-acceptance.md).

## Addendum: runtime gap fixes (W1–W5), 2026-12-16 (Europe/London)

After committing the 17 acceptance-doc changes on `docs/final-acceptance` (`499e325`), five runtime gaps were fixed and verified locally on branch `fix/runtime-gaps` (not pushed or merged; schema versions B=2 and C=1, API formats, `config_digest` and existing analysis keys are all unchanged):

1. **W1 (OF-36, OF-30):** incremental commit planning reusing validated commit evidence from the latest compatible `tasks.plan` (`reuse_version: "1"`), plus per-commit planning heartbeats. Planning a +1 commit update on the 49-commit `develop` clone over a Windows Docker bind mount dropped from 183.0 s to 1.17 s (1 commit read, 49 reused).
2. **W2 (OF-26):** startup recovery in `Worker.recover()` recovers `Running` tasks of every `SOURCE_CONFIG_ID`, bumps `fence`/`version`, preserves `INTERRUPTED`, logs per-configuration `tasks_recovered` and leaves `Queued` tasks of other configurations untouched.
3. **W3 (OF-35):** runtime default `ANALYZER_TIMEOUT=120`, `ANALYZER_KEEP_ALIVE=30m` for analysis and questions, single automatic retry on `ProviderTimeout` in `WatchedProvider.generate()` (not on questions or non-timeout errors), and `max_output_tokens=4096` with `output_limit` error on `done_reason == "length"` — all kept outside `config_digest` and analysis keys.
4. **W4 (OF-21, C-OF-02):** `scripts/full_backup.py` backs up and restores all 13 PostgreSQL tables and sequences via `pg_dump`/`pg_restore`, with immediate temp-DB verification, SHA-256 manifests and empty-target/no-running-writer guards; verified end to end with real-model restores (including a `Running`-task snapshot).
5. **W5 (OF-27):** `k8s-real-model/` Kustomize overlay runs minikube with a real local `qwen3.5:4b-q4_K_M` model served by an external GPU Ollama container on `127.0.0.1:11435` via `http://host.minikube.internal:11435` (verified end to end in profile `iacd-model`; `k8s/` stays `scripted` by default).

Full test suite: 198 run / 194 passed / 4 skipped on SQLite, 198/198 passed on disposable PostgreSQL 17.10. Real-model E2E, scripted NFR-02/NFR-03 regressions and `iacd-runtime:final` <-> `iacd-runtime:gaps-test` upgrade/rollback passed. `iacd-demo` remained untouched. All ADRs remain `Proposed` (OF-39). See [ACCEPTANCE.md](../validation/ACCEPTANCE.md#runtime-gap-fixes-2026-12-16-europelondon) and the [session](sessions/2026-12-16-runtime-gaps.md).

### Later on 2026-12-16: second check and demonstration upgrade

The fixes passed a second check, outdated sentences in ADR-0003 and ADR-0004 were corrected, and the requester approved upgrading `iacd-demo` to this branch, updating the defence files and opening a pull request into `develop`. This replaces "`iacd-demo` remained untouched" above. The requester merges the pull request. See [ACCEPTANCE.md](../validation/ACCEPTANCE.md#second-check-and-demonstration-upgrade-2026-12-16-europelondon).

## Addendum: setup from a ZIP file, 2026-12-16 (Europe/London)

PR #14 was merged into `develop` (09d9ab7) and PR #15 into `main` (8f53733). The teacher now requires the source code in the submission; the team submits a ZIP. The README has a new quick start, `.env.example` selects a small sample repository shipped in `samples/`, and the setup was tested from an unpacked ZIP with an NVIDIA card, on CPU only and without a model. No application code changed. See the [session](sessions/2026-12-16-setup-from-zip.md).

## Addendum: decisions accepted, 2026-12-17 (Europe/London)

PR #16 was merged into `develop` (a5b2922) and PR #17 into `main` (27b6d71). The requester reported that all three members accept ADR-0001 to ADR-0008 (2026-12-16), so OF-39 is closed. The architecture document now describes the implemented system; only discussion exports are marked as not implemented. No application code changed. See the [session](sessions/2026-12-17-decision-acceptance.md).

## Addendum: outdated sentences corrected, 2026-12-17 (Europe/London)

PR #18 was merged into `develop` (4e696e8) and PR #19 into `main` (aad3d2c). A teammate's check and a second search found sentences that still described finished work as open. They are corrected in the README, the runbooks, the B contract and ADR-0002. No application code changed. See the [session](sessions/2026-12-17-outdated-sentences.md).
