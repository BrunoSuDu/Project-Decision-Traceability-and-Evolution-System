# Session: independent B completion and A/C handoff

## Attribution and scope

- Session ID: `2026-10-23-b-independent-completion`.
- Recorded checkpoint: 2026-10-23T22:17:53+01:00, Europe/London; final preservation checks follow below. Exact earlier chat timestamps are unknown.
- Requester: role B confirmed; identifying name/username unconfirmed. Contributor: assistant implemented and tested these changes.
- User request: finish all useful work that can currently be done without A/C, then synchronize what B completed and what A/C must deliver. This continues the already approved B implementation.
- Allowed: B application/storage/interfaces, necessary project-local dependencies, isolated tests and documentation/handoff. No project commit, push, PR, merge, deployment or external teammate message performed. No Docker startup/repair/reset/diagnostic upload.
- Sources: [B outline](../../planning/B_DESIGN_OUTLINE.md), [contract](../../architecture/B_DATA_AND_API_CONTRACT.md), [ADR-0002](../../decisions/ADR-0002-b-review-implementation.md), actual code/tests, unchanged engineering workbook and earlier sessions.
- Trace: FR-04/05/06/07/09 and NFR-01/02/03/04/05 -> R-04/R-05/R-09, with A's R-06 and C's R-07/R-08 boundaries -> VIEW-PROC/VIEW-DEP and supporting data view -> TN-03/SC-03, TN-04/SC-04, TN-05/SC-05, TN-06/SC-06 -> this identified working tree -> limited AC-04/05/06/07/09/11/12/13/14/15 evidence. No full requirement is declared passed.

## Baseline and preservation

- Workspace: existing checkout, branch `feat/b-review-flow`, HEAD `8e3a933f1407daeae7df5d8f88f252a95af1bca2`, no configured upstream. No branch/worktree change, staging, commit or remote refresh in this extension.
- Captured SHA-256 for all 44 Git-visible files at intake, including the previous uncommitted B design/review work. Earlier local work was preserved rather than discarded/recreated.
- The earlier implementation/session already records the user-visible Docker failure. This session deliberately used hidden native PostgreSQL test processes; no Docker interaction occurred.
- No real demonstration repository, real AI output, A/C adapter, capacity/deadline or teammate identities were available/established.

## Actions and outcomes

| Event | Assistant action | Actual outcome |
| --- | --- | --- |
| B-I01 | Add explicit additive schema v1 -> v2 migration, startup version checks and query indexes | Retained originals/approved projections/receipts survive SQLite/PostgreSQL upgrades; unknown/unversioned/incomplete schema fails |
| B-I02 | Make analysis storage usable inside an active caller Session | Flush without inner commit; synthetic completion marker and unit data commit/roll back together; actual C fence/manifest protocol still absent |
| B-I03 | Bound generated candidate IDs for maximum-length run IDs; constrain public source IDs to safe stable ASCII | PostgreSQL length case passes without changing existing short IDs |
| B-I04 | Add approved chronological timeline with scoped pagination | Known earliest linked commit times first, undated last; separate review time; not a historical decision-date claim |
| B-I05 | Add consistent approved context and A answer port | Read-only repeatable-read PostgreSQL snapshot includes C supplied-Session coverage, closes before A call; exact source/review/version/hash citations validated; explicit limits/empty/unavailable/changed-context behavior |
| B-I06 | Add typed C task/coverage ports and Web/API views | Real four-state summaries/attempt pages/sync/retry can be rendered; normal app shows not connected; lost-response UI retains identical mutation ID/body |
| B-I07 | Add checksummed B-schema logical backup/restore | Consistent export; exclusive new archive; empty-target atomic restore with source hashes/history validation; PostgreSQL -> SQLite -> PostgreSQL round trip verified |
| B-I08 | Provide opt-in canonical identity and fixed vectors | Stable source/unit identity/membership/configuration included; transient analysis/head/audit metadata excluded as documented; actual-model drift reuses and changed source/prompt changes identity; A/C adoption pending |
| B-I09 | Export schemas/complete synthetic input/OpenAPI and pin dependency constraints | Four generated artifacts checked against code/vectors; offline JSON API reference avoids external documentation assets; constrained installed set passes pip checks |
| B-I10 | Prepare [A/C handoff](../../planning/B_TO_AC_HANDOFF.md) and [integration guide](../../runbooks/B_INTEGRATION.md) | Concrete A/C deliverables, code/pseudocode boundaries, integration order and acceptance gates; material prepared locally, not sent to members |

Task tests use `tests/fakes.py` explicitly; these objects neither invoke AI nor run a worker and are not imported automatically by production/demo startup. The synthetic completion table only verifies transaction composition. A still owns semantic relevance/support and provider behavior; C still owns actual tasks, attempts, manifests/fencing, recovery/polling and observations. B must integrate their agreed domain changes later rather than inventing approval of shared contracts.

## PostgreSQL setup failure and fix

Downloaded exact `@embedded-postgres/windows-x64@17.10.0-beta.17` using npm into ignored `.local/pg-tools`, with install scripts disabled, no project npm package and no system service. The first initdb attempt failed during bootstrap with an invalid UTF-8 byte sequence when binaries lived under the Chinese workspace path. Inspection exposed the captured initializer error; it was not treated as a database pass.

