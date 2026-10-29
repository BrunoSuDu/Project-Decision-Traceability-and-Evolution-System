# ADR-0002: Implement the first B review slice with Python and relational storage

## Record and provenance

- Record status: Proposed for team integration; the requester approved proceeding with B's first usable flow. No A/C approval is claimed.
- Original implementation checkpoint: local `feat/b-review-flow` working tree based on `8e3a933`, before publication; local Docker verification is recorded below.
- B checkpoint verification: initial 21-check SQLite checkpoint retained; later 43-test checkpoint passed on native PostgreSQL 17.10 (39 passed/four skips on SQLite), plus 20 browser groups. Actual Docker Web/PostgreSQL 17.11 also passed nine build/runtime/browser/recovery/persistence groups with Linux Python 3.12.15. Those component checks did not exercise real A/C integration.
- Recorded: 2026-10-23, Europe/London. This is a current implementation choice, not recovered historical rationale.
- Proposed/implemented by: assistant. Requester: role B confirmed, identifying name unconfirmed.
- Authorization: requester approved the detailed design and then said "可以，通过，继续" after the first-flow execution order was explained.
- Sources: [B outline](../planning/B_DESIGN_OUTLINE.md), [contract](../architecture/B_DATA_AND_API_CONTRACT.md), unchanged [engineering package](../PL2_Engineering_Package_v2.1.xlsx), existing Python extractor and [implementation session](../memory/sessions/2026-10-23-b-review-implementation.md).

Current implementation mapping, 2026-10-29: B is integrated in `develop` at `8cde777`; C injects the real task/coverage service and stores A's real analysis results through B. The later NVIDIA/Qwen run completed 20/20 units with context 16384. Real answering, full-system backup and complete PoC acceptance remain open. See the [runtime guide](../runbooks/C_RUNTIME.md) and [acceptance plan](../validation/ACCEPTANCE.md). The historical rationale and Proposed team-integration status below are retained.

## Context and traceability

Deliver a small working path: explicit sample analysis persistence, candidate/source browsing, save, approve/reject, and approved history. Keep original AI/source content separate from human changes, preserve reviews after restart and avoid an AI dependency for browsing/review.

Trace: FR-04/FR-05/NFR-01/NFR-02/NFR-04/NFR-05 and C-02 -> R-04/R-05/R-09 -> VIEW-PROC/VIEW-DEP and the contract's supporting data view -> TN-03/SC-03 and TN-04/SC-04 -> implementation paths -> limited AC-04/05/11/12/14/15 evidence. At the B checkpoint R-06/R-08 and full deployment were future integration; the current mapping above distinguishes C's implemented R-08 from still-unconnected real answering.

## Alternatives

| Option | Benefit | Cost / reason for current choice |
| --- | --- | --- |
| Browser-only state | Smallest visual prototype | Cannot supply shared durable server-side records or transactional review history |
| Python Web/API, relational storage, ordinary HTML/CSS/JS | Shares project language, keeps one server/codebase, supports explicit transactional services and a build-free UI | Selected for this B slice; database/schema/identity still need integration review |
| Separate frontend framework/build and API | More frontend tooling | Adds a second build/dependency surface before this small review flow needs it; revisit for demonstrated complexity |

## Implementation choice and boundaries

Use FastAPI 0.162.0, SQLAlchemy 2.0.55, uvicorn 0.54.0 and psycopg 3.3.6. FastAPI supports [static files](https://fastapi.tiangolo.com/tutorial/static-files/) and [lifespan-aware API checks](https://fastapi.tiangolo.com/advanced/testing-events/). SQLAlchemy supplies relational mapping and transaction boundaries; reviews use an explicit conditional version/state update rather than a read-then-unconditional overwrite. See the [SQLAlchemy concurrency documentation](https://docs.sqlalchemy.org/en/20/orm/versioning.html).

PostgreSQL is the independent-server target through the [psycopg driver](https://www.psycopg.org/install/). Use a persistent volume in the review-only Compose harness; Docker's [PostgreSQL guide](https://docs.docker.com/guides/postgresql) describes why container-local data is insufficient. This is supporting implementation selection after PL2 needs/criteria, not a change to the PL2 workbook.

Docker was unavailable initially. Starting the installed Docker Desktop produced the user-visible startup error. Following the user's interruption, no further startup attempt or repair was made. An explicitly separate SQLite adapter supports the local demo. Actual PostgreSQL 17.10 was subsequently verified through a hidden disposable native cluster, retaining the independent-database target without requiring Docker. This verifies B behavior, not the complete deployed runtime view.

The UI is ordinary HTML/CSS/JavaScript served by the same API process. No external assets, frontend bundler, AI credentials or discussion connector are required. Samples are explicit synthetic fixtures, never evidence of real decisions. Declared demo identity is resolved server-side and labelled; public authenticated access is outside this version.

## Consequences and validation

Original proposals/evidence are immutable through application operations; review events contain full snapshots, field origins and actor/time. Save stays pending; only approved records enter history. Terminal reviews remain read-only. Unique mutation IDs and version checks guard retry/stale submissions. The local file survives restart; exact completed analyses reuse saved results without resetting reviews.

The independent extension provides schema v2, preserving migration, B-only backup/restore, transaction-composable storage and approved timeline. Its Questions/task port checks used explicitly synthetic adapters. PostgreSQL concurrency/snapshot evidence is complemented by B's Docker harness, including persistence after container recreation. At that checkpoint real A acquisition/AI and C's task runtime remained pending; the later C integration is described above. See the [extension session](../memory/sessions/2026-10-23-b-independent-completion.md), [Docker session](../memory/sessions/2026-10-23-b-docker-verification.md) and [dated B handoff](../planning/B_TO_AC_HANDOFF.md).

Commands and observed failure/fix history are in the implementation session and [runbook](../runbooks/LOCAL_RUN.md). Revisit the Web/UI stack, identity mode and physical schema with A/C if their integration needs conflict; preserve existing records through a reviewed migration. No historical source or prior ADR is superseded.
