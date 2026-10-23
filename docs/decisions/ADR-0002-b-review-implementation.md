# ADR-0002: Implement the first B review slice with Python and relational storage

## Record and provenance

- Record status: Proposed for team integration; the requester approved proceeding with B's first usable flow. No A/C approval is claimed.
- Implementation: present in the local `feat/b-review-flow` working tree based on `8e3a933`; no new commit/published release. Local Docker verification is recorded below.
- Verification: initial 21-check SQLite checkpoint retained; later 43-test checkpoint passed on native PostgreSQL 17.10 (39 passed/four skips on SQLite), plus 20 browser groups. Actual Docker Web/PostgreSQL 17.11 also passed nine build/runtime/browser/recovery/persistence groups with Linux Python 3.12.15. Full A/C runtime integration remains unverified.
- Recorded: 2026-10-23, Europe/London. This is a current implementation choice, not recovered historical rationale.
- Proposed/implemented by: assistant. Requester: role B confirmed, identifying name unconfirmed.
- Authorization: requester approved the detailed design and then said "可以，通过，继续" after the first-flow execution order was explained.
- Sources: [B outline](../planning/B_DESIGN_OUTLINE.md), [contract](../architecture/B_DATA_AND_API_CONTRACT.md), unchanged [engineering package](../PL2_Engineering_Package_v2.1.xlsx), existing Python extractor and [implementation session](../memory/sessions/2026-10-23-b-review-implementation.md).

## Context and traceability

Deliver a small working path: explicit sample analysis persistence, candidate/source browsing, save, approve/reject, and approved history. Keep original AI/source content separate from human changes, preserve reviews after restart and avoid an AI dependency for browsing/review.

Trace: FR-04/FR-05/NFR-01/NFR-02/NFR-04/NFR-05 and C-02 -> R-04/R-05/R-09 -> VIEW-PROC/VIEW-DEP and the contract's supporting data view -> TN-03/SC-03 and TN-04/SC-04 -> current working-tree paths -> limited AC-04/05/11/12/14/15 evidence. R-06/R-08 and full deployment remain future integration.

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

The independent extension provides schema v2, preserving migration, backup/restore, transaction-composable storage and approved timeline. Questions/task ports use explicitly synthetic test adapters. PostgreSQL concurrency/snapshot evidence is complemented by the actual B Docker harness, including volume-backed persistence after containers are recreated. Real A acquisition/AI and C tasks/worker/manifests/fencing/polling/coverage and full three-runtime reproduction remain pending. See the [extension session](../memory/sessions/2026-10-23-b-independent-completion.md), [Docker session](../memory/sessions/2026-10-23-b-docker-verification.md) and [A/C handoff](../planning/B_TO_AC_HANDOFF.md).

Commands and observed failure/fix history are in the implementation session and [runbook](../runbooks/LOCAL_RUN.md). Revisit the Web/UI stack, identity mode and physical schema with A/C if their integration needs conflict; preserve existing records through a reviewed migration. No historical source or prior ADR is superseded.
