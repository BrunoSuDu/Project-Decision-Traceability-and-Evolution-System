# Session: 2026-12-11, member C runtime — task-linked diagnostic logs (TN-09 / SC-09)

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-11T00:26+00:00, Europe/London.
- Occurred at: 2026-12-11, Europe/London.
- Requester: Unconfirmed (will ask the requester to confirm their GitHub username; OS account and Git metadata are not treated as identity).
- Contributors / assistant: AI assistant (Gemini) designed, implemented and locally verified at the requester's direction.
- User objective and allowed actions: implement standard-library task-linked structured diagnostic logging for TN-09 / SC-09 in a new worktree branched from `feat/k8s-deployment`, add tests, run the local SC-09 demonstration using scratch data outside the repository, write ADR-0005, update runbooks/acceptance/memory records and backfill the 2026-12-10 Kubernetes commit/PR reference.
- Explicit exclusions: no commit, push, PR, merge, Docker Compose build/run, or minikube/Kubernetes build/load/apply/rollout. No changes to `pipeline/`, `docs/PL2_Engineering_Package_v2.1.xlsx`, the main checkout (`D:\Desktop\IACD\Project-Decision-Traceability-and-Evolution-System`), the Kubernetes worktree (`D:\Desktop\IACD\Project-Decision-Traceability-k8s`), database schema (`RUNTIME_SCHEMA_VERSION` remains 1), UI, or third-party dependencies. `review_app/` was left untouched.
- Original evidence and relevant requirement/decision IDs: `docs/PL2_Engineering_Package_v2.1.xlsx` (`NFR-03` Must, `FR-09` Must, `NFR-02` Must -> `R-08` Run and Track Tasks -> `TN-09` Should / `TC-09 · Observability` / `VIEW-DEP` -> `SC-09`); [ADR-0003](../../decisions/ADR-0003-c-task-execution.md), [ADR-0004](../../decisions/ADR-0004-kubernetes-deployment.md), [ADR-0005](../../decisions/ADR-0005-task-diagnostic-logs.md).

## Baseline

