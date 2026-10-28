# ADR-0003: Database-backed tasks with one fenced serial worker

## Record and provenance

- Record status: Proposed by member C; team acceptance pending.
- Implementation: `task_runtime/` package, `runtime.Dockerfile`, `compose.poc.yaml` (working tree based on develop, 2026-10-28).
- Verification: 12 C tests on SQLite and PostgreSQL 16.15; full suite 95/95 on PostgreSQL; native end-to-end run with Web + worker + PostgreSQL including `kill -9` recovery. Docker images not built (registry unreachable in that environment).
- Recorded at: 2026-10-28, Europe/Lisbon.
- Proposed by: requester in role C, with an AI assistant implementing. Accepted by: Pending.
- Builds on: [ADR-0001](ADR-0001-web-worker-separation.md) (Web/worker separation, still Proposed) and B's ports in `review_app/integrations.py`.

## Context and traceability

AI analysis of a change set takes seconds to minutes and can fail. Reviewers must keep browsing while it runs; a crash must not lose or duplicate work; repeated runs must not overwrite approved edits.

- Requirements: FR-08, FR-09, NFR-01, NFR-02, NFR-03, NFR-06, NFR-07, C-02.
- Responsibilities: R-07, R-08, R-10, R-11. Views: VIEW-PROC, VIEW-DEP.

## Alternatives

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| Run analysis inside the HTTP request | Simplest | Request blocks for minutes; a crash loses progress; no retry |
| **Task table in the same PostgreSQL + one serial worker (chosen)** | No extra infrastructure; task state and results commit in the same transaction; easy to inspect | One worker: no parallelism; polling the DB for work |
| External queue (Redis/RabbitMQ/Celery) + several workers | Parallelism, mature tooling | Extra runtime to deploy and back up; result and queue acknowledgement are two systems, so exactly-once completion needs extra design; beyond one-host PoC scope |

## Decision

1. Tasks, attempts, a frozen unit manifest, mutation receipts and source observations live in C's own tables, versioned by `runtime_schema_version` (B's schema v2 is untouched).
2. A partial unique index allows one `Queued`/`Running` task per configured source.
3. Claiming increments a **fence**. Every unit write re-checks the fence and calls B's `Store.store_analysis(result, session=...)` in the same transaction, so result + progress commit together or not at all.
4. The branch head and A's units are frozen before analysis; a retry reuses the frozen manifest.
5. Before calling the AI, the worker checks whether the unit's analysis key already exists and reuses it.
6. At startup, `Running` tasks become `Failed` (interrupted) and wait for a manual retry; polling does not re-create failed work.

## Consequences and revisit conditions

Throughput is one unit at a time. Revisit if the demo needs parallel analysis, multiple hosts or many repositories (FR-10 is Not Now). A heartbeat-based lease would allow automatic takeover without a restart.

## Validation

See `tests/test_c_runtime.py` and the [C session](../memory/sessions/2026-10-28-c-runtime.md): lifecycle, idempotent sync, single active task, zero-candidate success, unchanged-source no-op, new-commit detection with only the new unit analysed, approved edit preserved, failed-unit retry resuming without duplicates, interrupted-task recovery with stale-attempt refusal, safe source errors, read-only source, Web composition and two configurations.
