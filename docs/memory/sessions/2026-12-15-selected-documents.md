# Session: 2026-12-15, selected versioned document import

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-15T16:25+00:00, Europe/London.
- Occurred at: 2026-12-15.
- Requester: Unconfirmed in chat.
- Contributors / assistant: Antigravity implemented, tested and documented according to the requester's specification (`PROMPT-document-import.md`).
- User objective and allowed actions: create branch `feat/document-import` and worktree `D:\Desktop\IACD\Project-Decision-Traceability-docs` from `integration/final-demo` (`ba95d31`); implement minimal FR-01 / AC-01 selected versioned document import; run unit, regression, PostgreSQL, and isolated Docker Compose real-model verification (`iacd-docs`, temporarily pausing and then restoring `iacd-demo`); update English documentation.
- Explicit exclusions: no commit, push, PR, or merge; no changes to other worktrees, database schema, HTTP API, contracts, or commit-unit prompts/keys; never run `docker compose down -v`; never approve or reject real-project candidates; never write passwords into Git or reports.
- Original evidence and relevant requirement/decision IDs: FR-01, AC-01, C-02, NFR-02, NFR-05, NFR-06, OF-11, OF-34, ADR-0001, ADR-0003, ADR-0005, ADR-0007.

## Baseline

- Base branch/commit: `integration/final-demo` at `ba95d31` (`feat(monitoring): add read-only metrics, Prometheus and Grafana dashboard`).
- New worktree: `D:\Desktop\IACD\Project-Decision-Traceability-docs` on `feat/document-import`.
- Baseline unit suite (SQLite): 143 run, 139 passed, 4 PostgreSQL-only skipped (82.2 s).
- Baseline 6.1 commit-unit regression (`demo-source` at `8d9520a172f74dc65ee428b5525126633a3b827c`): `26 4646fa30f2cfd46518150832fe9321dc 7c34387cb3f149645d8ae97da5d409cdcde6a55cf3f5ea75c8955cb04b9be9be`.

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| E-01 | Assistant | Created worktree/branch `feat/document-import` from `integration/final-demo` (`ba95d31`) and ran baseline checks | Completed; 143 tests (4 skipped) and exact 6.1 baseline hash verified |
| E-02 | Assistant | Added `SOURCE_DOCUMENTS` config parsing, validation, sorting and `requested()` omission when empty (`task_runtime/config.py`, `compose.poc.yaml`, `.env.example`, `k8s/config.env`) | Completed; rejects invalid paths, wildcards, duplicates and >20 entries |
| E-03 | Assistant | Implemented `pipeline/extract_documents.py` (stdlib only, 3 Git calls per file with `-c safe.directory=*`, 5 non-fatal `not_imported` reasons, code-fence-aware Markdown chunker at 1,200 chars) and integrated into `pipeline/build_units.py` | Completed; document units appended after commit units with distinct IDs covering `kind`, `path`, `revision`, `splitter` and `synthetic` |
| E-04 | Assistant | Implemented line-number selection document analysis (`a-document-prompts-v1` / `a-document-analyser-0.1`, step `document_part`, 12,000-char parts, unnumbered headings/tables/code/blanks, schema `enum` + Python validation, `dropped_candidates`, verbatim reasons) and unified `requested_configuration()` across `analyze_units.py` and `pipeline_bridge.py` | Completed; commit-unit prompts, versions and keys untouched |
| E-05 | Assistant | Added `document_imported`/`document_not_imported` structured log fields (`logging_setup.py`, `worker.py`), `coverage()` missing-document notices (`service.py`), document line-range display (`review_app/static/app.js`), and `ScriptedDemoProvider` support (`pipeline_bridge.py`) | Completed; `node --check review_app/static/app.js` passed |
| E-06 | Assistant | Ran 6.1 regression check with and without `documents` on `demo-source` | Verified; commit-unit MD5 `4646fa30f2cfd46518150832fe9321dc` and no-docs config digest identical; 2 extra `selected-document` units added when configured |
| E-07 | Assistant | Authored `tests/test_documents.py` (18 tests) and ran SQLite, disposable PostgreSQL 17.10, and stdlib-only A suites | Verified; 161 run / 157 passed / 4 skipped (SQLite), 161/161 passed (PostgreSQL 17.10), 57/57 passed (stdlib `-S`) |
| E-08 | Assistant | Built `iacd-runtime:docs-test`, paused `iacd-demo`, ran isolated `iacd-docs` Compose stack with `qwen3.5:4b-q4_K_M` (`num_ctx=16384`) against a disposable 3-commit fixture repo (`ADR-0003`, `DOCKER_STARTUP_DIAGNOSIS.md`, missing path), inspected API, worker logs and live Web UI (`http://127.0.0.1:8000`), tested repeat sync, stopped `iacd-docs`, removed temp env/fixture, and restored `iacd-demo` | Verified; Task 1 completed 5/5 (ADR-0003: 1 candidate with verbatim documented reason and no rejected alternatives in 4.3 s; diagnosis runbook: 0 candidates in 2.0 s; missing doc in coverage notices & WARNING log); Web UI showed `lines 1–11`..`38–46` and notice with 0 JS errors; Task 2 reused 5/5 units in 3.4 s with 0 model calls; fixture repo unmodified; `iacd-demo` restored |
| E-09 | Assistant | Appended English documentation: `ADR-0007-selected-documents.md`, `C_RUNTIME.md`, `ACCEPTANCE.md`, `PROJECT_STATE.md`, and this session record | Completed |