The helper now copies the native binary directory into its ASCII-named temporary directory on Windows, initializes there, binds a random loopback port, launches all native helpers with hidden windows, creates disposable per-test databases, and stops/removes the owned cluster/binary copy. Actual server reports PostgreSQL 17.10. Initial and final PostgreSQL suites subsequently passed. No existing configured database, default server port or Docker engine was used. Package instructions: [package](https://www.npmjs.com/package/@embedded-postgres/windows-x64); process control reference: [PostgreSQL pg_ctl](https://www.postgresql.org/docs/current/app-pg-ctl.html).

## Executed validation

Environment: Windows, Python 3.10.11, existing Git 2.47.1.windows.2, constrained installed FastAPI/SQLAlchemy/psycopg stack, SQLite, actual PostgreSQL 17.10 and installed headless Chrome. Restricted execution needed loopback permission for API/browser/PostgreSQL checks; accepted tool execution did not modify sandbox policy or host installation.

| Check | Actual final result | Local raw evidence |
| --- | --- | --- |
| `.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s tests -v` | 43 discovered, 39 passed, four PostgreSQL-only checks skipped | ignored `.local/b-sqlite-tests.log` |
| `.venv/Scripts/python.exe -B -X utf8 scripts/verify_postgres.py` | All 43 passed, no skips; owned cluster stopped and temporary data removed | ignored `.local/b-postgres-tests.log` |
| `.venv/Scripts/python.exe -B -X utf8 scripts/verify_review_browser.py` | Ten scenario groups passed, zero JS errors | ignored `.local/b-review-browser.log`, review desktop/mobile screenshots |
| `.venv/Scripts/python.exe -B -X utf8 scripts/verify_workspace_browser.py` | Ten scenario groups passed, zero JS errors | ignored `.local/b-workspace-browser.log`, timeline/questions/tasks desktop/mobile screenshots |
| `node --check` for both JS files; `pip check`; constrained install dry run | Passed, no broken installed requirements | tool output; no dependency changes during dry run |
| CLI init/seed/backup/restore, then repeat restore into nonempty target | Passed on disposable synthetic SQLite; existing target protected | tool output; temporary files removed |
| Generated schema/vector comparison | Passed as part of both suites | committed-candidate files under `docs/contracts/` |

PostgreSQL-specific cases cover simultaneous reviews (one winner), same-key result races (one complete result), approved-record/coverage consistency during a concurrent approval, and cross-adapter backup recovery. Other checks cover rollback, preserving upgrades, immutable sources/originals, stale writes/uncertain receipts, exact answer citations, empty/failed/malformed AI behavior and real unconnected UI state.

Visual inspection: desktop question/source detail and timeline, plus mobile task pages were reviewed; layout is readable and browser assertions found no horizontal overflow. Review screenshots also retain the existing responsive flow. All QA servers/threads/browsers close in `finally`; PostgreSQL helper reports controlled stop/removal. The Starlette/httpx test-client deprecation warning remains; tests pass with the constrained versions. Full containers, real AI semantics, worker interruption/polling and complete PoC runtime/reproduction were not tested.

## Changed scope and remaining work

New paths: `review_app/{backup,identity,integrations,projections}.py`, `review_app/static/workspace.js`, `constraints.txt`, generated `docs/contracts/`, A/C handoff and integration guide, contract/PostgreSQL/workspace-browser scripts, test support/fakes and independent B tests.

Extended paths: storage/session/snapshot support, schema initialization/migration, input validation, CLI recovery commands, API and HTML/CSS/JS navigation, requirements/container dependency copy, original review test setup for both backends, README/runbook/acceptance/design/contract/ADR/current state/findings. The earlier browser script, synthetic demo, extractor, workbook, Portuguese plan, architecture/ADR-0001, repository instructions and previous session files are preserved.

Before the new session file, hash comparison found 19 expected modified intake paths, 20 new paths, no missing intake path and 25 unchanged intake files. Final file/link/Git checks follow below. All work remains local, unstaged/uncommitted; no external synchronization is claimed. The handoff gives the next order: confirm actual source/schema/key/task/identity choices -> real A analysis -> C atomic worker/coverage -> real cited answers -> polling/recovery -> three-runtime/source-read-only/full backup/reproduction -> normally reviewed integration when authorized.

## Final checkpoint, 2026-10-23T22:21:05+01:00

Final schema/reference review aligned OpenAPI's documented validation errors with the actual `400` error envelope and removed the unused default `422` declaration. `/docs` redirects to the local JSON reference without external CDN assets. Schemas were regenerated and the final suites passed again: SQLite 43 discovered/39 passed/four skipped (8.892s); PostgreSQL all 43 passed (28.961s), with controlled cluster stop/removal. Browser behavior is unchanged from the passing 20 scenario groups. The CLI smoke check passed; the completed session file resolved the in-progress documentation links, and the final local Markdown link check found none broken. `git diff --check` passed and the index remained empty.

Prepared a local source handoff bundle at ignored `.local/b-handoff-2026-10-23.zip` with a file-hash/base-revision manifest, without Git metadata, installed dependencies, runtime databases or secrets. Final bundle and preservation results are also retained in ignored `.local/b-handoff-verification.json`. The source scope contains 65 Git-visible files: 20 tracked and 45 untracked. Git status has six modified tracked paths from the complete pending B work and 45 untracked paths; nothing is staged. No commit/push/PR/merge or teammate notification occurred. The original protected files and all three prior session records retain their intake hashes.
