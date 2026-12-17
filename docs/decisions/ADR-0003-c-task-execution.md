# ADR-0003: Database-backed tasks with one fenced serial worker

## Summary, 2026-12-16

- **Decision:** tasks are stored in PostgreSQL, and one worker does one task at a time. After an interruption, a person starts the Retry.
- **Why:** a result and its progress are saved together, so a crash does not lose or duplicate decisions. No extra queue system is needed.
- **Cost:** no parallel analysis. The worker must ask the database for new work.
- **Current state:** implemented in `develop` at 878a3a0; 38 of 38 counted interruptions recovered without duplicates. The 16 December update at the end adds three changes: an update reads only new commits, a restart recovers tasks of every configuration, and a model call that times out is tried once more. Accepted by the three members on 2026-12-16. The sections below are the original record, with outdated points corrected.

## Record and provenance

- Record status: Accepted on 2026-12-16; before that Proposed by member C.
- Accepted by and when: Bruno Su Du, Amine Khalfallah and David Fernandes, 2026-12-16. Evidence: Bruno Su Du reported the agreement of all three members in chat; there is no separate written confirmation from each member ([session](../memory/sessions/2026-12-17-decision-acceptance.md)).
- Implementation: `task_runtime/` package, `runtime.Dockerfile`, `compose.poc.yaml` (working tree based on develop, 2026-10-28).
- Initial native verification: 12 C tests on SQLite and PostgreSQL 16.15; full suite 95/95 on PostgreSQL; native end-to-end run with Web + worker + PostgreSQL including `kill -9` recovery. Docker images were not built in that environment because the registry was unreachable.
- Recorded at: 2026-10-28, Europe/Lisbon.
- Proposed by: requester in role C, with an AI assistant implementing.
- Builds on: [ADR-0001](ADR-0001-web-worker-separation.md) (Web/worker separation) and B's ports in `review_app/integrations.py`.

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

## Update, 2026-12-16 (Europe/London): incremental planning, cross-configuration recovery and timeout resilience

Three runtime gaps recorded in [OPEN_FINDINGS.md](../memory/OPEN_FINDINGS.md) were addressed on `fix/runtime-gaps` without changing the database schema (`runtime_schema_version` stays 1, B schema stays 2), API shapes, `config_digest` or existing analysis keys:

1. **Reuse previous frozen plans during planning (OF-36, OF-30).** `Worker._freeze_plan()` looks up the most recent frozen `tasks.plan` with the same `repo_id`, `branch`, `synthetic`, `extraction_settings` and top-level `reuse_version: "1"` (outside any open transaction before reading Git). `pipeline_bridge.build_plan()` lists commits and parents in one `git rev-list --reverse --parents` call, validates each cached commit's `commit_message`, `diff_base` (against the current first parent or empty tree) and evidence ID digest, and runs Git extraction only for new or unvalidated commits. Grouping still runs over all commits so a new commit referencing an earlier `#n` joins the existing unit; selected documents are still read fresh. A progress callback refreshes `worker.heartbeat()` after each commit read (no unconditional background thread, so a stalled Git command still ages the heartbeat).
   - *Alternatives considered:* a dedicated commit-cache table (rejected because it requires a schema migration and complicates rollback to older images) and an in-memory worker cache (rejected because it is lost on worker restart or Kubernetes pod replacement). Reusing `tasks.plan` persists across restarts and stays backwards-compatible with older images.
   - *Key stability:* `reuse_version` lives at the top level of `tasks.plan`, never inside `extraction_settings` or `grouping`, so existing analysis keys remain identical.
2. **Recover `Running` tasks of every configuration at startup (OF-26).** `Worker.recover()` now marks all `Running` tasks across all `config_reference` values as `Failed` with `INTERRUPTED`, increments `version` and `fence`, and logs one `tasks_recovered` warning per configuration using each task's own `config_reference`. This relies on the single-worker-per-database design above (and Kubernetes `replicas: 1` with `Recreate`); if a second worker were started by mistake, the bumped `fence` still rejects late writes, so the worst case is a failed task rather than corrupt data. `Queued` tasks of other configurations remain `Queued` so switching back to an earlier `SOURCE_CONFIG_ID` can still run them.
3. **Faster recovery from a stalled model call (OF-35).** The runtime default `ANALYZER_TIMEOUT` is lowered from 300 s to 120 s (CPU-only hosts can set `600`); `ANALYZER_KEEP_ALIVE` defaults to `30m` for both analysis and questions; `OllamaProvider` accepts a separate `max_output_tokens` cap (the worker passes `4096`) and raises `OutputLimitReached` (`output_limit`) when Ollama reports `done_reason == "length"` instead of saving truncated output; and `WatchedProvider.generate()` retries **at most once** automatically when a call raises `ProviderTimeout` (unless the worker is stopping). Non-timeout failures (connection refused, HTTP errors, `output_limit`, malformed output, oversized prompts) and web Questions calls are never retried automatically.
   - *Relation to manual retry:* this single in-flight timeout retry happens before a task fails. Once a task enters `Failed`, it still waits for explicit human Retry exactly as decided in this ADR.
   - *Key stability:* `timeout`, `keep_alive`, retry count and `max_output_tokens` stay out of `describe()`, `RuntimeConfig.requested()`, `config_digest` and `analysis_key`, because they control whether a call completes rather than changing any accepted completed result (truncated outputs fail and are never stored).

When this update was written, the ADR was still `Proposed` (OF-39); it was accepted later the same day. See the [session](../memory/sessions/2026-12-16-runtime-gaps.md).
