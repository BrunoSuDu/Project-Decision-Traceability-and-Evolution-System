# B implementation handoff to A and C

## Current integration status

Reviewed 2026-10-29 against integrated `develop` at `8cde777`. The original handoff below describes B's 2026-10-23 checkpoint; its references to missing A/C adapters, unpublished work and next deliveries are historical, not the present runtime state.

| Boundary | Present implementation / remaining work |
| --- | --- |
| A analysis into B | C calls A directly and stores validated `AnalysisInput` in B; real NVIDIA/Qwen execution completed 20/20 units with context 16384 on this project's named snapshot |
| Shared identity | A emits `b-canonical-json-v1`; C computes the same key before calling the model |
| C task/worker/coverage | Implemented with frozen manifests, fenced attempts, atomic per-unit storage, polling, recovery and manual retry; C runtime schema v1 is separate from B v2 |
| Web composition and startup | `task_runtime.__main__.build_app()` injects real Tasks/coverage; `compose.poc.yaml` packages Web, worker and PostgreSQL |
| Still unfinished | Real approved-history answering, selected document/discussion import, semantic quality evaluation/improvement, full-system backup and complete PoC acceptance |

Use the [runtime guide](../runbooks/C_RUNTIME.md) for configuration/start/stop, the [integration guide](../runbooks/B_INTEGRATION.md) for current code boundaries, and [acceptance](../validation/ACCEPTANCE.md) for the different verification scopes. Retry must keep the original model/context; changed analysis settings need a new configuration reference. The live Inbox can include old configurations and merge-related duplicates.

## Original 2026-10-23 handoff

Recorded 2026-10-23, Europe/London; publication authorization added at the pre-commit checkpoint. Requester: role B confirmed; personal identity unconfirmed. Implemented by the assistant on `feat/b-review-flow`, based on `8e3a933`. The user has now authorized a Conventional Commit and push to the same-named origin branch; outcomes are pending in this snapshot and will be reported in chat, then backfilled at the next authorized write session. No PR, merge, deployment or message to another member has occurred. This is ready-to-share material, not evidence that A/C reviewed or received it. See the [publication session](../memory/sessions/2026-10-23-b-publication.md).

A local archive at ignored `.local/b-handoff-2026-10-23.zip` records the earlier independent-B checkpoint, with a file-hash/base-revision manifest. It excludes Git metadata, real `.env`, dependencies and runtime data. Later Docker diagnosis/verification and `scripts/verify_review_docker.py` are in the current working tree and are not in that older snapshot. No archive was silently overwritten and no Git revision was published.

## 1. What is ready

| B deliverable | Working behavior | Evidence / boundary |
| --- | --- | --- |
| Stored evidence and analysis | Immutable captured sources, full revisions, configuration/raw output, zero-or-more candidates; same completed key reuses its original result | SQLite and PostgreSQL tests; source acquisition and actual AI remain A's work |
| Human review | View originals/evidence, edit, save, approve/reject, append-only review log, version conflict and idempotent receipts | API and browser checks; identity is explicitly declared local/demo identity |
| Approved history and timeline | Only approved records; chronological source time, undated last, review time separate, pagination and source detail | API/browser checks; source time is not an established historical decision date |
| Question Web/API | Approved snapshot, bounded context, exact citation checks, original/human provenance, empty/unavailable/invalid-answer handling, context-change notice | Synthetic A adapter only; B validates reference membership, A must validate meaning |
| Task Web/API | Four task states, progress/errors/attempt pages, configured sync, failed-task retry and lost-response confirmation | Synthetic C adapter only; ordinary startup clearly reports not connected |
| Coverage Web/API | Unknown values stay unknown; observation/revision/count display; C reads coverage using B's supplied snapshot Session | No real source manifest/detection exists yet |
| Database recovery | Additive v1 -> v2 migration, consistent checksummed logical backup, atomic restore into an empty target, provenance/history validation | Verified on SQLite and actual PostgreSQL 17.10; backup covers the present B schema |
| Docker packaging | Actual project image builds; Web/PostgreSQL start, browser/recovery/recreation persistence pass | Nine synthetic B groups on PostgreSQL 17.11/Linux Python 3.12.15; actual A/C worker integration pending |
| Shared integration material | Typed A/C ports, opt-in canonical key implementation and vectors, complete synthetic analysis, adapter JSON Schema, HTTP OpenAPI, run instructions | Concrete B proposal awaiting A/C review; not silently accepted as the team's final protocol |

The existing extractor remains unchanged. No new source repository was selected or analysed. The engineering workbook, Portuguese team plan, original architecture/ADR-0001 and prior session histories are preserved.

## 2. Exactly what A should deliver next

