# ADR-0005: Standard-library task-linked structured diagnostic logs

## Summary, 2026-12-15

- **Decision:** each log line about a task contains the task ID. When a task fails, the log also shows the stage and the error.
- **Why:** the team can find why a task failed without changing the code.
- **Cost:** logs are lost when a container is removed. There is no central log storage (OF-31).
- **Current state:** implemented in `develop` at 878a3a0; also used with Docker Compose and the real model on 15 December. Accepted by the three members on 2026-12-16. The sections below are the original record, with outdated points corrected.

## Record and provenance

- Record status: Accepted on 2026-12-16; Proposed before that.
- Implementation: `task_runtime/logging_setup.py` (new), `task_runtime/config.py`, `task_runtime/worker.py`, `task_runtime/service.py`, `task_runtime/__main__.py`, `compose.poc.yaml`, `.env.example`, `k8s/config.env`, `tests/test_task_logs.py` (new) and `tests/test_c_runtime.py`. Recorded on branch `feat/task-diagnostic-logs` before its commit; merged into `develop` on 2026-12-15 (PR #13).
- Verification: Full unit-test suite (131 run, 127 passed, 4 PostgreSQL-only skipped, including 14 new logging tests) and local SC-09 demonstration with SQLite, a throwaway synthetic Git repository and an unreachable Ollama endpoint (`http://127.0.0.1:9`) in both `json` and `text` formats. Compose, Kubernetes and a real model were not run.
- Recorded at: 2026-12-11T00:25+00:00, Europe/London.
- Decision occurred at: 2026-12-11.
- Proposed by: the requester (identity and team role unconfirmed in chat), with an AI assistant designing and implementing.
- Accepted by and when: Bruno Su Du, Amine Khalfallah and David Fernandes, 2026-12-16. Evidence: Bruno Su Du reported the agreement of all three members in chat; there is no separate written confirmation from each member ([session](../memory/sessions/2026-12-17-decision-acceptance.md)).
- Original sources: `docs/PL2_Engineering_Package_v2.1.xlsx` (Requirements, Responsibilities, Architecture and Tech Selection sheets); `task_runtime/worker.py`, `task_runtime/service.py`, `task_runtime/__main__.py`, `review_app/web.py`, `review_app/database.py` at `4a16e4d`.
- Later additions: [ADR-0006](ADR-0006-runtime-monitoring.md) (2026-12-15) added Prometheus and Grafana, which this record had postponed.
- Builds on: [ADR-0003](ADR-0003-c-task-execution.md) (database-backed tasks and one fenced serial worker) and [ADR-0004](ADR-0004-kubernetes-deployment.md) (Kubernetes deployment and bounded heartbeat).

## Context and traceability

Previously, `task_runtime/__main__.py` configured free-text `logging.basicConfig` with no structured context fields, uvicorn configured separate loggers for Web, and expected worker failures (`UnitFailed`, `bridge.SourceError`, `DomainError`) were written only to the database (`tasks.error`, `task_attempts.error`, `task_units.error`) without reaching the worker log or identifying the processing stage or model step. Investigating a failed task beyond the short error string shown in the Tasks page therefore required reading or editing code.

- Requirements: **NFR-03** (Must: failed or interrupted import and analysis tasks expose a clear error and support manual retry), **FR-09** (Must: task list, sync and retry), **NFR-02** (Must: analysis-key reuse).
- Responsibilities and views: **R-08** (Run and Track Tasks, tracing to FR-09, NFR-02 and NFR-03); **VIEW-DEP** (Conceptual Deployment View: Web/API, single worker, independent database on one host).
- Technology need and criterion: **TN-09** (Should, technical concern **TC-09 · Observability**): "Provide task-linked diagnostic logs for investigation beyond the error shown in the task list." **SC-09**: "Can the team identify the failed task, processing stage, timestamp and error without changing application code?"
- Scope principle: IACD treats "Observable" as one of its graded system qualities while warning against adopting tools before a demonstrated need. This decision therefore satisfies SC-09 directly without adding a metrics or log-aggregation stack ahead of need.
- Established vs. unknown: Local unit tests and the local SC-09 demonstration establish the log schema, context propagation, leak prevention and single-command filtering in both `json` and `text` modes. Behaviour inside Docker Compose containers, Kubernetes pods (`kubectl logs` / `--previous`) and with a real Ollama model remains unverified until deployed with explicit approval.

## Alternatives

| Option | Benefits | Costs and risks | Evidence |
| --- | --- | --- | --- |
| **Standard-library structured logs (`text`/`json` switch) to process stderr (chosen)** | Zero new third-party dependencies; zero database schema changes (`RUNTIME_SCHEMA_VERSION` stays 1); works directly with `docker compose logs`, `kubectl logs` and local `grep`/JSON filters; answers SC-09 immediately | Logs disappear when a Pod or container is replaced (OF-31); no historical aggregation or time-series metrics (OF-32) | Local tests and SC-09 demo ([session](../memory/sessions/2026-12-11-task-diagnostic-logs.md)) |
| Prometheus + Grafana metrics (**Not Now** on 2026-12-11; added on 2026-12-15, [ADR-0006](ADR-0006-runtime-monitoring.md)) | Dashboards, queue depth, unit latency histograms and alerting | Does not answer per-task failure investigation (SC-09); adds `/metrics` endpoints and two extra services before any workload warrants them | Deferred (OF-32); revisit after the course observability lecture or when answering operational questions such as "is the worker keeping up?" |
| Central log storage — Loki / Elasticsearch (**Not Now**) | Retains logs across Pod/container replacements; central search across Web and worker | Extra storage and ingestion stack beyond the single-host PoC scope; `docker compose logs` and `kubectl logs --previous` already serve current investigation needs | Deferred (OF-31); revisit after the observability lecture or if retained post-mortem history across container replacements is needed |
| OpenTelemetry distributed tracing (**Not Now**) | End-to-end span trees across services and async hops | SDK dependencies and a trace collector for a synchronous HTTP enqueue plus one serial worker; `request_id` on `task_queued`/`task_retry_requested` plus `task_id`/`attempt` already link Web and worker | Deferred; revisit after the observability lecture or if multi-service asynchronous fan-out is introduced |
| Third-party structured logging library (`structlog` / `python-json-logger`) | Richer processor pipelines | New dependency to pin and audit for a small set of fields that Python's standard `logging` + `contextvars` + `json` handle cleanly | Not needed |

## Decision or proposal

1. **Runtime settings (`LOG_FORMAT`, `LOG_LEVEL`)**:
   - `LOG_FORMAT` accepts `text` (default for local CLI runs and `scripts/verify_c_runtime_e2e.sh`) or `json` (set for both Web and worker in `compose.poc.yaml` and `k8s/config.env`).
   - `LOG_LEVEL` defaults to `INFO` and accepts standard level names (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`).
   - Invalid values are rejected at startup with a clear error message (`RuntimeError`, CLI exit code `2`). Both settings are operational-only and excluded from `RuntimeConfig.requested()` / `config_digest` so changing log verbosity or format never invalidates analysis keys.
2. **Output stream and formats**:
   - All runtime logs write to `sys.stderr`, leaving `sys.stdout` clean for CLI JSON commands (`init-db`, `status`, `poll`, `worker --once`). Logs are never written to files inside the analysed source repository (per `AGENTS.md`).
   - **`json`**: strictly one JSON object per line. Always present: `ts` (UTC ISO-8601 with milliseconds), `level`, `logger`, `event`, `message`. Included whenever known (and omitted rather than written as `null` when absent): `task_id`, `attempt`, `worker_id`, `config_reference`, `request_id`, `stage`, `unit_id`, `unit_position` (1-based, e.g. `"3/12"`), `step`, `trigger`, `head_revision`, `target_revision`, `units`, `reused`, `candidate_count`, `requested_model`, `actual_model`, `duration_ms`, `outcome`, `error_code`, `error_type`, `recovered_count`, and `exc` (when a traceback is present).
   - **`text`**: preserves `<ts> <LEVEL> <logger>: <message>` plus an `event=... key=value` suffix carrying the same present fields so `grep <task_id>` works in both formats and existing message patterns (`Detected`, `Froze`, `Recovered N interrupted task(s) as Failed`) remain intact.
3. **Context propagation, cleanup and heartbeat thread**:
   - `task_runtime/logging_setup.py` stores active context in an immutable-copy `ContextVar` and attaches a `ContextFilter` to the root handler and `task_runtime` loggers, so lines written by A's or B's modules while a task runs automatically inherit `task_id` and `attempt`.
   - `Worker.execute()` binds `task_id` and `attempt` in a `try/finally` context manager (`log_context`), guaranteeing cleanup on every exit path (`Completed`, `Failed`, `Stale` or exception) so subsequent idle lines never carry a stale `task_id`.
   - **Heartbeat thread context**: Python threads do not inherit `contextvars` automatically. Because the daemon heartbeat thread only runs while `WatchedProvider` is inside a budgeted model call, `WatchedProvider` snapshots the active call's safe context fields (`worker_id`, `config_reference`, `task_id`, `attempt`, `stage`, `unit_id`, `unit_position`, `step`) under a lock when `generate()` starts and clears the snapshot in `finally`. On each beat, the heartbeat thread binds that snapshot in a `with log_context(...)` block around `self.heartbeat()` and resets it immediately afterward, so a `heartbeat_failed` warning during a model call identifies the affected task/unit/step without retaining stale context.
4. **Web and uvicorn integration without editing `review_app/`**:
   - `configure_logging()` clears handlers on `uvicorn`, `uvicorn.error`, `uvicorn.access` and `uvicorn.asgi` and propagates them to the root handler; `python -m task_runtime web` passes `log_config=None` and `log_level=config.log_level.lower()` to `uvicorn.run()`.
   - `build_app()` appends a pure ASGI `RequestLogContextMiddleware` after `review_app`'s `local_boundary` middleware (which sets `scope["state"]["request_id"]`) and before `ExceptionMiddleware` and route handlers. `RuntimeTaskService.sync()` and `retry()` therefore inherit `request_id` automatically on `task_queued` (`trigger=manual`) and `task_retry_requested` without modifying member B's `review_app/web.py`.
5. **Stage vocabulary and stable event taxonomy**:
   - Stages: `source` (polling branch head), `plan` (reading head, extracting, building units and keys in `_freeze_plan`), `analyse` (per-unit model work, with model `step` `file`, `commit` or `group` tracked by `WatchedProvider`), `store` (`_complete_unit` / B's `store_analysis`), `finish` (`_finish`), `recover` (startup recovery).
   - Events: `worker_started`, `worker_stopped`, `tasks_recovered` (WARNING), `poll_result` (INFO for `queued`/`source_unavailable`/`retry_required`, DEBUG for `unchanged`/`already_active`), `task_queued`, `task_retry_requested`, `task_claimed`, `plan_frozen`, `unit_started`, `model_call` (INFO on `ok`, WARNING on provider exception), `unit_completed`, `unit_failed` (WARNING), `task_completed`, `task_failed` (ERROR, emitted exactly once per failed attempt with the same safe message stored in `tasks.error`, plus `exc` traceback only for unexpected exceptions), `attempt_stale` (WARNING), `heartbeat_failed` (WARNING), `worker_loop_error` (ERROR).
6. **Exclusions and SQL-parameter protection**:
   - Logs never include `DATABASE_URL`, `POSTGRES_PASSWORD`, `SOURCE_GIT_TOKEN`, prompts, raw model output, diffs, commit messages, candidate text, reviewer input or questions. Startup continues to log only `RuntimeConfig.describe()`.
   - Inspection confirmed that member B's `review_app/database.py:107` creates SQLAlchemy engines without `hide_parameters=True`, meaning a `StatementError` traceback can contain bound SQL parameters (potentially diffs, raw model output or candidate text). Rather than silently modifying B's module, this is recorded as **OF-33** with a proposed `hide_parameters=True` fix for member B; as defense in depth, `task_runtime`'s formatters temporarily hide `StatementError` bound parameters while formatting exception chains.

## Consequences and revisit conditions

- Operators can diagnose a failed task locally, in Compose or in Kubernetes by looking up its `task_id` and running one filter command, seeing the exact `stage`, `unit_id`, `unit_position`, `step`, UTC timestamp, `error_code`, `error_type` and (for unexpected failures) stack trace without changing application code.
- Logs remain ephemeral: replacing a container or deleting a Pod discards its log history, and Kubernetes retains only the current and previous container instances (OF-31).
- When this was recorded there were no time-series metrics or dashboards (OF-32). [ADR-0006](ADR-0006-runtime-monitoring.md) added them on 2026-12-15.
- Standalone `review_app` and any non-`task_runtime` caller remain exposed to SQL parameter values in `StatementError` tracebacks until member B applies `hide_parameters=True` in `review_app/database.py:107` (OF-33).
- Revisit the remaining "Not Now" options (Loki/central log store, OpenTelemetry) after the course's observability lecture or when a concrete operational question requires retained log history, throughput/latency trends or cross-service tracing.

## Validation

- Acceptance link: **TN-09 / SC-09** (supporting **NFR-03** and **R-08**).
- Verified locally (Windows 11, Python 3.10.11, SQLite, throwaway synthetic Git repositories):
  - Full suite: `131` tests run, `127` passed, `4` PostgreSQL-only skipped (up from `117` baseline; `14` new tests in `tests/test_task_logs.py` covering config validation, JSON/text schema, `commit`-step `ProviderUnavailable`, `plan` source failure, `store` `DomainError`, unexpected exception traceback vs. generic `tasks.error`, context propagation/cleanup, heartbeat-thread context, credential/content leak checks in both formats, uvicorn routing, Web `request_id` correlation on manual sync/retry, and formatter SQL-parameter hiding).
  - Local SC-09 demonstration: unreachable Ollama (`http://127.0.0.1:9`) in both `LOG_FORMAT=json` and `LOG_FORMAT=text`; filtering solely by the `task_id` from `python -m task_runtime status` identified task, stage (`analyse`), step (`file`), UTC timestamp and `provider_unavailable` error without code changes.
- Not run when recorded: Docker Compose build/run, minikube image build/load/apply/`kubectl logs`, real Ollama model, PostgreSQL-backed run.
