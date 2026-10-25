# Connect A/C to B's local application

Status: implemented B interfaces; actual A/C adapters are pending. See [ownership and deliverables](../planning/B_TO_AC_HANDOFF.md). Contract version is `0.1`; database schema version is `2`; these are separate from candidate/task concurrency versions.

## Analysis persistence

This example uses an explicitly synthetic fixture and an existing, initialized database configured outside Git. It is an example command for integration, not an import already executed on a real source:

```python
import json
from pathlib import Path
from review_app.contracts import AnalysisInput
from review_app.database import initialize, make_engine
from review_app.storage import Store
from review_app.web import Settings

engine = make_engine(Settings.from_env().database_url)
try:
    initialize(engine)
    fixture = json.loads(Path("docs/contracts/analysis.synthetic.json").read_text(encoding="utf-8"))
    result = Store(engine).store_analysis(AnalysisInput.model_validate(fixture))
    print(result)  # saved or reused run ID and candidate count; no source content
finally:
    engine.dispose()
```

Use this only on an isolated synthetic integration database. Real analysis must contain actual acquired provenance and `synthetic=false`. Do not co-mingle labelled examples with the demonstration project's history. IDs exposed through paths use 1–128 ASCII letters/digits or `_.:-`. Candidate IDs are derived by B, with a hash fallback for long run IDs.

The canonical proposal lives in `review_app/identity.py`. `analysis_identity(change_set, evidence, configuration)` returns algorithm/input/configuration/key values. It includes stable change-set identity/membership and selected evidence IDs/order, excludes the supplied `input_digest`, canonicalizes the evidence payload list by ID, preserves commit/other array order, sorts JSON object keys, uses compact UTF-8 without Unicode normalization, rejects non-finite numbers and excludes only top-level `actual_model` from requested configuration. Stable source IDs must not be regenerated on retries. Do not put credentials, run IDs, analysis/review times, branch-head observations or other transient data into requested configuration; original source times remain input provenance. Stable prompt/grouping/selection/truncation/generation versions must be present. B recomputes/enforces values only for opt-in `b-canonical-json-v1`; legacy/demo algorithm labels remain caller-supplied. A/C adoption is pending.

## C's shared completion transaction

The following is pseudocode around the real, executable `Store` operation. The named C operations do not exist in B's implementation:

```python
# Git/AI work completes BEFORE entering a write transaction.
result = AnalysisInput.model_validate(actual_a_result)
with store.sessions.begin() as session:
    c_check_active_attempt_and_manifest(session, task_id, attempt_fence, expected_task_version)
    saved = store.store_analysis(result, session=session)
    c_save_unit_reference_and_receipt(session, task_id, unit_id, saved)
    c_update_manifest_coverage_and_maybe_complete_task(session, task_id)
# Acknowledge only after the context exits and commits.
```

The Session must already have an active transaction bound to the same Store engine. B flushes but does not commit or roll back the caller-owned transaction. On **any** exception, exit/roll back the whole transaction; retry from a new transaction and re-check the fence/version. Never catch an error and mark the task complete in a `finally` block. An uncertain acknowledgement must reuse the same C receipt identity; it must not reset approved candidates. C owns unit receipts, stale-attempt exclusion and manifest completeness. B's current per-analysis adapter is not a substitute for them.

## Web composition

```python
from review_app.integrations import Services
from review_app.web import Settings, create_app

# RealAnswerer and RealTaskService are supplied by A/C, not shipped by B.
settings = Settings.from_env()
services = Services(
    answerer=RealAnswerer(...),
    tasks=RealTaskService(...),
    configuration_reference="the-agreed-configured-source-id",
)
app = create_app(settings, services)
```

Provide a normal uvicorn application factory/entry point in the agreed composition module. Use the same configured database for C writes and B reads. Current `python -m review_app serve`/`demo` creates `Services()` with no integrations and accurately displays unavailable state. B never automatically imports the test adapters.

The Python port signatures are in `review_app/integrations.py`; return the typed model or its dictionary form. C must sanitize task errors before returning them. Adapter exceptions do not expose their message/credentials in HTTP responses. A/C adapters must bound network/worker-service timeouts; the current synchronous in-process port does not forcibly cancel arbitrary adapter code.

## Questions and coverage

B captures approved records and C coverage in one database snapshot, releases the transaction, then calls `answer(question, context)` with a separate copy. PostgreSQL uses `REPEATABLE READ`; SQLite uses an explicit transaction. C's `coverage(session)` must query the supplied Session and perform no network calls, independent transactions or writes. If coverage lives elsewhere, it cannot claim this consistency guarantee; agree an explicit alternative.

Context is currently limited to 50 records ordered by candidate ID and 200,000 JSON characters. Omission is explicit; this is not a relevance ranking. A must return insufficient evidence when that supplied scope cannot support an answer. Scaling/relevance changes require a reviewed retrieval design. Every claim needs at least one citation tuple:

`(candidate_id, candidate_version, review_id, evidence_id, revision, content_digest)`.

All tuple members must match the supplied approved snapshot. B rejects foreign/pending/rejected, stale-version or changed-source references with `502 invalid_answer`. Original proposal, current human text and field origins remain distinct in context. Matching references do not prove the wording is supported; A owns semantic verification. No approved history returns `empty_history` without calling AI. Missing A service/transport failure returns `503`; malformed output returns `502`. A changed context after generation adds a visible earlier-snapshot notice. Questions/answers are not persisted or ingested as source history.

C returns unknown values as `null`, including unknown manifest/counts, and includes explicit notices. `coverage_version` must change when its scoped detection/import/completion/review projection changes. The UI displays observation time; it never claims a recorded revision proves the current code/deployment state.

## Task operations

- `GET /api/v1/tasks?limit=25&cursor=...`: actual bounded state summaries; maximum 100.
- `GET /api/v1/tasks/{id}`: progress, manifest/configuration and up to 25 attempts.
- `GET /api/v1/tasks/{id}/attempts?before_number=...`: older attempts; retain all pages.
- `POST /api/v1/tasks/sync`: configured-source reference plus stable mutation ID. Queued/active returns 202; unchanged/retry-required returns 200.
- `POST /api/v1/tasks/{id}/retry`: expected failed-task version plus stable mutation ID. Wrong state/version returns 409; accepted identified work returns 202.

C owns cursor scope/validation and transactional idempotency. UI unknown-outcome retry preserves the exact request body/ID; it blocks another task mutation until confirmation. Refresh reads state but does not silently retry a write. No browser polling loop is introduced by B.

See [schemas and regeneration](../contracts/README.md), [runbook](LOCAL_RUN.md) and [joint acceptance sequence](../planning/B_TO_AC_HANDOFF.md).
