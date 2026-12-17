# ADR-0006: Runtime monitoring with Prometheus and Grafana

## Summary, 2026-12-15

- **Decision:** a separate process reads the state of the system. Prometheus stores it and Grafana shows it on one dashboard.
- **Why:** the teacher asked how we know the running state. The dashboard works even when the Web/API or the worker is down.
- **Cost:** three more containers. During a long model call, the worker looks the same as a stopped one.
- **Current state:** implemented in `develop` at 878a3a0 for Docker Compose only. There are no alerts. Accepted by the three members on 2026-12-16. The sections below are the original record, with outdated points corrected.

## Record and provenance

- Record status: Accepted on 2026-12-16; Proposed before that.
- Implementation: recorded on branch `feat/runtime-metrics` before its commit; merged into `develop` on 2026-12-15 (PR #13).
- Verification: unit tests and one Compose run on one Windows machine, 2026-12-15; see Validation.
- Recorded at: 2026-12-15, Europe/London.
- Decision occurred at: 2026-12-15.
- Proposed by: Claude Code (Opus 5.5), at the requester's direction.
- Accepted by and when: Bruno Su Du, Amine Khalfallah and David Fernandes, 2026-12-16. Evidence: Bruno Su Du reported the agreement of all three members in chat; there is no separate written confirmation from each member ([session](../memory/sessions/2026-12-17-decision-acceptance.md)).
- Original sources: the requester relayed in chat, without an exact quotation, that the course teacher said the team needs to know the running state of the system and could use something like Grafana. The supplied final defence guidelines ask for "Results & System Observability" in the live demonstration.
- Number: ADR-0004 (Kubernetes) and ADR-0005 (task-linked logs) were on other branches when this was recorded; all are now in `develop`.

## Context and traceability

- Problem: the Tasks page shows one task at a time and logs explain one failure. Nothing answers "is the system healthy, busy or falling behind right now?".
- Requirements: FR-08, FR-09, NFR-01, NFR-03, NFR-04. Responsibilities: R-07, R-08. View: VIEW-DEP.
- Technology need: TN-09 / TC-09 Observability. TN-09 and SC-09 ask only for task-linked logs, so metrics go beyond the recorded need; the workbook needs a row for it if the team accepts this.
- ADR-0005 deferred metrics until a concrete operational need or the observability lecture. The teacher's remark is that trigger.

## Alternatives

| Option | Benefits | Costs and risks | Evidence |
| --- | --- | --- | --- |
| Separate read-only exporter over the database, with Prometheus and Grafana (chosen) | No change to Web or worker; still reports when either is down; numbers survive restarts; no new Python dependency | Three more containers; unit durations are derived from completion times; a worker in a long model call looks the same as a stopped one until the unit ends | Unit tests |
| Metrics endpoints inside Web and worker | Exact call durations and live worker state | Changes both processes; counters reset on restart; the endpoint disappears with the process | Not built |
| Status page in the existing web interface | No new products | No history over time; unavailable when the Web/API is down | Not built |
| Logs only ([ADR-0005](ADR-0005-task-diagnostic-logs.md)) | Already implemented | Explains a failure after the fact, not the current state | ADR-0005 |

## Decision or proposal

`python -m task_runtime.metrics` is a separate process from the same image. On each scrape it reads task, attempt, unit, candidate and source-check records in one read-only snapshot and probes the Web/API and model service. Prometheus scrapes it every 5 seconds and keeps 7 days. Grafana loads one dashboard from files. All of it is in `compose.monitoring.yaml`, so the PoC also runs without it.

Only counts, times, states and the source configuration ID are exported. Grafana is view-only with no login, and every port is bound to 127.0.0.1.

## Consequences and revisit conditions

- The dashboard's 90 s and 600 s colours for worker activity are display hints, not acceptance thresholds.
- No alert rules, log storage, per-container CPU/memory or tracing.
- Not provided for the Kubernetes deployment.
- Each scrape reads all stored units; revisit if histories become large.
- Revisit if exact model-call timing or a live worker signal is needed.

## Validation

- Windows, Python 3.10.11, SQLite: `tests/test_metrics.py` 9 passed; full suite 120 run, 116 passed, 4 PostgreSQL-only skipped.
- `docker compose -f compose.poc.yaml -f compose.monitoring.yaml config` parsed.
- Compose run, same day: all services, dashboard, worker interruption, database outage and a real-model task; see the [session](../memory/sessions/2026-12-15-runtime-monitoring.md#compose-run-same-day).
- Not run: Kubernetes, another machine, and long real-model units, where the worker cannot be told apart from a stopped one.
