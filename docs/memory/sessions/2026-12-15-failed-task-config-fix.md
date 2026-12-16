# Session: 2026-12-15, failed-task configuration-change fix (OF-37)

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-15T17:15+00:00, Europe/London.
- Occurred at: 2026-12-15.
- Requester: Unconfirmed in chat.
- Contributors / assistant: Antigravity implemented, verified and documented per `PROMPT-fix-and-merge.md`.
- User objective and allowed actions: commit the existing document-import feature on `feat/document-import`; fix the failed-task guard so changed settings (`config_digest`) allow polling and Sync to start new work while rejecting retries of stale-config failed tasks (`HTTP 409 task_configuration_changed`); run SQLite, PostgreSQL, regression and small-scale NFR-03/NFR-02 Compose regression checks; update English docs and commit the fix locally; then commit NFR measurements on `integration/final-demo`, merge `feat/document-import` (`--no-ff`), re-verify, and update `iacd-demo`.
- Explicit exclusions: no push, PR, edits to `develop`/`main` or other worktrees, edits to `demo-source`, `git stash`, history rewrites, `docker compose down -v`, approving/rejecting real-project candidates, or writing passwords into Git/reports.
- Relevant IDs: FR-08, FR-09, NFR-02, NFR-03, OF-37, ADR-0003, `B_DATA_AND_API_CONTRACT.md` §5.3.

## Baseline

- `feat/document-import` at `b46321c` (`feat(source): import explicitly selected versioned documents`, committed right before this fix from the 18-file working tree based on `ba95d31`).

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| E-01 | Assistant | Committed existing document-import work (`18` explicitly staged files) on `feat/document-import` | Completed (`b46321c`) |
| E-02 | Assistant | Added shared `blocks_new_work(last, config)` in `task_runtime/service.py`, wired it in `sync()` and `task_runtime/worker.py` `poll_once()`, and added `task_configuration_changed` (409) guard in `retry()` after receipt/state/version checks | Completed; no schema, API, `config_digest`, or analysis-key changes |
| E-03 | Assistant | Added 4 tests in `tests/test_c_runtime.py` and 1 document-recovery end-to-end test in `tests/test_documents.py` | Completed |
| E-04 | Assistant | Ran SQLite full suite, temporary PostgreSQL 17.10 full suite, and 6.1 commit-unit regression check | Verified: 166 run / 162 passed / 4 skipped (SQLite); 166/166 passed (PostgreSQL 17.10); exact 6.1 baseline MD5 and digest |
| E-05 | Assistant | Ran small-scale NFR-03 (`--phase analysis --trials 5`) and NFR-02 (`--repeats 5`) regression check in isolated Compose project `iacd-fix` (`iacd-runtime:fix-test`, scripted delay 1 s, 1-commit disposable repo), temporarily pausing and then restoring `iacd-demo` | Verified: NFR-03 5/5 counted interruptions recovered (0 duplicates, median 3.48 s, browsing available 5/5); NFR-02 5/5 completed (80/80 units reused, 0 record changes); `iacd-fix` stopped and temp files removed; `iacd-demo` restored |
| E-06 | Assistant | Updated `docs/runbooks/C_RUNTIME.md`, `.env.example`, `k8s/config.env`, `docs/decisions/ADR-0003-c-task-execution.md`, `docs/memory/OPEN_FINDINGS.md` (OF-37), `docs/memory/PROJECT_STATE.md`, `docs/validation/ACCEPTANCE.md`, and this session record | Completed |

## Decisions and reasoning

See [ADR-0003 update](../../decisions/ADR-0003-c-task-execution.md#update-2026-12-15-europelondon-failed-tasks-block-only-matching-settings) and **OF-37** in [OPEN_FINDINGS.md](../OPEN_FINDINGS.md).

## Validation and handoff

- Full SQLite suite: 166 run, 162 passed, 4 skipped.
- Disposable PostgreSQL 17.10 suite (`scripts/verify_postgres.py`): 166 run, 166 passed.
- 6.1 regression (`demo-source` @ `8d9520a`): `26 4646fa30f2cfd46518150832fe9321dc 7c34387cb3f149645d8ae97da5d409cdcde6a55cf3f5ea75c8955cb04b9be9be`.
- Small-scale Compose regression (`iacd-fix`, kept separate from formal NFR counts): NFR-03 5/5 recovered, 0 duplicates; NFR-02 5/5 repeats, 80/80 units reused, 0 changes.
- Changed paths in Commit #2 on `feat/document-import`: `task_runtime/service.py`, `task_runtime/worker.py`, `tests/test_c_runtime.py`, `tests/test_documents.py`, `docs/runbooks/C_RUNTIME.md`, `.env.example`, `k8s/config.env`, `docs/decisions/ADR-0003-c-task-execution.md`, `docs/memory/OPEN_FINDINGS.md`, `docs/memory/PROJECT_STATE.md`, `docs/validation/ACCEPTANCE.md`, `docs/memory/sessions/2026-12-15-failed-task-config-fix.md`.
