# ADR-0003: Database-backed tasks with one fenced serial worker

## Summary, 2026-12-15

- **Decision:** tasks are stored in PostgreSQL, and one worker does one task at a time. After an interruption, a person starts the Retry.
- **Why:** a result and its progress are saved together, so a crash does not lose or duplicate decisions. No extra queue system is needed.
- **Cost:** no parallel analysis. The worker must ask the database for new work.
- **Current state:** implemented in `develop` at 878a3a0; 38 of 38 counted interruptions recovered without duplicates. Team acceptance is pending. The sections below are the original record, with outdated points corrected.

## Record and provenance

- Record status: Proposed by member C; team acceptance pending.
- Implementation: `task_runtime/` package, `runtime.Dockerfile`, `compose.poc.yaml` (working tree based on develop, 2026-10-28).
- Initial native verification: 12 C tests on SQLite and PostgreSQL 16.15; full suite 95/95 on PostgreSQL; native end-to-end run with Web + worker + PostgreSQL including `kill -9` recovery. Docker images were not built in that environment because the registry was unreachable.
- Recorded at: 2026-10-28, Europe/Lisbon.
- Proposed by: requester in role C, with an AI assistant implementing. Accepted by: Pending.
- Builds on: [ADR-0001](ADR-0001-web-worker-separation.md) (Web/worker separation, still Proposed) and B's ports in `review_app/integrations.py`.

Current implementation mapping, 2026-10-29: C's runtime is integrated at `8cde777`. The later [scripted Docker checkpoint](../validation/evidence/2026-10-28-c-docker-run.txt) and the subsequent real NVIDIA/Qwen 20-unit analysis-to-storage run extend the original native verification. Their different source/configuration scopes are in the [runtime guide](../runbooks/C_RUNTIME.md) and [acceptance plan](../validation/ACCEPTANCE.md). Execution does not change this record's Proposed status or establish team acceptance.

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

Retry uses the plan and settings of the failed task. After a change of settings, use Sync: it creates a new task, and a new configuration reference is not needed. (Corrected on 2026-12-15; the earlier text asked for a new reference. See the update at the end.) Full-system backup must include C's separate runtime tables; B's existing archive does not. Polling reads a local branch and does not fetch GitHub. These implementation limits remain open rather than being silently treated as completed design guarantees.

## Validation

See `tests/test_c_runtime.py` and the [C session](../memory/sessions/2026-10-28-c-runtime.md): lifecycle, idempotent sync, single active task, zero-candidate success, unchanged-source no-op, new-commit detection with only the new unit analysed, approved edit preserved, failed-unit retry resuming without duplicates, interrupted-task recovery with stale-attempt refusal, safe source errors, read-only source, Web composition and two configurations.

## Update, 2026-12-15 (Europe/London): failed tasks block only matching settings

Previously, any latest `Failed` task caused both `poll_once()` and `sync()` to return `retry_required` even after the operator changed settings (such as `ANALYZER_NUM_CTX` or `SOURCE_DOCUMENTS`), while `retry()` still ran against the old frozen manifest and could execute mismatched provider settings against old unit keys. That left a repeatedly failing document able to stall future commits until `SOURCE_CONFIG_ID` was renamed, and contradicted section 5.3 of [B_DATA_AND_API_CONTRACT.md](../architecture/B_DATA_AND_API_CONTRACT.md) ("Configuration or source changes create different work").

`task_runtime/service.py` (`blocks_new_work`) and `task_runtime/worker.py` (`poll_once`) now scope the failed-task guard to matching `config_digest`:
1. Unchanged settings after a failure still return `retry_required` (including when new commits arrive), preventing infinite retry loops.
2. Changed settings let polling and manual Sync queue a new task under the same `SOURCE_CONFIG_ID`, leaving the old failed task, error, and attempt history intact and reusing already-completed analysis keys.
3. `retry()` rejects retrying an old failed task whose `config_digest` no longer matches the running configuration with HTTP 409 (`task_configuration_changed`), directing the user to Sync while still honouring idempotent replays of already-committed retry `mutation_id` receipts.

See **OF-37** in [OPEN_FINDINGS.md](../memory/OPEN_FINDINGS.md) and the [session](../memory/sessions/2026-12-15-failed-task-config-fix.md).