## Decisions and reasoning

See [ADR-0007](../../decisions/ADR-0007-selected-documents.md) (Proposed). Key limitations explicitly recorded: modifying a document causes re-analysis and may re-propose similar candidates; the same decision may be proposed from both commit and document units (observed on ADR-0003 in E-08); verified line citations do not establish that the AI's judgement is correct; standalone discussion exports remain unimplemented.

## Validation and handoff

- Actual checks and results:
  - 6.1 regression (`demo-source` @ `8d9520a`): no-docs `26 4646fa30f2cfd46518150832fe9321dc 7c34387cb3f149645d8ae97da5d409cdcde6a55cf3f5ea75c8955cb04b9be9be`; with 2 ADRs: commit units `26 4646fa30f2cfd46518150832fe9321dc` + 2 `selected-document` units.
  - `unittest discover -s tests -t .` (SQLite, Python 3.10.11): 161 run, 157 passed, 4 skipped.
  - `scripts/verify_postgres.py` (disposable PostgreSQL 17.10): 161 run, 161 passed.
  - Stdlib-only A suite (`-S`): 57 passed; `node --check review_app/static/app.js`: exit 0.
  - Real-model Compose (`iacd-docs`, `qwen3.5:4b-q4_K_M`, `num_ctx=16384`): 5/5 completed, repeat sync 5/5 reused, Review/Tasks UI verified.
- Changed paths (uncommitted on `feat/document-import`):
  - Added: `pipeline/extract_documents.py`, `tests/test_documents.py`, `docs/decisions/ADR-0007-selected-documents.md`, `docs/memory/sessions/2026-12-15-selected-documents.md`.
  - Modified: `pipeline/build_units.py`, `pipeline/analyze_units.py`, `task_runtime/config.py`, `task_runtime/pipeline_bridge.py`, `task_runtime/logging_setup.py`, `task_runtime/worker.py`, `task_runtime/service.py`, `review_app/static/app.js`, `compose.poc.yaml`, `.env.example`, `k8s/config.env`, `docs/runbooks/C_RUNTIME.md`, `docs/validation/ACCEPTANCE.md`, `docs/memory/PROJECT_STATE.md`.
- Not verified / remaining work: standalone discussion exports remain unimplemented; Kubernetes deployment with `SOURCE_DOCUMENTS`, full project history real-model run with `SOURCE_DOCUMENTS`, ground-truth accuracy scoring, and teammate review/reproduction remain open.
- Git/external operations actually performed: `git worktree add -b feat/document-import ../Project-Decision-Traceability-docs integration/final-demo`; temporary Docker Compose project `iacd-docs` (`build`, `up`, `stop`), `iacd-demo` (`stop`, `start`). No commit, push, PR, merge, or `down -v`.
