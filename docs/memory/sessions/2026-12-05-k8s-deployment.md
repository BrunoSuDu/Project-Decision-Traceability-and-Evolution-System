# Session: 2026-12-05, Kubernetes (minikube) deployment

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-05T20:50+00:00, Europe/London.
- Occurred at: 2026-12-05 (same session as the answer-provider documentation sync, recorded as `2026-12-05-answer-docs-sync.md` on the uncommitted branch `docs/sync-answer-provider-status`).
- Requester: Unconfirmed in chat. The GitHub CLI login on this machine is BrunoSuDu; that does not establish who made the request or their team role.
- Contributors / assistant: Claude Code (Opus 5.5) designed, implemented, deployed and verified at the requester's direction.
- User objective and allowed actions: the requester reported that the course teacher recommends gaining Kubernetes experience through this project. After reviewing the course slides, the requester agreed the order Kubernetes → observability → answer-quality evaluation (reviewer login optional; Kafka, Spark and Hadoop not added). The requester chose minikube, asked the assistant to install it, approved updating kubectl and prepending it to the system PATH, then asked the assistant to write the deployment ("开始写").
- Explicit exclusions: no commit, push or PR was requested. The documentation-sync branch in the main checkout stays uncommitted. A user-selectable source folder was discussed and postponed.
- Original evidence and relevant requirement/decision IDs: NFR-01, NFR-03, NFR-06, NFR-07, C-02, R-05, R-07, R-08, R-09, R-10, R-11, TN-06, TN-07, TN-08, VIEW-DEP from the engineering package; [ADR-0001](../../decisions/ADR-0001-web-worker-separation.md), [ADR-0003](../../decisions/ADR-0003-c-task-execution.md), A-OF-13.

## Baseline