- `develop`: `8d9520a`.
- `feat/k8s-deployment`: `4a16e4d` (PR #11 to `develop`, reviewer `BossCat9099`, not merged).
- Main checkout (`D:\Desktop\IACD\Project-Decision-Traceability-and-Evolution-System`): on `docs/sync-answer-provider-status` with requester's uncommitted work; left untouched.
- Kubernetes worktree (`D:\Desktop\IACD\Project-Decision-Traceability-k8s`): on `feat/k8s-deployment`; left untouched.
- Task worktree created: `D:\Desktop\IACD\Project-Decision-Traceability-logs` on new branch `feat/task-diagnostic-logs` from `feat/k8s-deployment` (`4a16e4d`).
- Baseline test suite (Windows 11, Python 3.10.11 via main checkout `.venv`): `117` tests run in `48.559s`, `OK (skipped=4)` (4 PostgreSQL-only tests skipped without `IACD_TEST_POSTGRES_URL`).

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| L1 | assistant | Created worktree `Project-Decision-Traceability-logs` on `feat/task-diagnostic-logs` from `feat/k8s-deployment` (`4a16e4d`), verified requirement rows in `docs/PL2_Engineering_Package_v2.1.xlsx` read-only, ran baseline suite | Completed; baseline `117` run, `113` passed, `4` skipped |
| L2 | assistant | Audited `review_app/database.py:107` (`make_engine`) and `review_app/web.py` | Confirmed `make_engine` leaves `engine.hide_parameters == False`, so SQLAlchemy `StatementError` tracebacks expose bound parameter values (`OF-33`). Confirmed `Request.state` writes to `scope["state"]`, enabling `request_id` context binding in `task_runtime/__main__.py:build_app` without editing `review_app/web.py` |
| L3 | assistant | Added `task_runtime/logging_setup.py` (stdlib only): `LOG_FORMAT` (`text`/`json`) and `LOG_LEVEL` validation, `ContextVar` + `ContextFilter`, `JsonFormatter`, `TextFormatter`, defense-in-depth `StatementError` parameter hiding, uvicorn logger routing and `RequestLogContextMiddleware` | Completed; zero third-party dependencies added |
| L4 | assistant | Updated `task_runtime/config.py`, `task_runtime/__main__.py`, `task_runtime/service.py` and `task_runtime/worker.py` with operational-only log settings, startup validation (CLI exit 2), stage tracking (`source`, `plan`, `analyse` + `file`/`commit`/`group` step via `WatchedProvider`, `store`, `finish`, `recover`), stable events, heartbeat-thread context mirroring and single `task_failed` ERROR record per failed attempt | Completed; preserved `Detected`/`Froze` (`verify_c_runtime_e2e.sh`), `Recovered N interrupted task(s) as Failed` (`K8S_RUNTIME.md`) and `task_runtime.worker` logger name (`test_c_runtime.py`) |
| L5 | assistant | Set `LOG_FORMAT=json` and `LOG_LEVEL=INFO` in `compose.poc.yaml`, `k8s/config.env` (kept LF) and `.env.example`; kept local CLI and `scripts/verify_c_runtime_e2e.sh` on default `text` | Completed |
| L6 | assistant | Added `tests/test_task_logs.py` (14 tests) and captured expected failure logs in two existing tests in `tests/test_c_runtime.py`. First two runs caught two test-authoring bugs (`ok_worker.stopping` left `True`; same `repo_id` reusing completed analysis keys in the leak test), both fixed in the test | Verified: `tests/test_task_logs.py` 14/14 passed; full suite `131` run, `127` passed, `4` PostgreSQL-only skipped |
| L7 | assistant | Ran local SC-09 demonstration using scratch SQLite DBs and a throwaway 2-commit synthetic Git repo outside the repository with `ANALYZER_PROVIDER=ollama` and `ANALYZER_OLLAMA_URL=http://127.0.0.1:9`, in both `LOG_FORMAT=json` and `LOG_FORMAT=text` | Verified locally; trimmed real output recorded below |
| L8 | assistant | Wrote [ADR-0005](../../decisions/ADR-0005-task-diagnostic-logs.md), updated `README.md`, `docs/runbooks/C_RUNTIME.md`, `docs/runbooks/K8S_RUNTIME.md`, `docs/validation/ACCEPTANCE.md`, `docs/memory/OPEN_FINDINGS.md` (OF-31 to OF-33), `docs/memory/PROJECT_STATE.md`, backfilled PR #11 / `4a16e4d` into `2026-12-05-k8s-deployment.md`, and wrote this session | Completed |

## Decisions and reasoning

- **Proposed design ([ADR-0005](../../decisions/ADR-0005-task-diagnostic-logs.md))**: standard-library structured logging (`text`/`json`) to `sys.stderr`, deferring Prometheus/Grafana metrics (`OF-32`), Loki/central log storage (`OF-31`) and OpenTelemetry tracing as **Not Now** until the course observability lecture or a concrete operational need arises.
- **Heartbeat thread context**: `WatchedProvider` captures an immutable snapshot of safe call fields (`worker_id`, `config_reference`, `task_id`, `attempt`, `stage`, `unit_id`, `unit_position`, `step`) while inside a budgeted model call and clears it in `finally`. The heartbeat thread binds that snapshot only around `self.heartbeat()`, so heartbeat write warnings link to the active task/unit/step without retaining stale context.
- **Zero edits to `review_app/`**: `build_app()` appends `RequestLogContextMiddleware` after `review_app`'s `local_boundary` middleware to bind `scope["state"]["request_id"]` into `contextvars`. Member B's `review_app/database.py:107` (`hide_parameters=False`) was left untouched and recorded as `OF-33` with a proposed fix for B, while `task_runtime/logging_setup.py` hides `StatementError` bound parameters in C's log formatters as defense in depth.

## Local SC-09 demonstration evidence (2026-12-11, synthetic fixture)

Environment: Windows 11, Python 3.10.11, scratch folder outside the repository (`sc09-demo`), 2-commit synthetic Git repository (`main` at `c7718a1e8ad4`), SQLite databases, `ANALYZER_PROVIDER=ollama`, `ANALYZER_OLLAMA_URL=http://127.0.0.1:9`, `POLL_INTERVAL_SECONDS=1`.

### 1. `LOG_FORMAT=json`

`python -B -X utf8 -m task_runtime worker --once` printed `{"result": "Failed"}` on stdout and wrote JSON lines to `worker-json.log`. `python -B -X utf8 -m task_runtime status` reported failed task `task-795d7d68220c4c228b257e3bc9513d25`. Filtering `worker-json.log` by that `task_id` alone returned (trimmed to key progression and failure lines):

~~~json
{"ts":"2026-12-11T00:23:48.427+00:00","level":"INFO","logger":"task_runtime.worker","event":"task_queued","message":"Detected main at c7718a1e8ad4; queued task-795d7d68220c4c228b257e3bc9513d25","task_id":"task-795d7d68220c4c228b257e3bc9513d25","worker_id":"worker-1","config_reference":"sc09-demo-json","stage":"source","trigger":"poll","head_revision":"c7718a1e8ad443b3315171e9dbe6499afc1540d1"}
{"ts":"2026-12-11T00:23:48.440+00:00","level":"INFO","logger":"task_runtime.worker","event":"task_claimed","message":"Claimed task-795d7d68220c4c228b257e3bc9513d25 (attempt 1)","task_id":"task-795d7d68220c4c228b257e3bc9513d25","attempt":1,"worker_id":"worker-1","config_reference":"sc09-demo-json"}
{"ts":"2026-12-11T00:23:48.991+00:00","level":"INFO","logger":"task_runtime.worker","event":"plan_frozen","message":"Froze task-795d7d68220c4c228b257e3bc9513d25: 2 unit(s) at c7718a1e8ad4","task_id":"task-795d7d68220c4c228b257e3bc9513d25","attempt":1,"worker_id":"worker-1","config_reference":"sc09-demo-json","stage":"plan","target_revision":"c7718a1e8ad443b3315171e9dbe6499afc1540d1","units":2,"duration_ms":547}
{"ts":"2026-12-11T00:23:48.994+00:00","level":"INFO","logger":"task_runtime.worker","event":"unit_started","message":"Started unit cs-632ea00b78191ef05450a7fc (1/2)","task_id":"task-795d7d68220c4c228b257e3bc9513d25","attempt":1,"worker_id":"worker-1","config_reference":"sc09-demo-json","stage":"analyse","unit_id":"cs-632ea00b78191ef05450a7fc","unit_position":"1/2"}
{"ts":"2026-12-11T00:23:51.029+00:00","level":"WARNING","logger":"task_runtime.worker","event":"model_call","message":"Model call file failed (ProviderUnavailable)","task_id":"task-795d7d68220c4c228b257e3bc9513d25","attempt":1,"worker_id":"worker-1","config_reference":"sc09-demo-json","stage":"analyse","unit_id":"cs-632ea00b78191ef05450a7fc","unit_position":"1/2","step":"file","requested_model":"qwen3.5:4b-q4_K_M","duration_ms":2031,"outcome":"ProviderUnavailable","error_type":"ProviderUnavailable"}
{"ts":"2026-12-11T00:23:51.030+00:00","level":"ERROR","logger":"task_runtime.worker","event":"task_failed","message":"Unit cs-632ea00b78191ef05450a7fc: provider_unavailable: No response from http://127.0.0.1:9/api/chat: <urlopen error [WinError 10061] No connection could be made because the target machine actively refused it>","task_id":"task-795d7d68220c4c228b257e3bc9513d25","attempt":1,"worker_id":"worker-1","config_reference":"sc09-demo-json","stage":"analyse","unit_id":"cs-632ea00b78191ef05450a7fc","unit_position":"1/2","step":"file","duration_ms":2578,"error_code":"provider_unavailable","error_type":"ProviderUnavailable"}
~~~

### 2. `LOG_FORMAT=text`

Repeated with `LOG_FORMAT=text`; `python -B -X utf8 -m task_runtime status` reported failed task `task-febb6544a61d403197068bb7281e0b7f`. Running `grep task-febb6544a61d403197068bb7281e0b7f worker-text.log` returned (trimmed):

~~~text
2026-12-11T00:23:55.805+00:00 INFO task_runtime.worker: Froze task-febb6544a61d403197068bb7281e0b7f: 2 unit(s) at c7718a1e8ad4 event=plan_frozen task_id=task-febb6544a61d403197068bb7281e0b7f attempt=1 worker_id=worker-1 config_reference=sc09-demo-text stage=plan target_revision=c7718a1e8ad443b3315171e9dbe6499afc1540d1 units=2 duration_ms=563
2026-12-11T00:23:55.808+00:00 INFO task_runtime.worker: Started unit cs-632ea00b78191ef05450a7fc (1/2) event=unit_started task_id=task-febb6544a61d403197068bb7281e0b7f attempt=1 worker_id=worker-1 config_reference=sc09-demo-text stage=analyse unit_id=cs-632ea00b78191ef05450a7fc unit_position=1/2
2026-12-11T00:23:57.848+00:00 WARNING task_runtime.worker: Model call file failed (ProviderUnavailable) event=model_call task_id=task-febb6544a61d403197068bb7281e0b7f attempt=1 worker_id=worker-1 config_reference=sc09-demo-text stage=analyse unit_id=cs-632ea00b78191ef05450a7fc unit_position=1/2 step=file requested_model=qwen3.5:4b-q4_K_M duration_ms=2046 outcome=ProviderUnavailable error_type=ProviderUnavailable
2026-12-11T00:23:57.851+00:00 ERROR task_runtime.worker: Unit cs-632ea00b78191ef05450a7fc: provider_unavailable: No response from http://127.0.0.1:9/api/chat: <urlopen error [WinError 10061] No connection could be made because the target machine actively refused it> event=task_failed task_id=task-febb6544a61d403197068bb7281e0b7f attempt=1 worker_id=worker-1 config_reference=sc09-demo-text stage=analyse unit_id=cs-632ea00b78191ef05450a7fc unit_position=1/2 step=file duration_ms=2609 error_code=provider_unavailable error_type=ProviderUnavailable
~~~

## Validation and handoff

- Actual checks, environment, source/configuration version and results:
  - Baseline: `D:\Desktop\IACD\Project-Decision-Traceability-and-Evolution-System\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests` -> `117` run, `113` passed, `4` skipped (PostgreSQL-only).
  - After changes: same command -> `131` run, `127` passed, `4` skipped (`tests/test_task_logs.py`: `14` passed).
  - Local SC-09 demonstration: passed locally in both `json` and `text` modes with unreachable Ollama (`http://127.0.0.1:9`).
  - Not verified: Docker Compose, Kubernetes/minikube, PostgreSQL-backed suite and real Ollama model.
- Changed paths:
  - Code: `task_runtime/logging_setup.py` (new), `task_runtime/config.py`, `task_runtime/worker.py`, `task_runtime/service.py`, `task_runtime/__main__.py`.
  - Configuration: `compose.poc.yaml`, `.env.example`, `k8s/config.env`.
  - Tests: `tests/test_task_logs.py` (new), `tests/test_c_runtime.py`.
  - Documentation & records: `README.md`, `docs/decisions/ADR-0005-task-diagnostic-logs.md` (new), `docs/runbooks/C_RUNTIME.md`, `docs/runbooks/K8S_RUNTIME.md`, `docs/validation/ACCEPTANCE.md`, `docs/memory/OPEN_FINDINGS.md`, `docs/memory/PROJECT_STATE.md`, `docs/memory/sessions/2026-12-05-k8s-deployment.md`, `docs/memory/sessions/2026-12-11-task-diagnostic-logs.md` (new).
- Final branch and working-tree status: `feat/task-diagnostic-logs` at `4a16e4d` + uncommitted working-tree changes above; `git diff --check` clean; no credentials in diff.
- Open findings, next steps and confirmed owners: `OF-31` (ephemeral container/Pod logs, no central store), `OF-32` (no metrics), `OF-33` (`review_app/database.py:107` lacks `hide_parameters=True`, proposed for member B). Pending explicit requester approval: commit, push, PR target choice (`feat/k8s-deployment` vs. waiting for PR #11 to merge into `develop`), and optional Compose/minikube SC-09 verification.
- Git/external operations actually performed: `git worktree add -b feat/task-diagnostic-logs` from `feat/k8s-deployment`; disposable local Git repo in scratch directory outside the repository. No commit, push, PR, merge, Compose or Kubernetes operation.
- Deferred outcomes/backfill, if any: requester identity confirmation; future authorized commit hash and PR number.
