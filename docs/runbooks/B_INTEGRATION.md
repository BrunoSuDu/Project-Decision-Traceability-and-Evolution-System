# Connect A/C to B's local application

Status, 2026-10-29, implementation baseline `8cde777`: C's real task/coverage adapter and worker connect A's pipeline to B storage. Use [C runtime operation](C_RUNTIME.md) for the application. Update, 2026-12-15: answers from approved history are connected when `ANALYZER_PROVIDER=ollama` ([ADR-0008](../decisions/ADR-0008-local-model-checked-answers.md)). The [original B handoff](../planning/B_TO_AC_HANDOFF.md) is a dated planning checkpoint, not a list of still-missing C modules. Contract version is `0.1`, B schema version is `2`, and C separately tracks runtime schema version `1`; candidate/task concurrency versions are different again.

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

The canonical algorithm lives in `review_app/identity.py`. `analysis_identity(change_set, evidence, configuration)` returns algorithm/input/configuration/key values. It includes stable change-set identity/membership and selected evidence IDs/order, excludes the supplied `input_digest`, canonicalizes the evidence payload list by ID, preserves commit/other array order, sorts JSON object keys, uses compact UTF-8 without Unicode normalization, rejects non-finite numbers and excludes only top-level `actual_model` from requested configuration. Stable source IDs must not be regenerated on retries. Do not put credentials, run IDs, analysis/review times, branch-head observations or other transient data into requested configuration; original source times remain input provenance. Stable prompt/grouping/selection/truncation/generation versions must be present. B recomputes/enforces values for opt-in `b-canonical-json-v1`; legacy/demo labels remain caller-supplied. A emits that algorithm, and C's `pipeline_bridge.unit_keys()` computes the same identity before model execution. Technical adoption does not establish team approval of every proposed contract choice.

In the integrated path, `task_runtime/pipeline_bridge.py` calls A's extractor, builder and analyzer directly. The worker validates completed `AnalysisInput` payloads and stores them through B. It does not consume an `analyses.json` file, and no `import-analyses` command is shipped in this revision. The synthetic example above demonstrates the internal storage boundary only.

## C's shared completion transaction

The actual implementation is `task_runtime/worker.py`: claim/freeze first, then `_complete_unit()` rechecks task ownership/fence and atomically writes B's result plus C's unit receipt/progress. `_finish()` requires every manifest unit. The following remains conceptual pseudocode; its `c_*` names are explanatory, not functions to copy into the application:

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
from task_runtime.__main__ import build_app

# Reads runtime environment; initializes B/C schemas in the configured database.
# Injects RuntimeTaskService and the configured source reference.
app = build_app()
```

Launch the integrated Web/API with `python -m task_runtime web`; launch its separate worker with `python -m task_runtime worker`. Both use the same configured database. `build_app()` supplies `Services(answerer=make_answerer(config), tasks=RuntimeTaskService(...), configuration_reference=...)`. The answer provider is set with `ANALYZER_PROVIDER=ollama` and stays unset with the scripted provider. Standalone `python -m review_app serve`/`demo` still creates `Services()` with no integrations. Neither path automatically imports test adapters. Any other answer provider must be wired deliberately and meet the answer contract below.

The Python port signatures are in `review_app/integrations.py`; return the typed model or its dictionary form. C must sanitize task errors before returning them. Adapter exceptions do not expose their message/credentials in HTTP responses. A/C adapters must bound network/worker-service timeouts; the current synchronous in-process port does not forcibly cancel arbitrary adapter code.

## Questions and coverage

B captures approved records and C coverage in one database snapshot, releases the transaction, then calls `answer(question, context)` with a separate copy. PostgreSQL uses `REPEATABLE READ`; SQLite uses an explicit transaction. C's `coverage(session)` must query the supplied Session and perform no network calls, independent transactions or writes. If coverage lives elsewhere, it cannot claim this consistency guarantee; agree an explicit alternative.

Context is currently limited to 50 records ordered by candidate ID and 200,000 JSON characters. Omission is explicit; this is not a relevance ranking. A must return insufficient evidence when that supplied scope cannot support an answer. Scaling/relevance changes require a reviewed retrieval design. Every claim needs at least one citation tuple:

`(candidate_id, candidate_version, review_id, evidence_id, revision, content_digest)`.

All tuple members must match the supplied approved snapshot. B rejects foreign/pending/rejected, stale-version or changed-source references with `502 invalid_answer`. Original proposal, current human text and field origins remain distinct in context. Matching references do not prove the wording is supported; A owns semantic verification. No approved history returns `empty_history` without calling AI. Missing A service/transport failure returns `503`; malformed output returns `502`. A changed context after generation adds a visible earlier-snapshot notice. Questions/answers are not persisted or ingested as source history.

C returns unknown values as `null`, including unknown manifest/counts, and includes explicit notices. `coverage_version` changes with the detection/import/completion/review projection. The current pending-review count is global across stored candidates, including old configurations; it is not restricted to the latest manifest. The UI displays observation time; a recorded revision does not establish live deployment state. Source/group time is not a verified decision date.

## Task operations

- `GET /api/v1/tasks?limit=25&cursor=...`: actual bounded state summaries; maximum 100.
- `GET /api/v1/tasks/{id}`: progress, manifest/configuration and up to 25 attempts.
- `GET /api/v1/tasks/{id}/attempts?before_number=...`: older attempts; retain all pages.
- `POST /api/v1/tasks/sync`: configured-source reference plus stable mutation ID. Queued/active returns 202; unchanged/retry-required returns 200.
- `POST /api/v1/tasks/{id}/retry`: expected failed-task version plus stable mutation ID. Wrong state/version returns 409; accepted identified work returns 202.

C owns cursor scope/validation and transactional idempotency. UI unknown-outcome retry preserves the exact request body/ID; it blocks another task mutation until confirmation. Refresh reads state but does not silently retry a write. No browser polling loop is introduced by B.

Worker polling checks the local Git ref, not GitHub. It detects on startup when enabled and waits for explicit retry after failure. Retry must keep the original analysis settings: the current worker reuses frozen keys while using its current provider, so changing context/model requires a new `SOURCE_CONFIG_ID` and recreation of both Web and worker. See [failure/configuration handling](C_RUNTIME.md#context-changes-after-a-failure). Cross-configuration semantic duplicates are preserved for explicit review, not automatically superseded.

See [schemas and regeneration](../contracts/README.md), [runbook](LOCAL_RUN.md) and [joint acceptance sequence](../planning/B_TO_AC_HANDOFF.md).
