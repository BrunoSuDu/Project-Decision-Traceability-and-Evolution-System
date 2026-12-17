# Open findings

Checkpoint: 2026-10-28, Europe/London, during local A/B merge reconciliation. B's component evidence is dated 2026-10-23; A's standalone evidence is dated 2026-10-25. The current requester confirms role B; identifying name is unconfirmed. A's saved sessions identify their requester as BossCat9099; C's identity remains unknown. These component results do not establish full PoC integration. See the [reconciliation session](sessions/2026-10-28-ab-merge-reconciliation.md).

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-01 | The workbook Architecture sheet still has pending drawing paths | Open; three Markdown view drafts now exist | Team review, then an authorized workbook update; unassigned |
| OF-02 | Both initial commits were published and integrated through PR #1 at a8b4d58 | Resolved under the user's explicit initialization-only review exception | Normal teammate review remains required for later PRs; see the session backfill |
| OF-03 | develop was published, configured with origin/develop and synchronized to the PR #1 merge | Resolved at the verified merge checkpoint | No further remote action performed during work-plan authoring |
| OF-04 | Four useful files were reused from local origin/bosscat; branch/team ownership is unconfirmed | Reuse authorized in current chat; integration limited to four files | Confirm attribution/team ownership before team-level acceptance; unassigned |
| OF-05 | B review/timeline/questions/task interfaces and A standalone Git acquisition/grouping/AI analysis exist; normal B startup still has no real A/C services | Components implemented separately; full PoC pending | Connect actual adapters/worker using the [handoff](../planning/B_TO_AC_HANDOFF.md); preserve original sources and [acceptance boundaries](../validation/ACCEPTANCE.md) |
| OF-06 | A proposed git-CI-tutorial-LAIA, main at 0c2d00869f78d4291e921abaa418f81433635527, with 15 commits | Source selected for A standalone run; shared team adoption pending | B/C confirm the demonstration cases; explicit-reference grouping is exercised by fixtures because this history has no references; see A-OF-01 |
| OF-07 | Extractor uses first-parent diffs; path-based lifecycle observations do not follow every rename/branch relationship | Known limitation | Assess against demonstration history; never infer a reversal or reason from file removal alone; unassigned |
| OF-08 | B Web + PostgreSQL Docker checks passed on 2026-10-23; A analysis + Ollama NVIDIA run passed on 2026-10-25 | Separate component packages verified historically | Full Web/worker/database recovery, source boundary and teammate reproduction remain pending; the engine was unavailable during this reconciliation and was not launched |
| OF-09 | GitHub review protections and CI enforcement are not established by Markdown policy | Unverified | Fresh service evidence and authorized configuration; unassigned |
| OF-10 | ADR-0001 rationale is a new proposal explaining an existing workbook structure | Proposed | Team decision with actual reviewer/date and alternatives; unassigned |
| OF-11 | A implements Git message/diff provenance and explicit-reference grouping; selected text-document/discussion import remains absent | FR-01 incomplete; FR-02 component fixtures passed | Add explicitly selected versioned documents/discussion exports, source identities and missing-material cases; do not ingest generated outputs as fresh evidence |
| OF-12 | The current requester confirms role B; A saved sessions identify BossCat9099 as their requester/member A; requester name, C identity and team adoption remain unconfirmed | Roles partially clarified with attributed sources | Confirm actual identities/approvers when recording contributions; do not infer identity from Git/OS; see [A session](sessions/2026-10-25-a-evidence-units.md) |
| OF-13 | The work plan uses A/B/C responsibilities; B is confirmed by the current requester and A is attributed in its sessions; capacity, deadlines and shared contracts remain open | Detailed A/B work exists; shared agreement pending | Complete M0 in the [work plan](../planning/PLANO_TRABALHO_EQUIPA_PT.md) and [B outline](../planning/B_DESIGN_OUTLINE.md); separate proposed source/key choices from team approval |
| OF-14 | Saved handoff lagged the work-plan commit/merge | Corrected in the current summary using local history | d2548d1 and 8e3a933 observed locally; no fresh remote status/review/CI claim; see [B session](sessions/2026-10-23-b-design-contracts.md) |
| OF-15 | B storage composes into caller transactions; task/coverage ports and key vectors ready, C lifecycle/storage still proposed | SQLite/PostgreSQL B component verified; shared integration open | A/C review concrete schemas/vectors, then implement task/fence/manifest/coverage writes and real services |
| OF-16 | Local declared identity and Python/SQLAlchemy stack implemented; integrated identity/exposure and team adoption open | Partially clarified; [ADR-0002](../decisions/ADR-0002-b-review-implementation.md) | B/C review identity, PostgreSQL behavior and deployment needs; dates/capacity unknown |
| OF-17 | Assistant launch reproduced OTel socket cleanup error; subsequent user manual launch of same version succeeded | Engine healthy at the 2026-10-23 checkpoint; exact launch-context/transient-state difference unknown | Failure logs retained, analytics socket recreated by successful startup; no quarantine/update/reset was applied; [diagnosis follow-up](../runbooks/DOCKER_STARTUP_DIAGNOSIS.md) |
| OF-18 | First flow used only SQLite; native PostgreSQL 17.10 B component checks passed on 2026-10-23 | B target-database gap addressed historically; deployment remains open | The 43-test B suite passed then, including concurrency/recovery. Current combined SQLite checks skip four PostgreSQL-only cases; no new PostgreSQL run is claimed. Full worker/runtime reproduction remains required for NFR-07 |
| OF-19 | Native Windows initdb misencoded the Unicode installation path | Test setup fixed and verified | Helper copies binaries into an ASCII temporary directory, runs hidden loopback cluster and removes the copy/data; see extension session |
| OF-20 | Question/task tests use labelled in-process substitutes; no actual A AI or C worker ran in those B checks | Explicit B integration boundary; A later ran standalone | Normal startup reports not connected; A/C supply real adapters and semantic/operational evidence |
| OF-21 | B schema v2 backup excludes future C tables/configuration; declared identity is local/demo | Open full-system integration work | B/C agree next migration, complete-schema recovery and intended identity/exposure before full runtime acceptance |
| OF-22 | Agent-context socket probe failed in Docker runtime directory; manual Desktop subsequently recreated its endpoint successfully | Earlier probe observation retained; permanent directory/data corruption not established | Deeper launch/token/transient-state explanation requires a dedicated comparison if it recurs; no repair is needed for current B test execution |
| OF-23 | A's a0859f9 merge omitted B findings OF-14 through OF-22 and left inconsistent shared summaries | Reconciled locally on 2026-10-28; publication and a repair PR into A's branch now authorized, outcomes pending at the pre-publication checkpoint | Restored all existing IDs, preserved historical sessions and reconciled A/B scope; see the [repair/publication session](sessions/2026-10-28-ab-merge-reconciliation.md); teammate review and merge remain separate |
| OF-24 | A accepted candidate citations to unavailable binary evidence, while B storage correctly rejected them | Local repair rejects unavailable citations, preserves evidence/raw output and changes prompt/analyser identity; synthetic A -> B checks passed | Real payload/model and worker wiring remain pending; see [contract checks](../../tests/test_a_b_contract.py) and the repair session |
| OF-25 | After the merge, A's standard-library Docker test image discovered B tests requiring Web/database dependencies | Test entry point now selects only the four A/shared modules; 44 standard-library checks and Compose profile parsing passed | Actual repaired container execution was not rerun because the engine was unavailable; full development suite remains separately available |
| A-OF-01 | Demonstration source proposed by member A (BossCat9099): `git-CI-tutorial-LAIA`, main, 15 commits, HEAD 0c2d008, kept locally and git-ignored. It has no explicit PR/issue references, so FR-02 grouping is shown on it only through the single-commit fallback | Proposed; supersedes the "not selected" part of OF-06 once B/C confirm | B/C confirmation; an explicit-reference case may need another source or fixtures |
| A-OF-02 | A's AnalysisInput shapes, canonical keys and actual B storage boundary now have synthetic cross-component checks | Structural/storage gap addressed locally on 2026-10-28; key algorithm adoption and real payload integration remain open | [Three checks](../../tests/test_a_b_contract.py) cover documented/unknown/zero candidates, preserved unavailable evidence/originals, approval and repeat import. They do not establish model quality or actual service wiring; A/B/C still confirm keys |
| A-OF-03 | A bare `#N` in prose is taken as an explicit reference (a false-positive risk); `owner/repo#N` matches `#N` only when `--github-repo` is supplied | Known limitation | Reviewer sees the captured references; revisit if the demonstration source uses issue references |
| A-OF-04 | `qwen3.5:4b-q4_K_M` is 3.3 GB against 4096 MiB of VRAM on A's GTX 1650 Max-Q; the KV cache at num_ctx 8192, and an embedding model loaded alongside, may force part of it onto the CPU | Measured 2026-10-25: 65% GPU / 35% CPU split, peak 2869 MiB VRAM, 327 s for 15 units (README table). With an embedding model loaded as well: unmeasured | Measure again when similarity grouping adds the embedding model; consider a smaller num_ctx; member A |
| A-OF-05 | Ollama's embeddinggemma-2 page lists a 256K context; Unsloth's model page says 8,192 tokens | Unresolved | Check the model metadata after an approved pull (`ollama show`); member A |
| A-OF-06 | The analysis grounding check proves a quoted reason exists in the cited text, not that it is a reason | Known limitation | Prompt wording plus human review; evaluate on the real cases; member A |
| A-OF-07 | The first real run (qwen3.5:4b-q4_K_M, a-prompts-v1) proposed 1 candidate in 15 change sets. It missed the GitHub Actions workflow (#2) and the model add/remove (#5/#6). It invented no reason, and the one candidate's reason is correctly unknown, but it cites only the commit message | Open: recall looks low | Compare with A's manual ground truth; tune the prompt (a-prompts-v2) and re-run; member A |
| A-OF-07a | 2026-10-25 addendum to A-OF-07: a ground-truth template and `pipeline/score_analysis.py` now exist | Open | A writes the ground truth in `docs/validation/ground_truth/`, then scores before and after any change; member A |
| A-OF-09 | With one commit per change set (the only grouping available on the demonstration repository), #5 8af5228 (adds `app/data/model.pkl`) and #6 e098b17 (removes it) are analysed separately. The model never sees them together, so prompt tuning alone cannot find that reversal | Open; recorded at the requester's direction | Grouping is the bigger lever: a strategy that groups related commits (e.g. similarity, or the same path added then deleted) without inferring a reason. The scorer marks such a decision `partial` when it is found from only one of its commits; member A |
| A-OF-08 | The compose setup was verified only on Linux with the nvidia profile and the test service; the cpu/amd profiles and Windows/macOS Docker Desktop were not run | Unverified | A teammate runs the PowerShell instructions; member A to coordinate |

## Resolved in the setup

- OF-R01: Git quoted Unicode paths instead of retaining the original file name. Reproduced by an acceptance test; fixed with NUL-delimited name/status output and parsing. All seven extractor checks passed afterward. See the [session](sessions/2026-10-23-collaboration-setup.md). This closure concerns the tested Unicode case, not all possible path encodings or operating systems.

Member-prefixed IDs (A-OF-nn) coexist with OF-01 through OF-25. The nine B entries OF-14 through OF-22 were restored from develop at e761dbe after the A merge omitted them; earlier session histories are unchanged. Append later evidence and explicit closure outcomes rather than silently removing findings.

## Member C entries, 2026-10-28

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| C-OF-01 | `compose.poc.yaml` / `runtime.Dockerfile` parsed but images were not built: Docker Hub unreachable in the verification environment | Open | Member C builds and runs on a team machine, records `docker compose ps` and the walkthrough |
| C-OF-02 | C runtime tables use their own `runtime_schema_version`; B's backup/restore does not include them | Proposed; extends OF-21 | B/C agree the combined migration and full-system backup |
| C-OF-03 | B's Tasks panel shows "Synthetic test task; no real worker execution" for any synthetic task, although the C worker really executes (only the AI is scripted) | Open | B adjusts the wording for real-worker/synthetic-analysis tasks |
| C-OF-04 | The frozen plan (A's units document) is stored as task JSON | Accepted for the small demo source | Revisit for large histories |
| C-OF-05 | Worker uses ANALYZER_PROVIDER=ollama through A's OllamaProvider, but no real-model run through the worker has happened | Open | Run with an Ollama profile on the demonstration repository; members A/C |
| C-OF-01a | 2026-10-28 addendum to C-OF-01: `compose.poc.yaml` built and ran on the requester's Windows PC (Docker Desktop 29.8.2); crash/retry/persistence verified in containers | Resolved for the requester's machine; teammate reproduction still open (AC-17) | [Docker evidence](../validation/evidence/2026-10-28-c-docker-run.txt) |
| C-OF-06 | A's demonstration source `BossCat9099/git-CI-tutorial-LAIA` returned "Repository not found" for member C's account | Open | Member A shares access, or the team agrees on another source; the Docker run used this project's develop history instead |

## Member A entries, 2026-11-13

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| A-OF-10 | Questions returned 503 "answer service not connected": no `AnswerProvider` existed and `task_runtime` passed none | Implemented on `feat/a-answer-provider` (uncommitted at recording): `pipeline/answer_questions.py`, connected when `ANALYZER_PROVIDER=ollama`; scripted-model checks through B's real `answer_question` passed. See the [session](sessions/2026-11-13-a-answer-provider.md) | Run a real model on approved demonstration decisions and record answers; teammate review; member A |
| A-OF-11 | Answer retrieval ranks approved decisions by shared words only, and provenance (model, `a-answer-prompts-v1`) is carried in `limitation` because B's `AnswerOutput` forbids extra fields | Known limitation, proposed design | Consider embedding similarity (A-OF-05) and a B contract field for answer provenance (B/A agreement) |
| A-OF-10a | 2026-11-13 addendum to A-OF-10: prompt v2 with thinking answered a real question with valid citations through B's `answer_question`, and refused an unanswerable one | Real-model smoke test passed in the web container; Web UI after image rebuild still to confirm | Rebuild image, repeat in the UI, then evaluate on a deliberately reviewed approved set; member A |
| A-OF-12 | Integrated analysis with num_ctx 16384 on a 4 GiB GPU / 15 GiB RAM laptop: Ollama's `llama-server` was killed by the Linux OOM killer (about 5.3 GB RSS, 39% CPU offload); retry succeeded after closing other applications. Answers with thinking take 80–100 s | Observed 2026-11-13 | Document memory needs for small machines; consider a smaller num_ctx with a new SOURCE_CONFIG_ID; members A/C |
| A-OF-13 | The worker container reports `unhealthy` during long model calls, because its heartbeat is written only between units and each unit took more than 120 s on this hardware | Observed 2026-11-13; no restart happens | Member C: heartbeat during long calls or a larger `--max-age` |


## Kubernetes deployment entries, 2026-12-05 (Europe/London)

Recorded on the task branch `feat/k8s-deployment` from develop 8d9520a, uncommitted. See the [session](sessions/2026-12-05-k8s-deployment.md) and [ADR-0004](../decisions/ADR-0004-kubernetes-deployment.md).

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| A-OF-13a | 2026-12-05 addendum to A-OF-13: a daemon thread now rewrites the heartbeat every `WORKER_HEARTBEAT_SECONDS` (default 15), also during a model call. A unit test covers a slow provider; in minikube, with every scripted unit taking 150 s, the worker had 0 restarts after 210 s and a heartbeat 1.2 s old | Fixed in the working tree, uncommitted. Not repeated with a real model or under Compose | Repeat a real-model Compose run and check `docker compose ps` stays healthy; members A/C |
| OF-26 | When `SOURCE_CONFIG_ID` changes while a task is Running, that task stays Running indefinitely: startup recovery selects only tasks of the current configuration (`task_runtime/worker.py`, `recover`). The Tasks page and `GET /api/v1/tasks/{id}` show only the current configuration's tasks, so the stuck task is invisible and cannot be retried there. Seen in minikube: the task of the replaced test configuration `k8s-test-slow` is still Running 0/3 in the database | Open; existing behaviour, applies to Compose as well. The runbook says to wait until no task is Running before changing configuration | Recover Running tasks of every configuration at startup (there is only one worker), or block configuration changes while a task runs; member C |
| OF-27 | Pods cannot reach a model yet. Ollama on the Windows host did not answer on `localhost:11434`; from pods, `host.minikube.internal:11434` was refused and `host.docker.internal` was unreachable. No Ollama runs in the cluster | Open; Kubernetes defaults to the scripted provider | Either a host Ollama listening on all interfaces or an in-cluster Ollama with GPU access, then one real-model task; until then real-model runs use Compose |
| OF-28 | The Kubernetes deployment ran on one Windows machine only, with a public sample repository (`octocat/Hello-World`) and the scripted provider | Partial evidence for AC-13, AC-17 and NFR-01 | The private project repository with a read-only token, update detection after a new commit (AC-08), and another member's reproduction (AC-17) |

### Review entries, 2026-12-05 (Europe/London)

After an independent AI review of the uncommitted Kubernetes work (findings and outcomes in the [session](sessions/2026-12-05-k8s-deployment.md#review-and-revision-same-day)).

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| A-OF-13b | 2026-12-05 addendum to A-OF-13a: the review found that an unconditional heartbeat thread would also keep a stuck worker "healthy". The thread now refreshes the heartbeat only during a model call, for at most `ANALYZER_TIMEOUT` (or the scripted delay) plus 60 s; the main loop beats between tasks and before each unit; writes are atomic | Revised and unit-tested (slow call refreshed; no call or an over-budget call lets the heartbeat age; thread stops with the loop); slow scripted units re-checked in minikube. Not run with a real model | Repeat a real-model Compose run; members A/C |
| OF-29 | PostgreSQL connections (`review_app/database.py`, `make_engine`) have no connect/statement timeout or keepalive, and A's extractor runs `git` without a timeout (`pipeline/extract_commits.py`). A hang there blocks the worker indefinitely | Open; existing behaviour. Under Kubernetes the liveness probe now restarts such a worker after about 4 to 4.5 minutes; under Compose nothing does | Add bounded timeouts in the owning modules; members B (database) and A (extractor), with C |
| OF-30 | A task freezes its plan (every commit and diff of the branch, through A's extractor) before the first per-unit heartbeat, and no heartbeat is written meanwhile. For a large history this could outlast the liveness limit, so the worker would be restarted at the same point on every retry | Open; not reachable with the demonstration sources (this project's `develop` is under 1 MiB as a bare clone). Found in the second review, 2026-12-05 | A heartbeat during extraction (progress callback) or a longer limit before larger sources are used; members A/C |

## Task-linked diagnostic logs entries, 2026-12-11 (Europe/London)

Recorded on the task branch `feat/task-diagnostic-logs` from `feat/k8s-deployment` (`4a16e4d`), uncommitted. See the [session](sessions/2026-12-11-task-diagnostic-logs.md) and [ADR-0005](../decisions/ADR-0005-task-diagnostic-logs.md).

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-31 | Logs are emitted to process stderr only and have no central log store: container logs are lost when a Compose container is removed/recreated or a Kubernetes Pod is deleted/replaced, and Kubernetes keeps only the current and `--previous` container logs | Open; accepted for the single-host PoC (central log storage such as Loki is deferred as Not Now in ADR-0005) | Revisit after the course observability lecture or if retained post-mortem history across container/Pod replacements is needed; member C |
| OF-32 | No runtime metrics (`/metrics`, Prometheus, Grafana dashboards or alerts) exist to measure worker throughput, unit latency trends or queue depth over time | Open; deferred as Not Now in ADR-0005 because SC-09 requires task-linked failure diagnosis rather than time-series metrics | Revisit after the course observability lecture or when a concrete operational question (for example "is the worker keeping up?") requires metrics; member C |
| OF-33 | `review_app/database.py:107` (`make_engine`) calls `create_engine(...)` without `hide_parameters=True` (confirmed `engine.hide_parameters == False`). A SQLAlchemy `StatementError` traceback includes `[parameters: ...]`, which during `Task.plan`, `Evidence`, `AnalysisRun.original_ai_output` or `Candidate` writes can expose diffs, commit messages, raw model output or candidate text | Open in member B's module; `review_app/database.py` was not modified. As defense in depth, `task_runtime/logging_setup.py` hides `StatementError` bound parameters when formatting tracebacks in C's runtime logs | Proposed fix for member B: pass `hide_parameters=True` to `create_engine(...)` in `review_app/database.py:107` so standalone `review_app` and any non-`task_runtime` caller are protected too; member B |

## Runtime monitoring entries, 2026-12-15 (Europe/London)

Recorded on `feat/runtime-metrics`. OF-26 to OF-33 are on the unmerged Kubernetes and diagnostic-log branches.

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-34 | Analysing the same commits first with the scripted provider and then with a real model in one database fails with `immutable_change_set`, even under a new `SOURCE_CONFIG_ID`: the stored change set includes the `synthetic` label. Reproduced on 2026-12-15; a clean database succeeded | Open; it keeps synthetic and real data apart, but the error message does not say so. Workaround: one database per provider | Decide whether to refuse the mix at startup with a clear message; members B/C |
| OF-35 | One analysis call to `qwen3.5:4b-q4_K_M` ran until the 300 s timeout on a small commit, as the first call after Ollama had unloaded the idle model. The task failed correctly and a retry of the same input completed in 20 s. Analysis calls set no output limit (`num_predict`), unlike answers (1500 tokens); whether the call generated endlessly or the GPU stalled is unknown. Seen once on 2026-12-15 | Open | Consider an output limit for analysis (changes the configuration digest) and keeping the model loaded during demonstrations; members A/C |
| OF-36 | Planning a task takes time proportional to the whole history, even when every unit is reused: about 36 s for 67 one-file commits and 115 s for this repository's 26 units. The worker starts one Git process per commit step and per changed file; on a Windows bind mount each call took 121 ms, against 1 ms for a copy inside the container | Open | For demonstrations use a small source repository or keep the clone in a container volume (as the Kubernetes deployment does); later, plan only new commits; member C |

## Failed-task configuration-change fix, 2026-12-15 (Europe/London)

Recorded on `feat/document-import`. OF-36 is used on `integration/final-demo`.

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-37 | A latest `Failed` task blocked polling and manual Sync (`retry_required`) even after runtime settings changed (such as removing a failing path from `SOURCE_DOCUMENTS` or raising `ANALYZER_NUM_CTX`), while `retry()` still ran the old frozen manifest under mismatched settings unless `SOURCE_CONFIG_ID` was renamed | Fixed on `feat/document-import` (2026-12-15): `blocks_new_work()` in `task_runtime/service.py` (shared with `task_runtime/worker.py`) now checks `last.config_digest == config.config_digest`, and `retry()` returns HTTP 409 `task_configuration_changed` when settings changed after queuing (preserving prior idempotent receipts). Verified on SQLite (166 run, 162 passed, 4 skipped), PostgreSQL 17.10 (166/166) and an isolated 5-trial NFR-03 / 5-repeat NFR-02 Compose regression check | Team review before integrating into `develop`; member C |

## Answer generation with the real model, 2026-12-15 (Europe/London)

Recorded on `fix/answer-generation`.

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-38 | Questions returned 503 with `qwen3.5:4b-q4_K_M`: the model used the whole 1500-token output limit for thinking in 4 of 4 trials, so no answer was produced. All unit tests passed because they use a fake provider | Fixed in the working tree: no thinking, claims before status in the schema, then a second model call that checks every claim (`a-answer-prompts-v5`). Answers can still be wrong: 13 of 16 development questions were answered as expected, 1 was invented and 2 were mostly off topic | A (owner of the module) reviews the change; a labelled question set is needed before any accuracy claim |

## Status updates after the final integration, 2026-12-15 (Europe/London)

Recorded on `docs/final-acceptance` from `develop` at 878a3a0. The earlier entries are unchanged.

| ID | New status | Evidence / what remains |
| --- | --- | --- |
| C-OF-01a, OF-28 | AC-17 passed with Docker Compose on a second computer | [Acceptance](../validation/ACCEPTANCE.md#ac-17-setup-on-another-members-computer). Kubernetes was not reproduced by another member |
| OF-32 | Closed: metrics, Prometheus and a Grafana dashboard exist | [ADR-0006](../decisions/ADR-0006-runtime-monitoring.md) |
| OF-38 | Fixed and merged into `develop` (6713674, PR #13) | [ADR-0008](../decisions/ADR-0008-local-model-checked-answers.md). A labelled question set is still needed |
| OF-39 | Open: ADR-0001 to ADR-0008 are Proposed. No acceptance by the three members is recorded | Each member confirms personally; then record names and date in the ADRs |

## Runtime gap fixes, 2026-12-16 (Europe/London)

Recorded on `fix/runtime-gaps` based on `docs/final-acceptance` (`499e325`, code identical to `develop` at `878a3a0`). Earlier entries are unchanged. See [ACCEPTANCE.md](../validation/ACCEPTANCE.md#runtime-gap-fixes-2026-12-16-europelondon) and the [session](sessions/2026-12-16-runtime-gaps.md).

| ID | New status | Evidence / what remains |
| --- | --- | --- |
| OF-36 | Fixed on `fix/runtime-gaps` | `pipeline_bridge.build_plan()` reuses validated commit evidence from the latest compatible `tasks.plan` (`reuse_version: "1"`) and reads only new or changed commits. Verified byte-for-byte identical plans and analysis keys against `878a3a0` on `parcel-tracker` and `develop` (49 commits); on a Windows Docker bind mount, planning a +1 commit update on the 49-commit `develop` clone dropped from 183.0 s to 1.17 s (1 commit read, 49 reused). Full history is still read on the first run or when `max_diff_lines`, `repo_id`, `branch` or `synthetic` changes |
| OF-30 | Fixed on `fix/runtime-gaps` | `build_plan()` invokes `worker.heartbeat()` after each commit read from Git (no unconditional background thread). Unit-tested for heartbeat refresh per commit and ageing during a stalled commit read; initial 49-commit bind-mount plan stayed healthy |
| OF-26 | Fixed on `fix/runtime-gaps` | `Worker.recover()` recovers `Running` tasks of every `config_reference` at startup, bumps `fence` and `version`, preserves the `INTERRUPTED` message for metrics, and logs one `tasks_recovered` entry per configuration. `Queued` tasks of other configurations stay `Queued`. Verified by unit and metrics tests |
| OF-35 | Mitigated on `fix/runtime-gaps` | Runtime default `ANALYZER_TIMEOUT` lowered from 300 s to 120 s; `ANALYZER_KEEP_ALIVE` defaults to `30m` for analysis and questions; `WatchedProvider.generate()` retries once automatically on `ProviderTimeout` only (never on questions or non-timeout errors); worker passes `max_output_tokens=4096` and rejects `done_reason == "length"` with `output_limit`. All operational guards stay outside `config_digest` and `analysis_key`. Verified with unit/socket tests and real `qwen3.5:4b-q4_K_M` (`ollama ps` showed ~29 min retention; paused-container timeout retried automatically and completed in 1 attempt) |
| OF-21, C-OF-02 | Full PostgreSQL backup fixed on `fix/runtime-gaps`; declared demo identity remains open | `scripts/full_backup.py` dumps all 13 B+C tables and sequences with `pg_dump --format=custom --no-owner`, verifies every backup immediately in a disposable database (`iacd_verify_*`), writes a SHA-256 JSON manifest without secrets, and restores transactionally into an empty database only (refusing corrupt checksums, non-empty targets and running `web`/`worker`/`metrics`). Verified with unit tests and real-model restores into fresh Compose projects (including a snapshot taken while a task was `Running`). `.env` and the source Git repository must be backed up separately; `review_app backup` remains unchanged for portable B-only logical archives |
| OF-27 | Fixed on `fix/runtime-gaps` (Windows/Docker Desktop minikube) | `k8s-real-model/` overlay configures pods to reach an external GPU Ollama container bound to `127.0.0.1:11435` via `http://host.minikube.internal:11435`; `k8s/` keeps `scripted` as default. Verified end to end in minikube profile `iacd-model` with `qwen3.5:4b-q4_K_M`: initial 5/5 analysis, review + 2 questions, AC-08 update with W1 reuse, AC-13 force-deleted worker recovery + post-reclone W1 reuse, 0 unexpected restarts, and model outage + retry. Linux host-gateway address differs and is untested; private repository with token and teammate K8s reproduction remain open (OF-28) |

## Decisions accepted, 2026-12-17 (Europe/London)

Recorded on `docs/accept-decisions` from `develop` at a5b2922. Earlier entries are unchanged.

| ID | New status | Evidence / what remains |
| --- | --- | --- |
| OF-39 | Closed: ADR-0001 to ADR-0008 are Accepted by the three members, 2026-12-16 | Reported by the requester in chat; see the [session](sessions/2026-12-17-decision-acceptance.md). No separate written confirmation from each member |
| OF-10 | Closed for the current decision: ADR-0001 is Accepted | Same session. The author and date of the original workbook structure stay unknown |