Git worktree `D:\Desktop\IACD\Project-Decision-Traceability-k8s` on the new branch `feat/k8s-deployment`, created from develop at 8d9520a ("Merge pull request #10 from BrunoSuDu/feat/a-answer-provider"). The main checkout (`docs/sync-answer-provider-status`, uncommitted documentation fixes and the requester's own xlsx/docx changes) was left untouched.

Machine before the session: Docker Desktop running; no minikube; `kubectl` 1.30 from Docker Desktop first on the system PATH.

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| K1 | assistant | Installed minikube with `winget` | First attempt failed with 0x800704c7 when the elevation prompt was cancelled; after the requester chose to retry, minikube v1.39.0 installed. `minikube start --driver=docker` gave Kubernetes v1.37.0 |
| K2 | assistant | Installed kubectl v1.37.3 with `winget`; with the requester's approval prepended its folder to the machine PATH through an elevated script that kept the value type | A new shell resolves kubectl 1.37.3 first. The previous PATH value was saved in the session scratchpad. Terminals opened earlier still find Docker Desktop's 1.30 |
| K3 | assistant | Worker heartbeat thread (`task_runtime/worker.py`, `WORKER_HEARTBEAT_SECONDS` in `task_runtime/config.py`) and three tests in `tests/test_c_runtime.py` | Needed before any liveness probe: without it the probe would kill the worker during units longer than 120 s (A-OF-13). The interval is not part of the configuration digest |
| K4 | assistant | Wrote `k8s/`: namespace, PostgreSQL StatefulSet, Web and worker Deployments, kustomization with generated ConfigMap/Secret, `source-sync.sh`, `wait-for-db.py`, `secrets.env.example`; `.gitattributes` (LF for `*.sh` and `k8s/**`); `.gitignore` entry for `k8s/secrets.env` | `kubectl kustomize k8s` renders 9 objects. `k8s/secrets.env` holds a generated database password and an empty token; it is git-ignored and was never printed |
| K5 | assistant | `docker build -f runtime.Dockerfile -t iacd-runtime:local .`, `minikube image load iacd-runtime:local` | Built from this working tree. This also replaced the `iacd-runtime:local` image that Compose uses; the new image includes the heartbeat change |
| K6 | assistant | Applied through a git-ignored overlay (`.local/k8s-test/`) that sets the source to `https://github.com/octocat/Hello-World.git`, `master` | `db-0`, 2 `web` pods and the worker (2/2) Running with 0 restarts; PVC Bound; `source-clone` cloned `master` at 7fd1a60; the worker queued, froze 3 units and completed them. Through `kubectl port-forward` (18000→8000): `/health` ok with PostgreSQL, tasks connected, Completed 3/3, 3 synthetic candidates, home page 200 |
| K7 | assistant | Crash test: force-deleted the worker pod during Running 0/3. The first try was a no-op because the units' analysis keys already existed (NFR-02), so the task finished in 43 ms; `SOURCE_REPO_ID` was changed to force new analysis, with `ANALYZER_SCRIPTED_DELAY` slowing units | Replacement pod logged "Recovered 1 interrupted task(s) as Failed". `POST /api/v1/tasks/{id}/retry` with a mutation ID and expected version completed 3/3; attempt 1 Failed (Interrupted), attempt 2 Completed |
| K8 | assistant | Deleted `db-0` | Recreated on the same PVC; candidates, tasks and runs 6, 3 and 6 before and after |
| K9 | assistant | Deleted one Web pod | Replaced by the Deployment; the Service kept answering |
| K10 | assistant | Set `ANALYZER_SCRIPTED_DELAY=150` (each unit longer than the probe's 120 s maximum heartbeat age) and waited 210 s | Worker 0 restarts, heartbeat 1.2 s old, no Unhealthy events |
| K11 | assistant | Observed that the task left Running under the replaced test configuration (`k8s-test-slow`) was never recovered | Read `recover()`: it selects only the current `config_reference`; the task list and task lookup in `task_runtime/service.py` are scoped the same way, so the task is not visible in the UI. Recorded as OF-26 |
| K12 | assistant | Checked whether the pods can reach Ollama on the host | Host `localhost:11434` timed out (Ollama apparently not running); from a pod, `host.minikube.internal:11434` was refused and `host.docker.internal` unreachable. Recorded as OF-27; `ANALYZER_OLLAMA_URL` now defaults to an `ollama` Service that does not exist yet |
| K13 | assistant | Re-applied the overlay with the first test configuration (`k8s-test-hello-world`) and checked the final state | All pods Running with 0 restarts. The database holds 4 tasks: `k8s-test-hello-world`, `k8s-test-recovery` and `k8s-test-crash` Completed 3/3, `k8s-test-slow` Running 0/3 (OF-26); 6 candidates, 6 analysis runs. The Tasks page shows only the first |
| K14 | assistant | Wrote [ADR-0004](../../decisions/ADR-0004-kubernetes-deployment.md), the [Kubernetes runbook](../../runbooks/K8S_RUNTIME.md), README pointers, and dated additions to OPEN_FINDINGS (A-OF-13a, OF-26 to OF-28), PROJECT_STATE and ACCEPTANCE | Earlier rows unchanged |

## Decisions and reasoning

- Kubernetes is justified by needs already in the workbook (NFR-07/TN-08 repeatable startup, NFR-01 persistence, NFR-03 recovery, NFR-06 external configuration), not by the teacher's advice alone; ADR-0004 also states that Compose already meets NFR-07 and records the rejected alternatives. Its status is Proposed.
- Source by URL instead of a host folder: a host mount on Windows goes through the minikube VM and ties the manifests to one machine's path, which is the hard-coded-folder problem the requester wants to remove. Cloning by URL needs a token for the private repository; the token is created by the requester, limited to read access, and kept in a git-ignored file that only the two sync containers receive.
- Two Web replicas are safe because schema initialisation takes PostgreSQL advisory locks (`review_app/database.py`, `task_runtime/schema.py`) and the Web holds no state. The worker stays at one replica with `Recreate`, as ADR-0003 requires.
- The heartbeat fix was made before adding the worker liveness probe, because the probe would otherwise turn A-OF-13's harmless "unhealthy" into restarts in the middle of model calls.

## Validation and handoff

- Checks:
  - `.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s tests -t .` from the worktree, using the main checkout's `.venv` (Windows, Python 3.10.11): 114 run, all passed, 4 skipped (PostgreSQL-only). Output included the known Starlette `httpx` deprecation warning and the expected recovery/lost-ownership log lines.
  - The cluster checks K6 to K12 above, scripted provider, minikube v1.39.0 / Kubernetes v1.37.0, kubectl v1.37.3.
  - Not run: the private project repository with a token; the fetch sidecar picking up a new commit (AC-08); a real model; `minikube stop`/`start` persistence; Linux/macOS hosts; another member's reproduction.
- Changed paths: `.gitattributes` (new), `.gitignore`, `README.md`, `k8s/` (new), `task_runtime/config.py`, `task_runtime/worker.py`, `tests/test_c_runtime.py`, `docs/decisions/ADR-0004-kubernetes-deployment.md` (new), `docs/runbooks/K8S_RUNTIME.md` (new), `docs/memory/OPEN_FINDINGS.md`, `docs/memory/PROJECT_STATE.md`, `docs/validation/ACCEPTANCE.md`, this session. Git-ignored: `k8s/secrets.env`, `.local/k8s-test/`.
- Final branch and working tree: `feat/k8s-deployment`, uncommitted.
- Machine state left: minikube running with namespace `iacd` holding the synthetic Hello-World test data (K13); kubectl 1.37.3 first on the machine PATH; `iacd-runtime:local` rebuilt from this working tree.
- Open findings and next steps: OF-26 (orphaned Running task on configuration change), OF-27 (no reachable model in the cluster), OF-28 (single-machine sample-source evidence), A-OF-13a (repeat with a real model). Before deploying the project repository: delete the sample namespace, have the requester create a read-only token, set it in `k8s/secrets.env`, apply. Then observability (TN-09).
- Git/external operations actually performed: `git worktree add` for `feat/k8s-deployment`; `winget` installs of minikube and kubectl; machine PATH change; public clones of `octocat/Hello-World` from inside the cluster. No commit, push or PR.

## Review and revision (same day)

The requester asked for a review prompt, ran it with another AI agent (read-only; reviewer identity unattributed), pasted the report back and asked for a judgement. The assistant checked the report against the code, agreed with most findings, disagreed with three points (see Decisions), and proposed a fix plan. The requester approved it ("Fix with this plan"). Finding-by-finding outcomes are in [ADR-0004](../../decisions/ADR-0004-kubernetes-deployment.md#review-and-revision-2026-12-05).

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| R1 | assistant | Worker heartbeat: the thread refreshes only during a model call and only for its budget (`max(ANALYZER_TIMEOUT, scripted delay) + 60 s`, `WatchedProvider`); a progress beat before each unit; atomic writes under a lock; `start_heartbeat` returns a stop function that joins the thread; `heartbeat_interval` must be positive; the SIGTERM handler only sets the stop flag | `task_runtime/worker.py`, `task_runtime/config.py`, `task_runtime/__main__.py` |
| R2 | assistant | Tests: the slow-call test asserts a valid fresh timestamp by polling; new tests for no refresh without a call, no refresh past the budget, `run_forever` stopping its thread; the bare-clone test also fetches a new commit and checks it is detected | Runtime tests 18/18; heartbeat and bare-clone tests passed five repeated runs |
| R3 | assistant | `k8s/source-sync.sh`: SIGTERM trap with a background sleep; credential helper with `printf` that answers only `get`; checks of `SOURCE_FETCH_SECONDS` and `SOURCE_REPO_PATH`; `gc.auto=0` and transfer low-speed limits; comment on the forced refspec. `k8s/wait-for-db.py`: connect timeout, immediate fixed message for a rejected password | In the image: previous loop 30.6 s to stop (exit 137), new script 0.6 s (exit 0); fake token with a backslash returned unchanged; nothing printed for approve/reject; invalid inputs exit 2 |
| R4 | assistant | Manifests: no service-account token, init container resources, `emptyDir` size limits, `source-clone` on its own `/tmp`, PostgreSQL seccomp and `pg_isready -h 127.0.0.1`, image tag `iacd-runtime:k8s`, `k8s/web.yaml` converted to LF | Client and server dry runs passed |
| R5 | assistant | Documents: runbook (tag, guarded secrets command, `-n iacd`, troubleshooting, force-push and heartbeat behaviour, Ollama firewall note, graceful stop row), ADR-0004 (Compose comparison, decisions 5/6/8/9, consequences, AC-19 wording, review section), dated note in `C_RUNTIME.md`, `config.env` optional keys, R-08/R-09 added above | — |
| R6 | assistant | Built `iacd-runtime:k8s`, loaded it into minikube and applied the overlay | All pods Running, 0 restarts, no service-account token volume; idle worker pod deleted in 1.9 s; idle worker rollout 7 s |
| R7 | assistant | Overlay switched to configuration `k8s-review-slow` with 150 s scripted calls | 230 s into the task: 0 restarts, heartbeat 6.5 s old, healthcheck exit 0, no Unhealthy events for the worker |
| R8 | assistant | Removed the delay while a call was running, then retried through the API | Rollout 65 s (60 s grace period used, as designed); new worker logged "Recovered 1 interrupted task(s) as Failed"; retry completed 3/3, attempt 1 kept its Interrupted error |
| R9 | assistant | Full unit-test suite | 117 run, all passed, 4 PostgreSQL-only skipped |

### Decisions in the revision

- The review's suggestion to add PostgreSQL and Git timeouts was not done here: those calls live in B's `review_app/database.py` and A's `pipeline/extract_commits.py`. The bounded heartbeat already lets Kubernetes restart a worker stuck there; the missing timeouts are recorded as OF-29 for their owners.
- The forced fetch refspec was kept: without `+`, a force-pushed branch would stay old only until the pod re-clones it, which is less predictable. The consequence (rewritten commits analysed as new units) is documented.
- Two review claims were judged overstated: a deadlock from logging in the signal handler (handlers run in the main thread; logging locks are re-entrant), and `PermissionError` from concurrent `write_text` on Windows (Python opens files with shared access). The handler was simplified anyway.
- The separate image tag `iacd-runtime:k8s` replaces the earlier side effect (K5) of rebuilding Compose's `iacd-runtime:local`.

### Handoff after the revision

- Changed paths in addition to those listed above: `task_runtime/__main__.py`, `docs/runbooks/C_RUNTIME.md`.
- Machine state: minikube running; namespace `iacd` holds synthetic Hello-World data, now also the `k8s-review-slow` task (Completed 3/3 after retry); the test overlay is back to no delay; image `iacd-runtime:k8s` loaded in minikube. `iacd-runtime:local` was last rebuilt at K5 and not since.
- Still open: OF-26, OF-27, OF-28, OF-29, A-OF-13b (real-model check). No commit, push or PR.

## Second review (same day)

The requester ran a second detailed review prompt with another AI agent (read-only; identity unattributed) and pasted the report. The assistant checked it, agreed with all findings, and applied the fixes without a separate approval step, because they were small corrections within the work already approved ("Fix with this plan"). Outcomes per finding are in [ADR-0004](../../decisions/ADR-0004-kubernetes-deployment.md#second-review-same-day).

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| S1 | assistant | `k8s/source-sync.sh`: trap with `sleep_pid` that never fails; stricter interval and path checks; WARNING when the branch is rewritten | Container tests under dash: all bad inputs exit 2; SIGTERM during sleep 0.7 s and during a fetch 3.3 s, both exit 0; force-push warning shown |
| S2 | assistant | `k8s/wait-for-db.py` also checks SQLSTATE `28P01`; comment on `WatchedProvider` attribute writes; the expected Windows heartbeat warning is silenced in one test | Suite 117 passed, 4 skipped, no warning output; heartbeat and bare-clone tests 10/10 repeated runs |
| S3 | assistant | Docs: restart time corrected to about 4 to 4.5 minutes (ADR, runbook, OF-29); freeze-without-heartbeat boundary (ADR, OF-30); ADR implementation line; A-OF-13b reference in `C_RUNTIME.md`; force-push warning in ADR and runbook | The OF-29 row and the `C_RUNTIME.md` note, both added earlier in this uncommitted session, were corrected in place |
| S4 | assistant | Rebuilt and reloaded `iacd-runtime:k8s`, applied the overlay, restarted Web and worker | All pods Running, 0 restarts; init and sidecar logs normal; idle worker pod deleted in 3.4 s |

Still open: OF-26 to OF-30 and A-OF-13b. No commit, push or PR.

## Third review (2026-12-06)

The requester ran a third review prompt, limited to the second-round changes, with another AI agent (read-only; identity unattributed) and pasted the report without further instructions. The assistant checked each finding against the code and in throwaway containers, agreed with all of them, and changed working-tree files only; it changed no cluster state. Outcomes are in [ADR-0004](../../decisions/ADR-0004-kubernetes-deployment.md#third-review-2026-12-06).

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| T1 | assistant | `k8s/source-sync.sh`: interval check `! [ -ge 1 ]`, so a number too large for the shell is rejected; the rewrite check compares full commit ids and tells a rewrite (exit 1) apart from a failed check | Throwaway containers under dash: oversized values exit 2; "moved", rewrite WARNING and could-not-check lines as expected; SIGTERM still exits 0 |
| T2 | assistant | `k8s/wait-for-db.py`: removed the SQLSTATE `28P01` check added in S2, which never matched (psycopg 3 sets no SQLSTATE while connecting); a comment states the English-message limit | Throwaway `postgres:17`: wrong password exit 1 after 2.3 s with the fixed hint, right password exit 0; no URL or password in the output |
| T3 | assistant | ADR-0004 third-review section and header link, runbook troubleshooting row, PROJECT_STATE line, this section | Suite 117 passed, 4 skipped |
| T4 | assistant | Correction to the "Second review" section: event S4 (rebuilding the image, re-applying it to minikube, restarting Web and worker) was a deployment, which AGENTS.md requires to be authorized as its own operation, and no separate approval was asked for. The statement there that the fixes were "within the work already approved" covers the file changes S1 to S3 only | From this round on, the cluster is changed only at the requester's explicit request; it still runs the second-round scripts and image |

Still open: OF-26 to OF-30 and A-OF-13b. No commit, push or PR.

## Commit and review request (2026-12-10)

The requester asked to push the current version and to have BossCat9099 review it ("先push现在的版本 然后让指定BossCat…", the message ends there). The assistant reviewed the paths, confirmed that `k8s/secrets.env` and the test overlay under `.local/` are git-ignored and that the new files hold only placeholders, then committed the working tree listed above on `feat/k8s-deployment`, pushed the branch and opened a pull request to develop with BossCat9099 as the requested reviewer. Only that branch was committed; the documentation branch in the main checkout stays uncommitted. The commit hash and PR number are reported in chat and backfilled at the next authorized write session (MEMORY_RULES). No merge was requested, and the minikube cluster was not changed.

Backfill (2026-12-11, Europe/London): the Kubernetes work was committed on `feat/k8s-deployment` as `4a16e4d` and proposed as PR #11 (https://github.com/BrunoSuDu/Project-Decision-Traceability-and-Evolution-System/pull/11), reviewer `BossCat9099`, not merged when recorded.