1. Identify the intended small source repository, branch and exact demonstration snapshot with C. Confirm the configured scope, explicit PR/issue grouping and fallback for unlinked commits. Do not infer a decision from file churn/deletion alone.
2. Review `AnalysisInput` and map real acquisition/grouping/analysis into it. Supply stable source/unit IDs, full revisions, exact locators/captured text, explicit missing/partial markers, commit membership/time, original AI output, prompt/model/configuration provenance and an explicit candidate list. Missing output must be a failure; `[]` is a successful zero result.
3. Supply representative real cases: a documented reason with exact references, an unknown reason, a non-decision/zero result, and unavailable or truncated source material. Keep actual results `synthetic=false`; never relabel the shipped fixtures as real evidence.
4. Review the canonical-key vectors with B/C. Either adopt `b-canonical-json-v1` explicitly or specify the alternative and matching vectors. Source/config changes must change identity; later branch heads, actual-model audit metadata and review/attempt times must not reset an unchanged unit.
5. Implement `AnswerProvider.answer(question, context)`. Use only the supplied approved versions and sources; return supported claims with exact citation tuples, or `insufficient_evidence`. Treat reviewer-supplied reasons as human interpretations. A owns relevance, evidence support, hallucination evaluation, provider configuration and bounded network timeouts.
6. Provide a working adapter factory and configuration instructions with placeholders, then demonstrate one real extraction and one cited real answer. Do not send secrets in Git or handoff material.

Expected handoff artifacts: the adapter code, one real analysis payload suitable for private integration testing, known limitations, the key-vector decision and a concrete verification command. Private source/AI output is not automatically suitable for committing.

## 3. Exactly what C should deliver next

1. Confirm configured source reference, branch, local read-only source location, polling interval, AI/database configuration and one-host startup approach. Ordinary UI sync accepts the selected configuration reference, not an arbitrary repository URL/path.
2. Implement `TaskService` list/detail/attempts/sync/retry and actual persisted Queued/Running/Completed/Failed state. Preserve old attempts/errors, bound every page, return actual task ID/version and retain mutation receipts for uncertain retries.
3. Supply frozen task target/configuration and required-unit manifest. Unknown planning input is `null`, not a proven empty manifest. Freeze membership before executing units; unchanged input does not enqueue duplicate work.
4. Implement one serial worker, active attempt/version/fence validation, startup interruption recovery and manual retry. Polling must not silently retry Failed tasks. A stale attempt must not publish a late result.
5. Use `Store.store_analysis(result, session=session)` inside the same transaction that validates the active attempt, records unit/run reuse and updates task/manifest/coverage state. Any error rolls back that unit transaction. Only mark Completed when every required unit is satisfied. The transaction-composition test uses a synthetic completion table; it is not a real worker test.
6. Implement `coverage(session)` against the supplied Session, including observation time, detected/imported/fully-analysed revisions, frozen manifest/configuration and scoped outstanding counts. Unknown/incomparable history stays unknown; commit IDs must not be sorted to infer chronology/ancestry.
7. Coordinate the task-table migration with B. Current schema v2 is B's data schema; adding C tables requires an explicit reviewed migration and an expanded full-system backup. Do not merely import new ORM tables and stamp the old version as complete.
8. Supply actual worker startup/stop/health and configuration instructions. Extend the verified B Web/PostgreSQL Docker harness to the final runtime package; B's two-service check does not establish the full three-runtime deployment.

Expected handoff artifacts: the actual task/coverage adapter, manifest/attempt storage proposal, startup/recovery commands, configuration example and demonstrations of unchanged sync, failed retry and interrupted-worker recovery.

## 4. What B will do when those arrive

B will map any agreed field changes, add the C schema migration and shared completion/coverage operations, wire the real adapters into `create_app`, verify A's payloads and run the integrated browser/storage tests. B remains responsible for maintaining original evidence/review history through these changes. The independent B portion is prepared; the C domain and real AI cannot truthfully be completed using substitutes.

## 5. Integration order and exit evidence

1. A/B/C review the concrete schemas/vectors, chosen repository/branch, task semantics and identity/exposure. Record who agreed; no agreement is inferred from this handoff.
2. A supplies one real analysis. B imports it through the internal typed adapter and demonstrates evidence -> pending review -> approved history/timeline. Include a successful zero result.
3. C connects the actual worker with shared atomic unit/task completion, then demonstrates failure, restart/fencing and manual retry without losing approvals or duplicating candidates.
4. A connects real question generation. Show exact approved citations, insufficient evidence, AI outage and newer/unknown coverage. Review semantic correctness separately from B's structural checks.
5. C demonstrates polling: unchanged source creates no work; a changed source/configuration creates the correct work and retains older approved history.
6. All verify Web/API + one worker + independent PostgreSQL on the named source snapshot, source read-only before/after, restart persistence and complete-schema backup/restore.
7. Another member reproduces startup and the acceptance walkthrough. Record application revision/configuration/limitations, then use normal teammate review for any authorized PR/integration.

No capacity or deadline was confirmed. No full PoC requirement is declared passed from the synthetic component checks.

## 6. Starting points

- [Integration guide and executable examples](../runbooks/B_INTEGRATION.md)
- [Local demo, tests and backup/restore](../runbooks/LOCAL_RUN.md)
- [Concrete schema and fixtures](../contracts/README.md)
- [Acceptance boundaries](../validation/ACCEPTANCE.md)
- [Implementation session](../memory/sessions/2026-10-23-b-independent-completion.md)
