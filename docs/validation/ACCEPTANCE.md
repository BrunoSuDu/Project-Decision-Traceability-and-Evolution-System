# Acceptance plan and evidence

Source: Requirements and Tech Selection sheets of the [engineering package](../PL2_Engineering_Package_v2.1.xlsx). The current result is in [final acceptance status](#final-acceptance-status-2026-12-15-europelondon) and in the [full PoC matrix](#full-poc-matrix), both dated 2026-12-15. The other dated checkpoints retain their original environments, revisions and results. Component/scripted tests, real-model execution and decision quality have different scopes.

## Integrated execution boundary, 2026-10-29

This section describes the system before the final version. It is kept as history.

Implementation baseline: `develop` at `8cde777` (PR #8), with A's corrected `a-prompts-v1.1` / `a-analyser-0.2`, B review storage and C's real worker/task/coverage service. The [runtime guide](../runbooks/C_RUNTIME.md) is the current startup reference; the old component handoffs are dated checkpoints.

The 2026-10-28 manual Windows/Docker NVIDIA run used this repository's local `develop` at that revision, an RTX 3070 Ti Laptop GPU (8 GiB), PostgreSQL 17 and `qwen3.5:4b-q4_K_M`. With context 16384, the task/API reported `Completed`, 20/20 required units, no failed/pending units and 24 stored candidates. An earlier context-8192 task failed after six completed units on `input_too_large`; those six candidates were preserved, explaining the later 30-item Inbox. These runtime observations came from the local task/coverage/candidate APIs; no new portable raw-evidence bundle or test rerun is supplied by this documentation update.

This establishes the real acquisition/grouping/inference-to-storage path on one source/configuration. It does not establish candidate accuracy, complete real-data review/retry/update acceptance, a connected answer provider, full-schema backup/restore or acceptance of proposed ADRs. Qualitative inspection found what/why confusion, proposed/open items overstated as adopted decisions, inaccurate summaries and maintenance/merge noise. The ground-truth template is still unfilled; no precision/recall result is claimed. Group/source time is not a verified decision date.

The earlier C scripted checkpoints below retain their recovery/idempotency/persistence scope. They are not evidence that those scenarios were rerun with the real model. Context/model changes after a failed manifest currently require a new source configuration reference; the [documented workaround](../runbooks/C_RUNTIME.md#context-changes-after-a-failure) does not mark that implementation limitation fixed.

## Available component evidence

The following checkpoints are historical observations, not reruns on the combined tree. Current reconciliation checks are recorded separately below.

Command: python -B -X utf8 -m unittest discover -s tests -v.
Environment: Windows, Python 3.10.11, Git 2.47.1.windows.2.
Result: seven tests passed after fixing Unicode path parsing. See [tests](../../tests/test_extract_commits.py) and the [session](../memory/sessions/2026-10-23-collaboration-setup.md).

Coverage: root/later commit metadata and changes; rename paths; Unicode paths; binary detection; diff truncation and skip markers; file-lifecycle observations; CLI JSON export outside a disposable source repository. This is partial acquisition evidence, not a pass for FR-01 or the full read-only integration boundary.

### 2026-10-25: evidence and change-set builder (member A, assistant-run)

Command: python3 -B -X utf8 -m unittest discover -s tests -v.
Environment: Linux 6.18.56, Python 3.14.8, Git 2.56.0. Revision: uncommitted working tree on feat/a-evidence-analysis based on 8e3a933.
Result: 18 passed: the original 7 extractor checks plus 11 builder checks. The builder checks cover reference parsing, explicit-reference grouping with a single-commit fallback, an inserted custom strategy, partition validation, binary/truncated/skipped availability, rename locators, deterministic identity and a CLI run. They also include an `input_digest` match against B's synthetic baseline vector.
Limitation: shape conformance is checked by field sets and rules in the tests, not by B's pydantic models. This is partial AC-01/AC-02 component evidence, not a pass. See the [session](../memory/sessions/2026-10-25-a-evidence-units.md).

### 2026-10-25: LLM analysis step with fake providers (member A, assistant-run)

Same command and environment as above, uncommitted working tree on e475cb6. Result: 34 passed (16 new). The new checks cover a zero result, a documented reason quoting verbatim source text, an unknown reason for the add-then-delete binary case, an invented reason, unsupported quotes, broken or malformed output, citations outside the change set, no response or an empty response, provider errors, verification of quotes taken from diffs, a refused changed input, key stability, and the Ollama request shape through a fake transport. Limitation: no real model was called, so the semantic quality of the analysis is untested (AC-03 not run).

### 2026-10-25: Part A in Docker (member A, assistant-run)

Commands: `docker compose -f compose.analysis.yaml --profile test run --rm tests` -> 34 passed in python:3.12-slim with no GPU. Then `--profile nvidia up -d --wait ollama-nvidia`, `run --rm analyzer pull` and `run --rm analyzer run` on git-CI-tutorial-LAIA main @ 0c2d008 -> 15/15 change sets completed in 327 s, with the source unchanged afterwards. Environment: Arch Linux, Docker 29.9.0, Compose 5.6.0, ollama/ollama:0.40.3, qwen3.5:4b-q4_K_M, GTX 1650 Max-Q. Limitation: one run on one machine; cpu/amd profiles and Windows/macOS not run; analysis quality not evaluated (1 candidate from 15 units, see A-OF-07). See the [session](../memory/sessions/2026-10-25-a-docker.md).

### 2026-10-25: ground-truth scorer (member A, assistant-run)

Command: python3 -B -X utf8 -m unittest discover -s tests -v on the host (as above), working tree on 31a07a3. Result: 43 passed (9 new). They cover found/missed/wrong counts and ratios, a decision spread over two change sets (partial), duplicates, invented and missed reasons, failed units, ignored examples, refused ground truth and the CLI. Limitation: the scorer is an evaluation aid. There is no ground truth yet, so AC-03 has not been run. See the [session](../memory/sessions/2026-10-25-a-scoring.md).

## Current A/B reconciliation verification

Working tree: local `fix/reconcile-a-b-merge`, based on A merge `a0859f93a2706063c46f8bdb49617ca67308eb99` with develop `e761dbe3a2df7826cc64dc865ec8625b9280176a` as its second parent, 2026-10-28. Scope and actual check results are in the [reconciliation session](../memory/sessions/2026-10-28-ab-merge-reconciliation.md). Historical B database/browser/Docker checks and A's real Ollama run above remain evidence for their named revisions and environments.

The merge exposed a concrete compatibility error: A could mark a proposal complete while citing binary/skipped/missing evidence, which B rejects as `unavailable_citation`. The corrected analyzer retains those evidence records but permits citations only to captured available/truncated text. Prompt/analyzer versions changed to `a-prompts-v1.1` / `a-analyser-0.2`, so the new rules do not reuse the earlier analysis key.

Targeted command: `.venv/Scripts/python.exe -B -X utf8 -m unittest tests.test_a_b_contract tests.test_analyze_units.AnalysisWithFakeProvider tests.test_analyze_units.AnalysisIdentity -v`; 17 passed. The three new A-to-B checks use actual B Pydantic models, canonical keys and SQLite storage with synthetic documented/unknown/zero results. They preserve binary evidence while citing the original message, and check that approval plus same-key reimport retains the human edit, original proposal and raw output. They also check approved-only timeline/context and a changed key for the new configuration. A's additional standard-library check rejects unavailable candidate/reason citations before completion.

| Final check on the reconciled working tree | Actual result |
| --- | --- |
| `.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s tests -v` | 83 discovered in 14.201 s: 79 passed, four PostgreSQL-only checks skipped on SQLite |
| `.venv/Scripts/python.exe -S -B -X utf8 -m unittest -v tests.test_extract_commits tests.test_build_units tests.test_analyze_units tests.test_score_analysis` | All 44 standard-library A/shared tests passed in 11.412 s; site packages disabled |
| Compose test-service JSON and `nvidia`/`amd`/`cpu` configuration validation | Passed; A test service selects only the four standard-library modules above; no Docker daemon/container execution |

The combined suite includes the final citation correction and all three A-to-B regressions. The pre-existing Starlette/httpx deprecation warning remains; expected fault-injection cases print storage-failure diagnostics while passing. Native PostgreSQL, browser and real-model checks were not rerun; their older successful checkpoints retain their original scope.

This reconciliation does not call a real model or start the complete Web/worker/database system. Synthetic A-to-B contract checks establish only the exercised payload/storage behavior; they do not measure extraction quality or implement the missing worker and answer provider. No Docker container or GPU run is claimed for this checkpoint.

## Requirement-linked acceptance

### Initial B review component checkpoint (historical)

Source: local `feat/b-review-flow` working tree based on 8e3a933; see the [implementation session](../memory/sessions/2026-10-23-b-review-implementation.md) and [runbook](../runbooks/LOCAL_RUN.md). Requester role B confirmed; tests and code authored/executed by the assistant.

Environment: Windows, Python 3.10.11, pinned FastAPI/SQLAlchemy stack, SQLite temporary databases; headless installed Chromium browser. Commands: `.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s tests -v` (21 passed: seven extractor, 14 review checks), and `.venv/Scripts/python.exe -B -X utf8 scripts/verify_review_browser.py` (ten scenario groups passed, no JavaScript page errors, owned server/browser cleaned up).

| AC link | Observed B component result | Remaining limit |
| --- | --- | --- |
| AC-04/AC-05 | Save stays pending; approve/reject work; approved-only history, original/AI/human provenance and actor/time preserved | Synthetic inputs, declared demo identity; real A/C integration pending |
| AC-11 | A new application instance retains saved content/reviews in the same database; browser reload retains approval | Full Web/worker/PostgreSQL restart not run |
| AC-12 | Completed zero/normal analyses reuse results; approved edits and unique counts remain | C's production key vectors/polling/manifest integration pending |
| AC-13 | Invalid later candidate rolls back the whole new run; stale writes conflict; lost-response retry adds exactly one event | Worker interruption/startup fencing and PostgreSQL concurrency not run |
| AC-14 | Saved browsing and review operate with no AI client/credentials | Future AI-dependent actions and their unavailable behavior not implemented |
| AC-15 | Candidate detail exposes exact synthetic source/run/configuration metadata and original output | Real model/provider/provenance integration pending |
| AC-19 | Synthetic seed/review do not read or modify a real source repository | Full real-source before/after integration check not run |

At this initial checkpoint, the PostgreSQL adapter/Compose harness existed but Docker Desktop startup failed. No further Docker start or repair was attempted after the user reported the dialog. The later independent checkpoint below adds PostgreSQL and B workspace-interface evidence; neither establishes full PoC acceptance.

### Independent B completion checkpoint

Working tree: `feat/b-review-flow` at base `8e3a933`, 2026-10-23, Europe/London. Environment: Windows/Python 3.10.11, constrained dependencies, actual PostgreSQL 17.10 through a hidden disposable native cluster, SQLite and installed headless Chrome. Assistant authored/executed the checks. Inputs/adapters remain explicitly synthetic. Commands and preservation/failure evidence are in the [session](../memory/sessions/2026-10-23-b-independent-completion.md).

| Command / check | Observed result |
| --- | --- |
| `python -B -X utf8 -m unittest discover -s tests -v` | 43 discovered: 39 passed, four PostgreSQL-specific checks skipped |
| `python -B -X utf8 scripts/verify_postgres.py` | All 43 passed on PostgreSQL 17.10; cluster stopped and disposable data removed |
| `python -B -X utf8 scripts/verify_review_browser.py` | Ten review scenario groups passed, zero JavaScript page errors |
| `python -B -X utf8 scripts/verify_workspace_browser.py` | Ten workspace scenario groups passed, zero JavaScript page errors |
| `node --check` on both JS files; `pip check`; constrained install dry run | Passed; no broken installed requirements |

| AC / supporting checks | Verified component result | Integration limit |
| --- | --- | --- |
| AC-04/05/11/12/13/15 | Original review suite now also runs on PostgreSQL; concurrent edits yield one winner; concurrent same-key analysis produces one reusable result | Actual C completion/receipt/fencing and runtime restart remain pending |
| AC-06/14 | B questions use approved versions/sources, preserve human provenance, bypass AI for empty history, reject wrong references/malformed output, expose outage, report context change | Synthetic answer adapter; no real AI semantic-quality evidence |
| AC-07 | Approved timeline sorts known source times before undated entries, separates review time, paginates and opens source detail | Real acquisition/grouping and later import walkthrough pending |
| AC-09 | B lists four states/progress/errors/attempts, invokes configured sync and expected-version retry, confirms lost response with same request ID | Synthetic task adapter; real task storage/worker not present |
| AC-11/13 supporting recovery | v1 -> v2 preserves approved history/receipts; backup restores originals/reviews/zero runs across PostgreSQL and SQLite; corrupt/nonempty targets fail atomically | Present B schema only, not C task data or complete operational recovery |
| AC-06 consistency | PostgreSQL approved records and supplied-Session coverage retain one snapshot during a concurrent approval; transaction released before adapter call | C must implement coverage using that Session; actual source observations unknown |
| NFR-02 supporting contract | Canonical key vectors/typed payloads generated and checked against code; changed source/configuration changes identity | A/C algorithm adoption and real pipeline identity remain pending |

Screenshots under ignored `.local/` were visually inspected for desktop timeline/questions and mobile tasks; browser assertions also check mobile overflow and unconnected A/C states. All owned QA servers/browsers stop. Docker was not launched. Starlette's test-client deprecation warning remains; pinned tests pass. No FR/NFR full-system requirement is promoted to Passed by this checkpoint.

### Actual B Docker checkpoint

After the user manually started Desktop, `scripts/verify_review_docker.py` built the existing Dockerfile and ran the actual base `compose.review.yaml` with a unique disposable project/volume and a random loopback Web port. Final run: 2026-10-23T22:27:45Z–22:28:22Z, Desktop 4.35.1/Engine 27.3.1, Compose 2.29.7, Linux Python 3.12.15 and PostgreSQL 17.11. All nine scenario groups passed and all owned containers/network/test volume were removed. The manually started Desktop remained running. No real source ingestion, AI or C worker was involved.

| AC link | Actual result |
| --- | --- |
| Packaging/supporting NFR-07 | Existing project image builds with constrained Linux dependencies; independent PostgreSQL and Web start healthy; empty database is not silently seeded |
| AC-04/05/12/13 | Save remains pending, exact mutation retry is idempotent, stale review conflicts, approval/rejection and original/human provenance survive |
| AC-07 | Approved history/timeline, separate source/review time and undated-last behavior work over container PostgreSQL |
| AC-14 | Actual missing A/C services are explicitly unavailable; unknown coverage remains null |
| AC-04/07 UI | Headless Chrome loads container-served history/timeline and responsive mobile layout with zero JavaScript page errors |
| AC-11/13 supporting recovery | Container CLI backup restores exact evidence/review content into a new database; deleting/recreating containers while retaining the named volume preserves approvals; repeated seeding creates no duplicates |

Evidence: ignored `.local/iacd-b-verify-55e2ee369987/summary.json`, individual build/startup/API-support/backup/recreation/cleanup logs and desktop/mobile screenshots. A prior run under `.local/iacd-b-verify-62de4790ad83/` also passed. The final helper additionally keeps resolved credentials solely in memory and records a sanitized configuration check. See the [session](../memory/sessions/2026-10-23-b-docker-verification.md). Existing 43-test/native database and browser checkpoints remain separate observations; they were not counted as rerun inside this image. Full A/C integration, worker recovery, real-source read-only behavior and another member's reproduction remain pending.

### Full PoC matrix

Status updated on 2026-12-15 for `develop` at 878a3a0. The earlier statuses are in the Git history of this file. Details and evidence: [final acceptance status](#final-acceptance-status-2026-12-15-europelondon).

| ID | Requirement | Planned check and expected evidence | Current status |
| --- | --- | --- | --- |
| AC-01 | FR-01 | Import commits/diffs, selected versioned documents and an optional supplied discussion export; retain content/revisions/URLs or IDs and report missing material | **Partial.** Commits, diffs and selected versioned documents are imported, and a missing document is reported. Discussion exports are not implemented |
| AC-02 | FR-02 | Shared explicit PR/issue references form a change set; an unlinked commit forms its own; retain source membership without assuming one decision | **Passed** with the real model: two commits that name #3 formed one change set; commits without a reference stayed alone |
| AC-03 | FR-03 | Formatting-only input yields zero candidates; documented reasons cite evidence; removing reason evidence yields Unknown | **Partial.** With the real model, the formatting-only commit gave no candidate and documented reasons cite evidence; the unknown-reason rule passed with a scripted model. Decision quality is not measured |
| AC-04 | FR-04 | Edit title/description/reason; approve one and reject another; only approved history appears in queries | **Passed**: one proposal edited and approved, one approved, one rejected; history shows only approved records |
| AC-05 | FR-05 | Inspect original evidence/proposal alongside later human edits, status and review time; human additions retain their origin | **Passed**: the AI proposal stays unchanged next to the reviewer version, status and time. Reviewer identity is declared, not authenticated |
| AC-06 | FR-06 | Ask one question; cite exact approved record/source revisions and coverage; flag newer detected/imported work awaiting analysis/review | **Passed** for citations, the "insufficient evidence" result and the pending-review notice. Answers can be wrong: 13 of 16 development questions were as expected |
| AC-07 | FR-07 | Sort approved records by earliest linked commit time, display review time separately, open evidence, and preserve records on later import | **Passed**: approved records in source-time order, with separate review time; they stayed unchanged after later imports |
| AC-08 | FR-08 | New branch changes queue once without manual sync; unchanged source queues nothing; completed zero-candidate results remain valid | **Passed**: new commits started one task without a manual sync after 3.6 s (first computer) and 8.1 s (second computer); an unchanged branch started none |
| AC-09 | FR-09 | Trigger sync, observe Queued/Running/Completed/Failed, inspect an error and retry a failed task | **Passed**: manual sync, the four task states, error messages and Retry work with the real worker |
| AC-10 | FR-10 | Multi-repository correlation | Not Now; excluded from PoC |
| AC-11 | NFR-01 | Restart application and worker; evidence, decisions, review data and task records retain content and status | **Passed**: all containers were removed and recreated; evidence, decisions, reviews and tasks were unchanged |
| AC-12 | NFR-02 | Repeat unchanged source/configuration; reuse completed analysis and retain unique counts and approved edits | **Passed**: 1600 of 1600 units reused in 30 repeated syncs, 0 duplicates, 3 approved edits unchanged |
| AC-13 | NFR-03 | Simulate failure and worker interruption; startup marks leftover Running tasks Failed with an interruption error; manual retry creates no duplicate decisions | **Passed**: 38 of 38 counted interruptions recovered after one Retry, 0 duplicates (scripted model); one interruption also passed with the real model |
| AC-14 | NFR-04 | Disable AI; browsing/review of stored material works; AI-dependent actions expose service unavailability | **Passed**: with the model stopped, browsing and saving a review worked, and a question returned a clear 503 |
| AC-15 | NFR-05 | Trace a candidate to repository, branch, analysed revision, analysis time and model/prompt configuration version | **Passed**: a decision leads to its repository, branch, revision, analysis time, model, prompt version and settings |
| AC-16 | NFR-06 | Run the same package under two supported configurations without source edits | **Passed**: the same image ran with a scripted and with a real model, changed only by settings |
| AC-17 | NFR-07 | Another member starts Web/API, one worker and database, then demonstrates import, review, timeline, chat and update detection | **Passed** on 2026-12-15 on the computer of David Fernandes (member C); see the [evidence](evidence/2026-12-15-final/ac17-evidence-2026-12-15-212439-passed.txt) |
| AC-18 | C-01 | Record the selected small repository/branch and snapshot; import available branch history without adding arbitrary-scale/range requirements | **Passed**: each deployment reads one configured repository and branch, and every run records its revision |
| AC-19 | C-02 | Compare source files/refs before and after import/analysis/review; verify read-only source access and internal-only review changes | **Passed**: the source is mounted read-only and had no changes after import, analysis and review |

The timeline's source time and review time are not verified historical decision dates. A cited historical record does not establish the latest code or deployment state.

## Planned delivery gates

| Stage | Evidence required | Current state |
| --- | --- | --- |
| Task PR into develop | Applicable extractor/application checks, source/doc consistency, another member's review | Final version merged in PR #13 on 2026-12-15 with passing local tests. GitHub shows no review by another member. CI is not configured |
| Integrated PoC | End-to-end acceptance on a named source snapshot, recorded configuration and known limitations | Reached on 2026-12-15 for `develop` at 878a3a0, except AC-01 and AC-03 (partial); AC-10 is not in scope |
| Release PR from develop to main | Reviewed source revision, passed applicable checks, documented release/startup and recovery procedure | Not established |
| Authorized deployment | Exact deployed revision/artifact identity, healthy startup, restart/persistence evidence and recovery result | Not run |

Choose CI/deployment products only after evaluating the architecture-derived criteria. The existing exploratory Python/Docker files do not require a final stack selection.

## Evidence recording

For each executed check record the AC ID, tester/assistant, recorded time, source and application revisions (or identified working-tree state), configuration, environment, input, command/procedure, expected/actual result, raw evidence location and limitation.

Use Not run, Failed, Passed or Blocked with evidence. Record limited component coverage explicitly. Keep secrets and sensitive source content out of published evidence. Correct a result by appending a new observation, preserving the earlier failure and its fix.

## Member C runtime checkpoint, 2026-10-28

Environment: Linux, Python 3.13.18, SQLite and a disposable native PostgreSQL 16.15 cluster; scripted provider (no model); a synthetic 4-commit fixture source. See the [C session](../memory/sessions/2026-10-28-c-runtime.md) and [end-to-end evidence](evidence/2026-10-28-c-runtime-e2e.txt). Full suite on PostgreSQL: 95 run / 95 passed; on SQLite: 91 passed / 4 PostgreSQL-only skipped.

| AC link | Observed C result | Remaining limit |
| --- | --- | --- |
| AC-08 | New commit detected by polling creates exactly one task; unchanged branch creates none; only the new unit is analysed | Synthetic fixture source, not the demonstration repository |
| AC-09 | Web sync/retry drive the real task service; four states, attempts and errors visible in B's UI; idempotent request IDs | B's UI wording for synthetic tasks says "no real worker execution" |
| AC-11 | Web and worker restarted; tasks, attempts and candidates still present in PostgreSQL | Docker volume persistence not run |
| AC-12 | Repeat sync reuses all analysis keys (no AI call); approved edit survives a later import | Real model identity not exercised |
| AC-13 | `kill -9` during a task -> next start marks it Failed (interrupted), stale attempt refused, retry completes the remaining unit without duplicates | Single worker only |
| AC-16 | Same code with scripted/SQLite and ollama/PostgreSQL configurations from the environment; no secret in digests | Ollama path not executed |
| AC-17 | Runbook and Compose file for Web + worker + PostgreSQL | Not yet reproduced by another member; images not built |
| AC-19 | Source HEAD, status and object count unchanged after runs; worker mounts the source read-only | — |

No full PoC requirement is promoted to Passed by this checkpoint.

### Member C Docker Compose run, 2026-10-28

Requester's Windows PC, Docker Desktop (engine 29.8.2, Compose v5.5.1), `compose.poc.yaml` on `feat/c-worker-runtime` (3779329 plus the scripted-delay passthrough). Scripted provider, so candidates are synthetic. Source: a git-ignored local copy of this project's `origin/develop` (b692ea3, 16 commits), because A's `git-CI-tutorial-LAIA` was not accessible to this account. See the [Docker evidence](evidence/2026-10-28-c-docker-run.txt).

| AC link | Observed in containers |
| --- | --- |
| AC-17 (partial) | `up --build` built `iacd-runtime:local`; `db` healthy, `web` on 127.0.0.1:8000, `worker` running |
| AC-08 | Polling detected the source (13/13 units); unchanged branch created no task; a new commit created one task |
| AC-13 | `docker compose kill worker` during a Running task -> on restart Failed ("Interrupted..."); sync returned `retry_required`; retry completed 14/14; attempt 1 error retained; 13 -> 14 candidates, no duplicates |
| AC-11 | `down` + `up` with the named volume: tasks and candidates preserved |
| NFR-04 | With the worker stopped, the Web/API kept serving stored candidates (run 1) |
| AC-09 | Run 1 with a missing source: task Failed with "Branch 'main' was not found in the configured source." |

Not run: Ollama profile, a teammate reproducing the start (AC-17 remains partial).

## A approved-history answer provider, 2026-11-13 (Europe/London)

Recorded in the [A answer-provider session](../memory/sessions/2026-11-13-a-answer-provider.md), working tree on `feat/a-answer-provider` from 8a31bd1, Linux / Python 3.14.10.

| Command | Result |
| --- | --- |
| `python3 -S -B -X utf8 -m unittest tests.test_extract_commits tests.test_build_units tests.test_analyze_units tests.test_score_analysis tests.test_answer_questions` | 53 passed, site packages disabled |
| `<venv>/bin/python -B -X utf8 -m unittest tests.test_a_b_contract tests.test_answer_questions -v` | 15 passed; includes an answer through B's real `answer_question`, citation checks and SQLite storage with a scripted model |
| `<venv>/bin/python -B -X utf8 -m unittest discover -s tests -t .` | 107 run, all passed, 4 PostgreSQL-only skipped |

This moves AC-06 from "no A provider" to "A provider implemented and passing B's citation checks with a scripted model". It does not establish real-model answer quality, a browser or Docker run, or PostgreSQL behaviour. AC-06 stays open until a real model answers questions on reviewed demonstration decisions.

Addendum, same day: a real-model smoke test (qwen3.5:4b-q4_K_M, num_ctx 16384, GTX 1650 4 GiB, `a-answer-prompts-v2` with thinking) answered one question with two cited claims in 80 s and correctly returned `insufficient_evidence` for an unanswerable question in 101 s. The approved records were chosen at random by the requester, so this shows the path works end to end; it is not an evaluation of answer quality. The first integrated analysis attempt on this hardware was killed by the Linux OOM killer and succeeded on retry; see the session addendum.

## Kubernetes (minikube) deployment, 2026-12-05 (Europe/London)

Requester's Windows 11 PC, minikube v1.39.0 (docker driver, Kubernetes v1.37.0), kubectl v1.37.3; `k8s/` on `feat/k8s-deployment` (develop 8d9520a plus uncommitted changes) through a git-ignored overlay. Source: `https://github.com/octocat/Hello-World.git`, `master` at 7fd1a60 (3 units). Scripted provider, so candidates are synthetic. See [ADR-0004](../decisions/ADR-0004-kubernetes-deployment.md) and the [session](../memory/sessions/2026-12-05-k8s-deployment.md).

| AC link | Observed in the cluster |
| --- | --- |
| AC-17 (partial) | `kubectl apply -k` started `db` (StatefulSet + PVC), 2 `web` pods and the `worker` pod; the init container cloned the branch; the worker detected it and completed 3/3 units; `/health` reported PostgreSQL through a port-forward |
| AC-13 | Worker pod force-deleted during a Running task -> the replacement logged "Recovered 1 interrupted task(s) as Failed"; retry through the API completed 3/3; attempt 1 kept its Interrupted error |
| AC-11 / NFR-01 | `db-0` deleted and recreated on the same PVC; candidates, tasks and runs unchanged (6, 3, 6) |
| A-OF-13 | 150 s scripted units: 0 worker restarts after 210 s, heartbeat 1.2 s old, no Unhealthy events |

Not run: the private project repository with a token, a new commit picked up by the fetch sidecar (AC-08), a real model (OF-27), another member's reproduction (AC-17 remains partial).

Re-verification after an independent review, same day: image `iacd-runtime:k8s` with the revised heartbeat (bounded to model calls), sync script and manifests. All pods Running with 0 restarts; an idle worker pod stopped in 1.9 s (the previous sidecar ignored SIGTERM and waited for the grace period); 150 s scripted calls ran 230 s with 0 restarts and a 6.5 s-old heartbeat; a worker replaced during a running call recovered the task as Failed and a retry completed 3/3 (AC-13 again). Unit tests: 117 run, all passed, 4 skipped. Details in [ADR-0004](../decisions/ADR-0004-kubernetes-deployment.md#review-and-revision-2026-12-05).

## B timeline graph, 2026-12-11 (Europe/London)

Recorded in the [timeline graph session](../memory/sessions/2026-12-11-timeline-graph.md), worktree on `feat/timeline-graph` from develop 8d9520a, Windows / Python 3.10.11, SQLite. The graph extends AC-07 (FR-07) with the files each approved record's evidence names and the links between records that share them; see [contract 6.2](../architecture/B_DATA_AND_API_CONTRACT.md#62-timeline-graph).

| Command | Result |
| --- | --- |
| `.venv/Scripts/python.exe -B -X utf8 -m unittest tests.test_timeline_graph -v` | 3 passed: approved-only order with undated last, files from diff/document evidence including a rename's old path, shared-file and same-change-set links, the common-file rule, truncation and limit validation, no common files for small histories |
| `.venv/Scripts/python.exe -B -X utf8 scripts/verify_workspace_browser.py` | Passed with no JavaScript errors in headless Chrome over synthetic data: three graph nodes with the undated one last, selection by click and by keyboard opens the record's detail, no page overflow at 390 px, graph hidden outside the Timeline view |
| `.venv/Scripts/python.exe -B -X utf8 scripts/export_b_contracts.py` | `b-api.openapi.json` regenerated with the new operation |
| `.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s tests -t .` | 114 run, all passed, 4 PostgreSQL-only skipped |

Also observed, not a scripted check: the Web view over a scratch copy of the local manual A run's review database (this repository's own history; 5 approved and 2 rejected records, reviewed 2026-10-28) showed 6 links once README.md, OPEN_FINDINGS.md and PROJECT_STATE.md (named by all 5) were set aside; hovering a link listed its shared files and selecting a record opened its detail. Not run: PostgreSQL, Docker or Kubernetes, more than a handful of records, and a teammate's review of the design.

## SC-09 / TN-09: task-linked diagnostic logs, 2026-12-11 (Europe/London)

Working tree on branch `feat/task-diagnostic-logs` branched from `feat/k8s-deployment` (`4a16e4d`), uncommitted when recorded. Environment: Windows 11, Python 3.10.11, SQLite and throwaway synthetic Git repositories outside the project directory. Requirement chain: NFR-03 -> R-08 -> TN-09 (TC-09 Observability, VIEW-DEP) -> SC-09. See [ADR-0005](../decisions/ADR-0005-task-diagnostic-logs.md) and the [session](../memory/sessions/2026-12-11-task-diagnostic-logs.md).

| Check | Result and observed evidence |
| --- | --- |
| Full unit-test suite (`python -B -X utf8 -m unittest discover -s tests`) | 131 run, 127 passed, 4 PostgreSQL-only skipped (up from 117 baseline). The 14 new tests in `tests/test_task_logs.py` verify `LOG_FORMAT`/`LOG_LEVEL` validation and config-digest invariance, `json` and `text` schemas, `commit`-step `ProviderUnavailable` (`stage=analyse`, `step=commit`, `error_code=provider_unavailable`, exact `tasks.error` match), `stage=plan` source failure, `stage=store` `DomainError`, unexpected-exception traceback vs. generic `tasks.error`, context propagation to external loggers and the heartbeat thread, post-task context cleanup, credential/diff/commit-message/raw-model-output leak checks in both formats, uvicorn logger routing, Web `request_id` correlation on manual sync/retry, and formatter SQL-parameter hiding |
| Local SC-09 demonstration (`LOG_FORMAT=json`) | Throwaway 2-commit synthetic Git repo, temp SQLite DB, `ANALYZER_PROVIDER=ollama`, `ANALYZER_OLLAMA_URL=http://127.0.0.1:9`. Ran `python -m task_runtime worker --once`, obtained `task-795d7d68220c4c228b257e3bc9513d25` from `python -m task_runtime status`, and filtered the log with one JSON filter command: `task_failed` (ERROR) showed `task_id`, `attempt=1`, `stage=analyse`, `unit_id=cs-632ea00b78191ef05450a7fc`, `unit_position=1/2`, `step=file`, `ts=2026-12-11T00:23:51.030+00:00`, `error_code=provider_unavailable`, `error_type=ProviderUnavailable` and the refused-connection error without changing application code |
| Local SC-09 demonstration (`LOG_FORMAT=text`) | Same setup with `LOG_FORMAT=text`; obtained `task-febb6544a61d403197068bb7281e0b7f` from `python -m task_runtime status` and filtered with one `grep` command: matched all 8 task lifecycle lines through `event=task_failed stage=analyse ... step=file ... error_code=provider_unavailable` |

Not checked: Docker Compose (`compose.poc.yaml`), Kubernetes/minikube (`k8s/`, `kubectl logs`, `--previous`), PostgreSQL-backed runs and a real Ollama model. SC-09 is evidenced locally only; Compose and Kubernetes verification remain open until an authorized deployment check is run.

## Repeated NFR-02 and NFR-03 measurements, 2026-12-15 (Europe/London)

Local branch `integration/final-demo` at ba95d31 (develop 8d9520a with the Kubernetes, timeline, diagnostic-log and monitoring work), image `iacd-runtime:final`. Laptop with Core i7-12700H, 32 GB, RTX 3070 Ti Laptop GPU; Windows 11, Docker 27.3.1, PostgreSQL container. Script: `scripts/measure_nfr.py`; raw data: [evidence/2026-12-15-nfr](evidence/2026-12-15-nfr/). The criteria are AC-12 and AC-13 as written above before these runs. They set no time limit, so times are observations, not passes.

| Criterion | Measurement | Result |
| --- | --- | --- |
| AC-12 / NFR-02 | 20 repeated syncs, scripted analyser, 67 units, 3 approved edited decisions | 1340 of 1340 units reused; counts and every stored decision unchanged after each repeat; 0 duplicates |
| AC-12 / NFR-02 | 10 repeated syncs, `qwen3.5:4b-q4_K_M`, this repository's 26 units, no approved decision stored | 260 of 260 units reused; counts and every stored decision unchanged; 0 duplicates |
| AC-13 / NFR-03 | Worker killed 20 times at random moments **while analysing** (scripted analyser) | 18 interruptions counted, 18 recovered; 2 tasks finished before the kill and are not counted. In 16 of 18, new units of that task were already saved |
| AC-13 / NFR-03 | Worker killed 20 times **while planning** (scripted analyser) | 20 of 20 recovered |

"Recovered" means all of: Failed with a message starting "Interrupted", retry Completed, no duplicate, and exactly one candidate per commit. From `docker compose start worker` to the Failed state took 3.4-3.7 s (median 3.5 s analysing, 3.6 s planning); this includes the Docker command. Stored decisions stayed readable in all 40 trials with the worker down (NFR-04, browsing only).

Limits: one machine, one worker, synthetic source for the interruption trials, kills by `docker compose kill` only. The database, model service and host were not interrupted in these trials. The first planning-phase set was meant to hit analysis; its raw data showed that no kill did, so the analysis-phase set was added and both are reported.

## Selected versioned documents (AC-01 / FR-01), 2026-12-15 (Europe/London)

Working tree on local branch `feat/document-import` based on `integration/final-demo` (`ba95d31`), uncommitted when recorded. Environment: Windows 11, Python 3.10.11, Git, SQLite, disposable PostgreSQL 17.10, and Docker Desktop with NVIDIA GPU (`qwen3.5:4b-q4_K_M`, `ollama/ollama:0.40.3`). See [ADR-0007](../decisions/ADR-0007-selected-documents.md) and the [session](../memory/sessions/2026-12-15-selected-documents.md).

| Check | Result and observed evidence |
| --- | --- |
| Commit-unit regression (`demo-source` at `8d9520a172f74dc65ee428b5525126633a3b827c`) | Without `SOURCE_DOCUMENTS`: 26 units, analysis-key MD5 `4646fa30f2cfd46518150832fe9321dc`, config digest `7c34387cb3f149645d8ae97da5d409cdcde6a55cf3f5ea75c8955cb04b9be9be` (exact baseline match). With `ADR-0001-web-worker-separation.md` and `ADR-0003-c-task-execution.md`: first 26 commit units kept identical MD5 `4646fa30f2cfd46518150832fe9321dc`, plus 2 distinct `selected-document` units (28 total) |
| Unit and integration tests (`tests/test_documents.py`) | 18 passed: config validation/sorting/digest invariance, all five `not_imported` reasons (`not_found`, `not_a_regular_file`, `not_text`, `empty`, `too_large`), frozen-revision isolation and read-only source check (C-02), Markdown/CRLF/Unicode/code-fence chunking round-trip, key stability across unrelated commits and document edits (NFR-02), line-number selection/validation (`invalid_citation`), duplicate candidate dropping (`dropped_candidates`), zero-candidate and no-selectable-line skipping, end-to-end worker/reuse/approved-edit preservation/frozen-plan retry/legacy coverage/structured logs without body leaks |
| Full SQLite suite (`python -B -X utf8 -m unittest discover -s tests -t .`) | 161 run, 157 passed, 4 PostgreSQL-only skipped (up from 143 baseline) |
| Disposable PostgreSQL suite (`scripts/verify_postgres.py`, PostgreSQL 17.10) | 161 run, 161 passed, 0 skipped; cluster stopped and temporary data removed |
| Standard-library A pipeline tests (`python -S -B -X utf8 -m unittest ...`) | 57 passed with site packages disabled; `node --check review_app/static/app.js` exited 0 |
| Real-model Docker Compose check (`iacd-docs`, `iacd-runtime:docs-test`, `qwen3.5:4b-q4_K_M`, `num_ctx=16384`, PostgreSQL 17) | Disposable 3-commit fixture repo with `docs/decisions/ADR-0003-c-task-execution.md`, `docs/runbooks/DOCKER_STARTUP_DIAGNOSIS.md`, and missing `docs/does-not-exist.md`. Task 1 (`task-c9b6a78eb8ad4458bec7d3518fabb311`) completed 5/5 units (3 commits + 2 imported documents): ADR-0003 yielded 1 document candidate (`Database-backed tasks with one fenced serial worker`) in 4.3 s with verbatim documented reason and no rejected alternatives; `DOCKER_STARTUP_DIAGNOSIS.md` yielded 0 candidates in 2.0 s; `docs/does-not-exist.md` logged `document_not_imported` (WARNING, `not_found`) and appeared in `/api/v1/coverage` notices (`1 selected document was not imported: docs/does-not-exist.md (not_found).`). Commit unit adding ADR-0003 also proposed a separate candidate (reason unknown). Repeat manual sync (`task-a9af7c83fca945109d49a5d4de54f308`) completed in 3.4 s with 5/5 units `reused=true`, 0 model calls, and 2 candidates unchanged. Fixture repo HEAD and status remained unchanged |
| Live Web UI check (`http://127.0.0.1:8000`, `iacd-docs`) | Review view displayed all 5 ADR-0003 document evidence cards with `docs/decisions/ADR-0003-c-task-execution.md · lines 1–11` through `lines 38–46`, exact revision `58a0bcb68d9935e3b6954a5dd9921d8426484b77` and verbatim documented reason (0 JS console errors); Tasks & coverage displayed the missing-document notice and both 5/5 Completed tasks |

Remaining AC-01 / scope limits: **standalone discussion exports remain not implemented**, so AC-01 stays partial and is not promoted to Passed. Not run: Kubernetes deployment with `SOURCE_DOCUMENTS`, full project history with `SOURCE_DOCUMENTS` and real AI, formal ground-truth scoring of document candidates, or teammate reproduction. Known design limits remain: editing a selected document triggers re-analysis and may re-propose similar candidates; the same decision may appear from both commit and document units; and real line citations do not prove the AI's judgement is correct.

## Failed-task configuration-change fix (OF-37), 2026-12-15 (Europe/London)

Working tree on `feat/document-import` atop `b46321c`, Windows 11, Python 3.10.11, SQLite, disposable PostgreSQL 17.10, and isolated Docker Compose project `iacd-fix` (`iacd-runtime:fix-test`, `ANALYZER_PROVIDER=scripted`, `ANALYZER_SCRIPTED_DELAY=1`, `POLL_INTERVAL_SECONDS=0`, disposable 1-commit fixture repository). See [ADR-0003 update](../decisions/ADR-0003-c-task-execution.md#update-2026-12-15-europelondon-failed-tasks-block-only-matching-settings), **OF-37** in [OPEN_FINDINGS.md](../memory/OPEN_FINDINGS.md), and the [session](../memory/sessions/2026-12-15-failed-task-config-fix.md).

| Check | Result and observed evidence |
| --- | --- |
| New unit & end-to-end tests (`tests/test_c_runtime.py`, `tests/test_documents.py`) | 5 new tests passed: unchanged-settings failure still blocks Sync and polling even after a new commit; changed settings let polling and manual Sync create a new task while preserving the old failed task/attempts; repeated failure under new settings returns `retry_required` without looping; retrying the old failed task after settings change returns HTTP 409 `task_configuration_changed` without mutating state/version; replaying an already-committed retry `mutation_id` after settings change still returns its original receipt; removing a failing document from `SOURCE_DOCUMENTS` recovers via polling, analyses a new commit, reuses 4/4 previously completed units and creates 0 duplicate candidates |
| Full SQLite suite (`python -B -X utf8 -m unittest discover -s tests -t .`) | 166 run, 162 passed, 4 PostgreSQL-only skipped |
| Disposable PostgreSQL suite (`scripts/verify_postgres.py`, PostgreSQL 17.10) | 166 run, 166 passed, 0 skipped |
| Commit-unit regression (`demo-source` at `8d9520a172f74dc65ee428b5525126633a3b827c`) | `26 4646fa30f2cfd46518150832fe9321dc 7c34387cb3f149645d8ae97da5d409cdcde6a55cf3f5ea75c8955cb04b9be9be` (unchanged) |
| Small-scale NFR-03 regression (`measure_nfr.py nfr03 --phase analysis --trials 5`, `iacd-fix`) | 5/5 counted analysis-phase interruptions (`finished_before_the_kill: 0`, `killed_with_new_units_already_saved: 5`), 5/5 recovered with clear interruption message, 0 duplicates, `candidates_minus_commits: 0` on every trial, browsing available 5/5, recovery time 3.25–3.56 s (median 3.48 s) |
| Small-scale NFR-02 regression (`measure_nfr.py nfr02 --repeats 5`, `iacd-fix`) | 5/5 repeats completed, 80/80 units reused, 0 repeats with any stored-record change (`seconds`: 8.84–11.48 s, median 8.86 s); no approved edit was seeded in this regression check, so it checked record counts and reuse only |

These 5-trial NFR-03 and 5-repeat NFR-02 runs are small-scale regression checks for OF-37 and are **not** combined with earlier formal NFR measurements.

## Answer generation fix (OF-38) and end-to-end run, 2026-12-15 (Europe/London)

Working tree on `fix/answer-generation` from `8befc8c`, Windows 11, Docker Compose project `iacd-e2e`, PostgreSQL 17, `qwen3.5:4b-q4_K_M`, `num_ctx=16384`, and a small sample repository made for the test. A script acted as the reviewer.

| Check | Result and observed evidence |
| --- | --- |
| Before the fix | Both end-to-end questions returned 503 after about 22 s; 4 of 4 direct trials ended with an unreadable reply |
| After the fix, 16 development questions | 13 as expected, 1 invented, 2 mostly off topic; 3.8 to 23.0 s for answered questions. The same questions were used while changing the prompt, so this is not an accuracy result |
| End-to-end run | 11 of 11 steps passed: first import (5 units, including 1 document), review, update detection (3.6 s), timeline, question with an answer, question without an answer, repeated sync (6 of 6 reused), worker killed during analysis (Failed after 2.8 s, one Retry, 0 duplicates), model stopped, containers recreated, provenance and read-only source |
| Full SQLite suite | 168 run, 164 passed, 4 PostgreSQL-only skipped |
| Disposable PostgreSQL suite | 168 run, 168 passed |
| Commit-unit regression (`demo-source` at `8d9520a`) | Unchanged: `26 4646fa30f2cfd46518150832fe9321dc` |

Not run: Kubernetes, another machine, a labelled question set.

## Final acceptance status, 2026-12-15 (Europe/London)

Version: `develop` at 878a3a0 (PR #13). It has the same files as `integration/final-demo` at baa7fe5. The requirement status below is the proposal for the final defence; the team confirms it together.

| Result | Number | Requirements and constraints |
| --- | --- | --- |
| Satisfied | 16 | FR-02, FR-04 to FR-09, NFR-01 to NFR-07, C-01, C-02 |
| Partly satisfied | 2 | FR-01 (no discussion exports), FR-03 (decision quality not measured) |
| Not in scope | 1 | FR-10 (several repositories) |

| Evidence | What it covers |
| --- | --- |
| [End-to-end run](evidence/2026-12-15-final/e2e-final-version.json), 11 of 11 steps, real model | AC-01 to AC-09, AC-11 to AC-15, AC-19. The run used the final code before it was committed. A script acted as the reviewer |
| [NFR measurements](#repeated-nfr-02-and-nfr-03-measurements-2026-12-15-europelondon) | AC-12, AC-13, AC-16 and browsing in AC-14 |
| [Question check](evidence/2026-12-15-final/question-check.json), 16 questions, real model | AC-06. A development check, not an accuracy result |
| [Second computer](evidence/2026-12-15-final/ac17-evidence-2026-12-15-212439-passed.txt), real model | AC-17, AC-08 |
| Automated tests | 168 run on SQLite (4 skipped) and 168 on PostgreSQL, no failure |

### AC-17: setup on another member's computer

| Item | Recorded result |
| --- | --- |
| Tester and computer | David; Windows 11, GTX 1660 Ti (6 GB), Docker 29.8.2 |
| Version and time | Fresh clone of `develop` at 878a3a0; 20:55 to 21:24 UTC |
| Start | Four services running: database, Web/API, worker and Ollama |
| Import | 3 of 3 units completed, 2 proposals |
| Update detection | New commits seen after 8.1 s, without a manual sync; 4 of 4 units completed |
| Review and timeline | 3 decisions approved; 3 records in the timeline |
| Questions | One question answered, with 2 sources |
| Source | The sample repository was not changed |

Limits: the sample was small and synthetic, and a script ran the commands and asked the question. The file says that a proposal was reviewed in the browser, but not who clicked. Both tested computers run Windows with an NVIDIA GPU. A start with CPU only and a real model in Kubernetes (OF-27) were not tested.

## Runtime gap fixes, 2026-12-16 (Europe/London)

Branch: `fix/runtime-gaps` atop `docs/final-acceptance` (`499e325`, code identical to `develop` at `878a3a0`). Environment: Windows 11, Python 3.10.11, RTX 3070 Ti Laptop GPU (8 GiB VRAM), Docker 27.3.1, PostgreSQL 17, `ollama/ollama:0.40.3`, `qwen3.5:4b-q4_K_M`, minikube v1.39.0 (Kubernetes v1.37.0, profile `iacd-model`), image `iacd-runtime:gaps-test` (also loaded into `iacd-model` as `iacd-runtime:k8s`). Raw results are in [evidence/2026-12-16-runtime-gaps](evidence/2026-12-16-runtime-gaps/). Requirement summary counts above are intentionally unchanged.

| Check | Result and observed evidence |
| --- | --- |
| Full SQLite suite (`python -B -X utf8 -m unittest discover -s tests`) | 198 run, 194 passed, 4 PostgreSQL-only skipped (167.5 s; up from 168 baseline with 30 new tests in `test_incremental_plan.py`, `test_c_runtime.py`, `test_model_resilience.py` and `test_full_backup.py`) |
| Disposable PostgreSQL suite (`scripts/verify_postgres.py`, PostgreSQL 17.10) | 198 run, 198 passed, 0 skipped (218.3 s) |
| W1 plan & key compatibility ([w1-plan-comparison.json](evidence/2026-12-16-runtime-gaps/w1-plan-comparison.json)) | Plans generated by `fix/runtime-gaps` (full and incremental) matched unmodified `878a3a0` except for top-level `"reuse_version": "1"`, with 100% identical analysis keys on `parcel-tracker` (8 units with selected ADR, 4/8 commits read incrementally) and `develop` at `878a3a0` (46 units, 767 evidence records, 1/49 commits read incrementally) |
| W1 Docker bind-mount timing ([w1-compose-benchmark.json](evidence/2026-12-16-runtime-gaps/w1-compose-benchmark.json)) | Same host, Windows Docker `:ro` bind mount, clone of `develop` (`878a3a0`, 49 commits -> +1 commit, scripted): adding 1 commit took 182,982 ms (`iacd-runtime:final`) vs 1,167 ms (`iacd-runtime:gaps-test`, 1 read / 49 reused); repeat sync with 0 new commits took 185,130 ms vs 837 ms (0 read / 50 reused); initial 49-commit read stayed healthy with per-commit heartbeat |
| W2 cross-configuration recovery (`tests/test_c_runtime.py`) | Starting worker with config B recovered config A's `Running` task as `Failed` (`INTERRUPTED`), bumped `version` and `fence`, refused A's stale writes, left `Queued`/`Completed`/`Failed` tasks untouched, logged per-configuration `tasks_recovered`, reported 0 `Running` and 1 `interrupted` attempt in metrics, and allowed Retry after switching back to A |
| W3 real-model retention & timeout retry ([w3-real-model-check.json](evidence/2026-12-16-runtime-gaps/w3-real-model-check.json)) | `iacd-gaps` with `qwen3.5:4b-q4_K_M` (`num_ctx=16384`): initial 5/5 import completed in 102.7 s and `ollama ps` reported `29 minutes from now` (`keep_alive=30m`); with `ANALYZER_TIMEOUT=20` and `ollama-nvidia` paused then unpaused after `ProviderTimeout` (20,027 ms), the automatic single retry succeeded in 3,506 ms and completed 6/6 units in 1 attempt; `config_digest` matched the `878a3a0` baseline (`de620c7f...`) |
| W4 real PostgreSQL backup & restore ([w4-backup-restore-check.json](evidence/2026-12-16-runtime-gaps/w4-backup-restore-check.json)) | `scripts/full_backup.py` backed up and verified all 13 tables (78 rows) of `iacd-gaps` (including 2 edited+approved, 1 rejected, and a 2-attempt retried task), dropped its `iacd_verify_*` database, and restored into fresh project `iacd-gaps-restore-d2d566`: identical row counts and candidate/approved MD5 digests, first poll `unchanged` with `source_observations.id` sequence incrementing `1 -> 2`, +1 commit analysed only 1/7 units. Corrupt checksum, non-empty target and running `web`/`worker` were all refused. A second backup taken while a task was `Running` restored into `iacd-gaps-restore-run-d2d566`, recovered as `Failed (Interrupted)` at startup and completed on Retry with 0 duplicates |
| W5 Kubernetes real model ([w5-k8s-real-model.json](evidence/2026-12-16-runtime-gaps/w5-k8s-real-model.json)) | Minikube profile `iacd-model` with `k8s-real-model/` overlay -> external GPU Ollama on `http://host.minikube.internal:11435` (bound to `127.0.0.1:11435`), local read-only `git daemon` for `parcel-tracker`: all pods Running with 0 unexpected restarts; initial 5/5 real-model analysis (`synthetic=false`, `actual_model=qwen3.5:4b-q4_K_M`, 69.5 s cold-start call); 2 approved candidates -> 1 cited answer (2 claims) and 1 `insufficient_evidence`; AC-08 update read 1/5 commits (20 ms) and analysed 1/6 units; AC-13 force-deleted worker recovered and retried with 0 duplicates, and the replacement pod's next update still reused 6/7 commits from PostgreSQL (16 ms); stopping Ollama kept browsing 200, returned 503 on questions, failed a new task with `provider_unavailable`, and retried cleanly after Ollama restarted |
| Real-model E2E on clean DB ([s9-e2e-real-model.json](evidence/2026-12-16-runtime-gaps/s9-e2e-real-model.json)) | `iacd-gaps-e2e-ca1766`, `parcel-tracker` + ADR, `qwen3.5:4b-q4_K_M`: 5/5 auto-import (74.0 s), edit+approve/approve/reject review, 2-node timeline, 1 answered + 1 `insufficient_evidence` question, auto-detected 2 `#3` commits reading 2/6 commits (1,990 ms) and analysing 1/6 units, repeat sync reading 0/6 commits (973 ms) with unchanged counts and preserved edit |
| Scripted NFR regression (`scripts/measure_nfr.py`, separate from formal totals) | [NFR-02](evidence/2026-12-16-runtime-gaps/s9-nfr02-regression.json): 5/5 repeats, 20/20 units reused, 0 changes (1 approved edit kept). [NFR-03 analysis](evidence/2026-12-16-runtime-gaps/s9-nfr03-analysis-regression.json): 5/5 killed analysing, 5/5 recovered, 0 duplicates (3.34–3.39 s). [NFR-03 planning](evidence/2026-12-16-runtime-gaps/s9-nfr03-planning-regression.json): 5/5 killed planning, 5/5 recovered, 0 duplicates (3.25–3.45 s) |
| Upgrade & rollback ([s9-upgrade-rollback.json](evidence/2026-12-16-runtime-gaps/s9-upgrade-rollback.json)) | Seeded DB on `iacd-runtime:final` (`878a3a0`), upgraded to `iacd-runtime:gaps-test` (poll `unchanged`, 5/5 units reused, +1 commit read 1/5 commits, 0 duplicates, approved edit kept), rolled back to `iacd-runtime:final` (healthy, all records browsable, poll `unchanged`, schema versions still B=2 / C=1) |
| Live demonstration environment (`iacd-demo`) | Unchanged: identical container `StartedAt` timestamps, `/health` ok, 27 pending candidates, 0 approved, 11 completed tasks |

Not tested in this checkpoint: private GitHub repository clone with `SOURCE_GIT_TOKEN` in Kubernetes (no token created), Kubernetes real-model networking on Linux hosts, CPU-only inference timing, another member's reproduction of the updated branch, and browser UI scripts (no UI files changed).

### Second check and demonstration upgrade, 2026-12-16 (Europe/London)

Recorded after the table above, so its "Unchanged" row for `iacd-demo` describes the state before this upgrade. Raw values: [review-and-demo-upgrade.json](evidence/2026-12-16-runtime-gaps/review-and-demo-upgrade.json).

| Check | Result and observed evidence |
| --- | --- |
| Full suites, run again in a separate AI-assisted session | SQLite 198 run, 0 failed, 4 skipped; PostgreSQL 198 of 198 passed |
| Plans at five `develop` revisions, with ADR-0003 as a selected document | The new code, reusing each previous plan, gave the same plans (except `reuse_version`), analysis keys and configuration digest as `878a3a0`; the last revision read 1 of 49 commits (5.3 s against 52.6 s, native Windows Git) |
| Backup tool | An existing dump was restored into an empty database, a second restore was refused, and a new backup was verified |
| `iacd-demo` upgraded to `b10e0b6` | Verified backup first (13 tables, 3618 rows). The first task read all 29 commits (74.2 s) and the second read none (0.3 s). Both reused 26 of 26 units without a model call. Counts (453 evidence, 26 change sets, 26 runs, 27 candidates) and the candidate digest did not change |

The Kubernetes, model-timeout, rollback and Docker timing checks above were not run a second time; only their evidence files were read.
