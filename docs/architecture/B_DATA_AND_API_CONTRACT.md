# B data and API contract

Status: Proposed shared contract v0.1, originally recorded 2026-10-23, Europe/London; implemented-boundary notes reviewed 2026-10-29 against `8cde777`. This elaborates the [B delivery outline](../planning/B_DESIGN_OUTLINE.md) and the [team plan](../planning/PLANO_TRABALHO_EQUIPA_PT.md). Section 9 distinguishes the now-integrated A/C code from this proposed contract. Technical adoption of keys/ports does not establish formal acceptance of every shared lifecycle/coverage choice. Declared local identity is implemented; authenticated deployment is not.

Authority: requirement/responsibility/technology IDs come from the unchanged [engineering package](../PL2_Engineering_Package_v2.1.xlsx). Preserve the [architecture invariants](ARCHITECTURE.md) and [acceptance boundaries](../validation/ACCEPTANCE.md). Product choices and workbook drawing registration remain open.

## 1. Conventions and ownership

- IDs are stable opaque strings. Git revisions are full object IDs; examples below use fabricated full-length values and are not real source revisions. A local filesystem path is not the repository's durable identity.
- Envelope version `contract_version` is `0.1`. This differs from the database migration version, analysis configuration version and candidate concurrency version.
- Unknown scalar values use `null` plus an explicit status when necessary; an empty array means a known empty collection. Missing required fields are validation errors. In particular, missing `candidates` is not equivalent to a successful empty array.
- Service-generated recording, analysis and review times use ISO 8601 with an explicit offset, proposed as UTC. Preserve original source timestamp/offset separately; do not replace unknown source time with import or review time. Project session recording still follows Europe/London.
- Immutable means never overwritten through application operations. Corrections create a new source/run/event with a relation to the earlier record. Schema migrations preserve content, IDs and provenance.
- A owns source meaning, change grouping and original candidate content; C owns task manifests, claims, configuration and attempts; B owns persistent constraints, review and projections. Shared changes require the affected members' review.
- Original content, captured fragments, AI output, human edits and generated answers remain distinct. Generated application output/internal logs are excluded from new source ingestion by default.

## 2. Supporting data view

Proposed supporting VIEW-DATA detail; not yet registered or accepted in the workbook. Logical records and collections do not prescribe physical table counts.

```mermaid
erDiagram
    CHANGE_SET ||--|{ COMMIT_MEMBER : contains
    CHANGE_SET ||--o{ SOURCE_LINK : selects
    EVIDENCE ||--o{ SOURCE_LINK : supplies
    CHANGE_SET ||--o{ ANALYSIS_RUN : analysed_as
    ANALYSIS_RUN ||--o{ CANDIDATE : yields
    CANDIDATE ||--|{ CITATION : cites
    EVIDENCE ||--o{ CITATION : identifies
    CANDIDATE ||--o{ REVIEW : has
    TASK ||--o{ TASK_ATTEMPT : records
    TASK ||--o{ TASK_UNIT : requires
    ANALYSIS_RUN o|--o{ TASK_UNIT : satisfies
    REVISION_COVERAGE ||--o{ TASK : observes
```

Source links, commit members, citations, task units and attempts are supporting membership/history structures. A candidate cites at least one available captured source item; successful runs may have no candidates. Many tasks may reuse the same completed analysis. Review-free candidates are pending.

## 3. Record dictionary

### 3.1. Evidence: A supplies; B persists

| Field | Type / meaning | Constraint |
| --- | --- | --- |
| `id`, `repo_id`, `branch` | Strings identifying source context | Stable; repo/branch match the selected context |
| `kind` | `commit_message`, `diff`, `document`, or `discussion_export` | Imported kind is explicit |
| `revision` | Full source revision, or null for an unversioned external export | Git-derived items require a revision; exports retain their original ID/URL and supplied snapshot |
| `locator` | Source path, original URL/ID, commit ID, fragment/line selector as applicable | Store a structured locator; line numbers refer to that captured revision |
| `content`, `content_digest` | Captured text and digest of exactly the captured bytes; nullable for unavailable content | Never call a truncated-content digest a full-original digest |
| `availability` | `available`, `missing`, `skipped`, `binary`, or `truncated` | Non-available/partial cases include `limitation`; binary metadata does not imply captured text |
| `source_time` | Original source timestamp or null | Separate from storage time |
| `recorded_at`, `synthetic` | Server recording time; labelled fixture flag | Synthetic content never presented as real evidence |

An evidence identity includes source context, exact revision/export snapshot, locator, kind and captured content/availability fingerprint. Equal text from different source locations must not collapse into one source. A missing item is a stored limitation, not a fabricated excerpt. Ingestion truncation/skip rules contribute to analysis configuration/input identity.

### 3.2. ChangeSet: A supplies; B stores; C references

| Field | Type / meaning | Constraint |
| --- | --- | --- |
| `id`, `repo_id`, `branch` | Immutable versioned source unit | Membership changes create a new version/identity |
| `commits` | Nonempty array of full revision and source-time objects | Unique members; unknown times retained |
| `explicit_references` | Captured PR/issue references | A's grouping policy/version is recorded; no inferred semantic grouping |
| `evidence_ids` | Selected immutable source items | Every ID resolves, including limitation records |
| `input_digest` | Fingerprint of exact membership, selected source snapshots and missing/partial markers | No generated answer/proposal is an input |
| `source_time` | Earliest linked commit time, when all linked commit times are known | Otherwise null with `time_status=unknown`; do not label a partial minimum as the verified earliest time |
| `recorded_at`, `synthetic` | Storage provenance | Preserved |

A defines how multiple explicit PR/issue references and later grouping changes are handled before M1. B does not infer groups from filenames or commit type. A unit's identity must not be just its current branch head.

### 3.3. AnalysisRun: A/C supply; B commits

| Field | Type / meaning | Constraint |
| --- | --- | --- |
| `id`, `analysis_key`, `key_algorithm` | Successful result identity and reuse key | Unique completed `analysis_key`; algorithm is versioned |
| `repo_id`, `branch`, `change_set_id`, `input_digest` | Exact immutable input unit | Foreign keys/context/fingerprint agree |
| `analysed_revision` | Full branch snapshot used for this execution | Retained for audit; later task reuse does not rewrite it |
| `analysis_config` | Provider, requested/actual model, prompt version, grouping/analyser version and relevant settings | No credentials; actual model remains unknown if not returned |
| `config_digest`, `contract_version` | Versioned analysis identity | Input/config changes create a new key |
| `analysed_at`, `completed_at` | Analysis time and durable completion time | Distinct from source time |
| `completion_status`, `candidate_count` | `completed`; integer >= 0 | Run and all its candidates are persisted atomically; count matches rows |
| `origin_attempt_id`, `synthetic` | Original task attempt and fixture provenance | Reuse adds a task-unit reference, not another originating run |

This is a completed unit result. Failure/interruption belongs to task attempts; it does not create a successful AnalysisRun. AI transport errors, invalid output or a missing result cannot be silently converted to `candidate_count=0`.

### 3.4. Candidate: A proposes; B stores/presents

| Field | Type / meaning | Constraint |
| --- | --- | --- |
| `id`, `analysis_run_id`, `change_set_id`, `proposal_index` | Stable identity within an immutable successful result | Unique run/index; retry reuses original IDs |
| `original_proposal` | Immutable title, description, reason and citations proposed by AI | Store validated representation plus original returned content separately where available |
| `original_ai_output` | Exact returned content or an immutable reference to it | Unavailable original output is explicit; human edits never populate this field |
| `review_state` | `pending`, `approved`, or `rejected` | Initial state pending; only review operation changes it |
| `version` | Positive integer concurrency version, initially 1 | Every successful review mutation increments exactly once |
| `latest_review_id`, `current_content` | Projection of latest review or original proposal | Must agree with append-only events; not a second independent editable history |
| `recorded_at`, `synthetic` | Storage/fixture provenance | Preserved |

Content shape: nonblank `title` and `description`; `reason` has `text`, `status`, and `evidence_ids`; proposal-level `evidence_ids` is nonempty. Original reason status is `documented` or `unknown`. Documented reasons require nonblank text and cited captured evidence; unknown reasons have null text. Citations identify exact Evidence records, not a moving URL alone. Truncated evidence remains labelled partial.

After a reviewer changes reason text, the server uses `reviewer_supplied` for nonblank text, or `unknown` for null/blank text. Optional source references remain contextual citations, never proof that the new wording was original historical evidence. A human explanation cannot acquire `documented` status simply through approval.

### 3.5. Review: B owns append-only events

| Field | Type / meaning | Constraint |
| --- | --- | --- |
| `id`, `candidate_id`, `mutation_id` | Event and request identity | Unique candidate/mutation; store request fingerprint and original receipt |
| `action` | `save`, `approve`, or `reject` | Allowed only from pending in M1 |
| `expected_version`, `resulting_version` | Optimistic concurrency | Expected equals current; result equals expected + 1 |
| `content_snapshot`, `changed_fields` | Full human-reviewed content and server-derived change information | Original proposal never overwritten |
| `field_origins` | Original-AI or human origin per editable field | Once human-edited, its human provenance remains even if text later equals the original |
| `reviewer_id`, `identity_assurance` | Server-resolved actor; `authenticated` or `declared_demo` | Browser display name alone is not authenticated identity |
| `reviewed_at`, `resulting_state` | Server timestamp and state after the event | Append-only; rejection content retained for audit |

Before runtime, B/C choose the actual identity mechanism and exposure boundary. A controlled demo may explicitly use declared identities, labelled unverified; a public/multi-user deployment requires an agreed authentication/authorization mechanism. No login product or anonymous approval path is selected by this document.

### 3.6. Task and attempt collections: C owns lifecycle; B persists

| Field | Type / meaning | Constraint |
| --- | --- | --- |
| `id`, `kind`, `repo_id`, `branch`, `target_revision` | Sync/import/analysis task and frozen source target | Follow C's agreed task types; not the moving branch name alone |
| `config_digest`, `configuration_reference`, `enqueue_key` | Frozen configuration reference and source-snapshot work identity | No credentials; C enforces one logical task for the same scheduled source/configuration work |
| `manifest_id`, `manifest_version`, `required_units` | Frozen required input units and keys, including completed-run references | Null while acquisition/planning is incomplete, not an empty list; freeze before unit execution; later input changes create a new task |
| `state`, `version` | `Queued`, `Running`, `Completed`, `Failed`; concurrency counter | All transitions go through C's service and B's validated storage operations |
| `attempts` | Append-only attempt IDs/numbers, start/end times, errors and completed/reused unit receipts | New execution attempt on retry; earlier failure history remains |
| `active_attempt_id` | Current claim/fencing identity | Old attempt cannot commit after interruption/retry |
| `unit_results` | Required unit -> completed AnalysisRun mapping | Only recorded atomically with completed result/reuse |
| `queued_at`, `started_at`, `finished_at`, `error` | Operational times and current error summary | Past attempt errors remain accessible; no secret values |

State proposal: `Queued -> Running -> Completed` or `Failed`; manual retry is `Failed -> Queued` and a new attempt is created on the next claim. On startup, C marks leftover Running tasks Failed with an interruption error before claiming work. Acquisition/planning is a stage within Running, not an extra task state. No automatic failed-task retry is added.

A task whose valid frozen manifest has zero required analysis units can complete with an explicit no-work result; a task whose input is unknown/missing has not proved there is no work. Polling unchanged input queues nothing; a manual sync may explicitly return unchanged without a new task.

### 3.7. RevisionCoverage: C supplies observations; B projects

| Field | Type / meaning | Constraint |
| --- | --- | --- |
| `repo_id`, `branch`, `coverage_version`, `observed_at` | Snapshot identity and source observation time | Not proof of source state after that observation; version advances when detection/import/completion/review changes the projection |
| `detected_revision`, `imported_revision` | Full most recently observed/imported snapshot or null | Import may retain missing-source limitations |
| `analysis_coverage_revision`, `manifest_id`, `config_digest` | Snapshot whose complete required-unit manifest is satisfied | Null/older if only some units completed; reused runs still count for matching unit keys |
| `pending_analysis_count`, `failed_unit_count`, `pending_review_count` | Consistent counts scoped to named snapshot/manifest, or null if unknown | Do not turn unknown manifests into zero outstanding work |
| `source_limitations`, `notices` | Missing/truncated source, newer update, incomplete analysis/review, unavailable observation | Clearly distinct from whether any history is approved |

Older approved records remain queryable across later imports/configurations. A fully analysed snapshot may still have pending review; a snapshot with zero candidates may be fully analysed without pending review. Rejected candidates count as reviewed, not approved. For the current snapshot, review counts concern candidates in its required result set; the global review inbox may additionally include older pending proposals and labels their source/run.

If the branch is rewritten or grouping/input coverage cannot be compared, preserve old history and show `coverage_unknown`/`source_history_changed`. A/C define the new manifest; B must not infer continuous coverage from timestamps or lexical revision order.

## 4. Identity, reuse and immutability

Proposed analysis key material:

```text
analysis_key = digest(key_algorithm, contract_version, repo_id, branch,
                      input_digest, analysis_config_digest)
```

The input digest covers the immutable unit membership, selected source identities/content and missing/partial flags. The configuration digest covers requested model/version, prompt, grouping/analyser version, selection/truncation rules and generation settings affecting the result. The actual model returned by the provider is audit metadata, not a value used to retroactively change the precomputed key. Provider/model drift requiring new analysis needs an explicit configuration-version change. Exclude task IDs, attempt IDs, analysis/review times and a later enclosing branch head. A head advancing with unchanged unit content therefore reuses the unit's original result; its new task stores the new target revision plus the reused run ID.

For v0.1, propose SHA-256 over canonical UTF-8 key material: keys sorted by ordinal name, declared set arrays deduplicated/sorted, ordered arrays kept in order, scalars represented consistently, and no locale/timezone-dependent formatting. Represent numeric configuration parameters as agreed normalized decimal strings in key material to avoid cross-language floating serialization differences. This does not alter captured source bytes. A/C must supply identical canonical-byte/digest test vectors before implementation; the algorithm name versions these rules.

Same key means reuse of the first completed result, even if a repeated nondeterministic AI call would propose different text. Different source/configuration means a new run and pending candidates. It does not automatically supersede, duplicate by semantic inference, or overwrite earlier approved decisions. Cross-run reconciliation/amendments are a later explicit review design.

Database constraints must enforce unique completed keys, immutable references and version updates in addition to application checks. The exact database, lock/isolation mechanism and migration tool remain unselected.

## 5. Transaction protocols

### 5.1. Complete an analysis unit

```mermaid
sequenceDiagram
    participant C as C worker
    participant A as A analyser
    participant B as B storage service
    participant DB as Database
    C->>A: Frozen input unit and versioned configuration
    A-->>C: Valid result with zero or more candidates
    C->>B: CompleteUnit(task, attempt, unit, key, result, request ID)
    B->>DB: Begin transaction; check task/attempt and manifest
    B->>DB: Reuse completed key or insert immutable run and candidates
    B->>DB: Persist unit completion and request receipt
    B->>DB: If every required unit is done, complete task
    B->>DB: Commit all writes or roll them all back
    B-->>C: Saved/reused result IDs and committed task version
```

Protocol:

1. Check the completion request ID/fingerprint. A committed identical request returns its stored receipt even if its earlier response was lost. Same request ID with different payload is a conflict.
2. In a transaction, validate the active Running attempt/fence, expected task version, frozen manifest membership and source/configuration identity. Reject a stale attempt before any new write.
3. Resolve an existing completed analysis key. If found, reuse its immutable run/candidates and preserve reviews. Validate that stored key material agrees; do not overwrite the result with a second AI proposal.
4. For a new result, validate every source/candidate reference and the explicit candidates array. Insert referenced immutable records as needed, the successful run and zero-or-more candidates. Existing IDs with different content are a conflict.
5. Save the run's completion marker, task-unit mapping and idempotency receipt together. Update task and relevant coverage versions. If all required acquisition/analysis work in the frozen manifest is satisfied, save Task Completed in this same transaction; otherwise retain Running. Capture missing-source warnings separately from completion.
6. Commit, then acknowledge. C must not mark a task completed independently in a finally/cleanup path.

Per-unit completion is durable. If unit 2 fails after unit 1 committed, task becomes Failed with unit 1 retained. A new attempt skips/reuses unit 1 and retries unfinished work. A transaction error rolls back the current unit, not earlier committed units. If the database cannot record failure immediately, C retries status recording/reconciles at startup; a later observer must not be told the task completed.

External Git/AI calls occur outside database write transactions. Review and task writers must still coordinate safely through storage constraints despite the single-worker limit.

### 5.2. Review a candidate

1. Resolve the server-side actor and validate the mutation ID/payload fingerprint, scoped to that actor and operation. Identical completed mutation returns the saved receipt; changed payload or actor under the same candidate/mutation ID conflicts.
2. In a transaction, require candidate state pending and `expected_version == current version`.
3. Validate submitted fields/citations; derive human field origins and reason status server-side. Allow an explicit unknown reason; do not require a fabricated rationale to approve.
4. Append Review with a complete content snapshot, actor/time, action and resulting state/version; update the candidate projection/version and relevant coverage version atomically. Store the idempotency receipt with the event.
5. Commit before returning. On conflict, write nothing and return the latest version metadata. The client preserves its unsaved input for comparison.

| Current state | Action | Result | Published to history? |
| --- | --- | --- | --- |
| pending | save | pending; version + 1 | No |
| pending | approve | approved; version + 1 | Yes, exact resulting version |
| pending | reject | rejected; version + 1 | No |
| approved/rejected | new save/approve/reject | Conflict in M1 | Existing result unchanged |
| any | exact retry of committed mutation ID | Original receipt; no new event/version | Existing result unchanged |

Terminal reopening, revocation and merging separate candidates are outside the proposed M1 workflow; do not add hidden transitions. Revisit with preserved prior approved versions if later required.

### 5.3. Queue work and request retry

C resolves the configured source and freezes its observed target revision and configuration reference. An enqueue key identifies the repo/branch, target revision, selected external-export snapshot digest (including missing markers), configuration digest and selection version, separately from per-unit analysis keys. An explicitly supplied changed discussion export can therefore create new work even when Git HEAD is unchanged; no live discussion connector is implied. In one storage transaction, resolve an existing task for that enqueue key or insert a new Queued task and record the detection/request receipt. Polling repeated unchanged input creates no new work. A source lookup failure is an explicit observation error, not an unchanged result.

For manual sync, return `queued`, `already_active`, `unchanged`, or `retry_required` with the existing task ID when applicable. Existing Failed work is not silently rerun by polling/sync; the user invokes retry. Configuration or source changes create different work and do not reset an older approved result.

Retry checks the request ID, current Failed state and expected task version in a transaction, records the request receipt and requeues the same task. A new attempt/fence is created on claim; earlier errors and successful unit mappings remain. Repeating the same retry request returns its original receipt rather than creating another attempt. C and B agree the exact enqueue-key canonicalization with the analysis-key vectors before implementation.

## 6. Logical operations and proposed HTTP mapping

Worker/storage operations are in-process/shared-code contracts, not unauthenticated public import endpoints. API paths are reviewable proposals; they do not select a Web framework.

| Logical operation | Input / result | Lead / placement |
| --- | --- | --- |
| `PersistEvidence` | Immutable selected items and limitations -> IDs or explicit validation/conflict | A supplies; B storage; C acquisition flow |
| `CompleteUnit` | Task/attempt/version, manifest unit, input/key/config/result, request ID -> saved/reused run and task version | B transaction; C invokes with A result |
| `ReviewCandidate` | ID, expected version, mutation ID, action/content -> review and projection | B Web/API/storage |
| `ReadApprovedHistory` | Source scope/query -> frozen approved record versions, source refs, coverage snapshot | B storage; A relevance/retrieval consumes |
| `RequestSync` / `RetryFailedTask` | Request ID/config or failed task/version -> identified task or no-change result | C service; B Web/API |
| `AnswerQuestion` | Question plus frozen approved context and coverage -> answer/citations/notices | A logic; B Web/API validates/presents |

| HTTP proposal | Request / response | Owner and failure rule |
| --- | --- | --- |
| `GET /api/v1/candidates` | State filter, bounded pagination -> items and next cursor | B; includes pending/rejected for review |
| `GET /api/v1/candidates/{id}` | -> current version/content, immutable proposal, review events and run/source references | B; not-found is explicit |
| `GET /api/v1/evidence/{id}` | -> captured content, exact locator/revision and limitations | B; stored ID resolution, never arbitrary path reading |
| `POST /api/v1/candidates/{id}/reviews` | Expected version, mutation ID, action, content -> committed review/projection | B; state/version/mutation conflict -> 409 |
| `GET /api/v1/history` | Bounded query -> approved record versions only | B; shared approved filter with A/timeline |
| `GET /api/v1/timeline` | -> approved source-time entries, separate review time and coverage | B; known times ascending, undated last, candidate ID as tie-breaker |
| `GET /api/v1/timeline/graph` | Optional `limit` (default 100, maximum 200) -> approved records in timeline order with their evidence files, shared-file links, common files and notices | B; same order and approved filter as the timeline; out-of-range limit -> 400; `truncated` when more approved records exist ([6.2](#62-timeline-graph)) |
| `GET /api/v1/tasks` and `GET /api/v1/tasks/{id}` | -> actual task states, attempts, unit progress and errors | C lifecycle; B API/rendering |
| `POST /api/v1/tasks/sync` | Request ID and agreed configured-source reference -> queued/active/unchanged/retry-required outcome | C; 202 for queued/active task, 200 unchanged/retry-required; no arbitrary source-range product feature |
| `POST /api/v1/tasks/{id}/retry` | Expected task version and request ID -> requeued failed task | C; wrong state/version -> 409; retain prior attempts |
| `GET /api/v1/coverage` | -> named source/config/manifest coverage snapshot | B/C; incomplete/unknown distinctly represented |
| `POST /api/v1/questions` | One nonblank question -> answer, exact citations, context and notices | A logic/B API; unavailable AI -> 503; no approved context -> explicit empty-history result without AI |

Proposed collection pagination: default 25, maximum 100, opaque cursor with stable ordering. Task/detail histories also need bounded pages or summaries with separately paged events; never silently omit history. Revalidate cursor scope; expiry/incompatible filters return an explicit validation error. Pagination limits are implementation defaults, not course capacity requirements.

Response convention: success contains `data` and `meta` with `contract_version`, request correlation and applicable coverage; paged results also contain `next_cursor`. Errors contain `error.code`, a user-readable message, safe details and a correlation ID. Empty history is a successful empty result; storage failure is an error.

Proposed error mapping: 400 invalid fields/cursor, 401/403 when the agreed identity/access mode requires them, 404 absent record, 409 state/version/identity-content conflict, 503 AI or storage dependency unavailable, and 500 unexpected internal failure. Do not retry non-idempotent writes blindly; retain the same mutation/request ID when confirming the same uncertain outcome.

### 6.1. Questions and snapshot consistency

B obtains approved records with exact candidate/review versions and coverage from one consistent database snapshot, then releases the database transaction before calling A/AI. A retrieves only from that supplied approved scope. Each returned citation identifies `candidate_id`, `candidate_version`, `review_id`, `evidence_id`, and its exact source revision/export snapshot.

B validates citation membership/version; A remains responsible for whether the evidence supports the wording. A valid record ID alone does not prove semantic support. Unknown/rejected/pending citations cause an explicit invalid-answer result rather than being shown as approved evidence. An answer without usable support says insufficient approved evidence.

Display the context's observation time and full coverage even if some information is unavailable. If coverage changes during generation, include a context-changed notice instead of silently presenting it as current. No conversation memory, vector database, persisted answer history or additional queue is required by this proposal.

### 6.2. Timeline graph

Added 2026-12-11 on the task branch `feat/timeline-graph` (proposed design; team acceptance pending). The graph is a projection of the same approved records as the timeline; it stores nothing new.

- **Nodes.** Each approved record carries the timeline fields (source time, review time, `time_basis`, reason status), its `change_set_id`, `commit_count` and `files`: the repository paths named by the `diff` and `document` evidence of its change set, including a rename's `old_path`. Commit messages and discussion exports name no file. A path is listed whatever the evidence's availability, because the locator is known even when content was skipped or truncated.
- **Links.** Two records are linked when their files share at least one path that is not a common file, or when they come from the same change set (`same_change_set`). `shared_files` lists the shared paths. A link records that the evidence names the same file; it does not establish that one decision caused, refined or replaced the other, and the response's `link_notice` says so.
- **Common files.** A path named by at least `max(3, ceil(0.8 * n))` of the `n` returned records is listed in `common_files` with its count and is not used for links. Without this rule, files that every change updates (in this repository README.md and the memory files) would link every pair of records.
- **Bounds.** Records come in timeline order up to `limit`; `approved_total` and `truncated` report what was left out. There is no cursor, because links need the whole returned set.

The Web view lays the records out at equal spacing within a day, marks the days between dated groups, puts undated records after a separator and groups files by their first two directory levels (at most 12 rows, the rest folded into "Other folders"). Equal spacing is deliberate: source time is not a verified decision date, so exact intervals would suggest precision the data does not have.

## 7. Labelled synthetic contract examples

All examples are design fixtures, not real decisions, IDs, users, timestamps, source revisions or executed API calls. Omitted transport metadata below is described in section 6. They are illustrative fragments, not a complete ingestion package.

### 7.1. Original proposal with an unknown reason

```json
{
  "synthetic": true,
  "id": "demo-candidate-01",
  "analysis_run_id": "demo-run-01",
  "change_set_id": "demo-change-set-01",
  "proposal_index": 0,
  "original_proposal": {
    "title": "Move import execution into a worker",
    "description": "The captured change introduces a separate import entry point.",
    "reason": {"text": null, "status": "unknown", "evidence_ids": []},
    "evidence_ids": ["demo-evidence-01"]
  },
  "review_state": "pending",
  "version": 1,
  "latest_review_id": null
}
```

The referenced synthetic evidence/run/change-set records must exist in a full fixture. The observed code change is not evidence of its historical motive.

### 7.2. Explicit approval containing a human explanation

```json
{
  "expected_version": 1,
  "mutation_id": "demo-review-request-01",
  "action": "approve",
  "content": {
    "title": "Move import execution into a worker",
    "description": "The captured change introduces a separate import entry point.",
    "reason": {"text": "I consider this useful for keeping the interface responsive.", "evidence_ids": []},
    "evidence_ids": ["demo-evidence-01"]
  }
}
```

The server resolves the demo reviewer and records identity assurance; it sets reason status `reviewer_supplied`, derives field origins and returns approved candidate version 2 plus the new review ID. The original reason stays unknown. A later request using version 1 with a different mutation ID conflicts; an exact retry of this request returns the original receipt.

### 7.3. Successful zero-candidate analysis

```json
{
  "contract_version": "0.1",
  "synthetic": true,
  "request_id": "demo-completion-request-02",
  "task_id": "demo-task-01",
  "attempt_id": "demo-attempt-01",
  "expected_task_version": 3,
  "manifest_id": "demo-manifest-01",
  "unit_id": "demo-change-set-02",
  "analysis_key": "demo-derived-key-02",
  "input_digest": "demo-derived-input-digest-02",
  "config_digest": "demo-derived-config-digest-01",
  "analysed_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "candidates": []
}
```

Keys/digests here are labelled placeholders, not valid digest test vectors. The other source/config/time fields come from the frozen manifest and versioned analysis context; mismatches are errors. Commit a completed run with count 0 and the unit completion mapping. Complete the enclosing task only if its remaining required work is satisfied. Repeating the key does not re-run AI or turn the empty result into a failure.

### 7.4. Stale review error

```json
{
  "error": {
    "code": "candidate_version_conflict",
    "message": "The candidate changed. Reload and compare before submitting.",
    "details": {"candidate_id": "demo-candidate-01", "expected_version": 1, "current_version": 2},
    "correlation_id": "demo-request-03"
  }
}
```

## 8. Contract review checklist

- A: provide acquisition-to-domain mapping, actual and synthetic input examples, original AI output representation, citation selectors, grouping/multi-reference rule and model/prompt/config identity.
- B: confirm candidate/projection approach, review transitions, field-origin rules, validation/error contract, consistent approved-history queries and migration requirements.
- C: confirm source identity, import/analysis manifest planning, canonical key vectors, task/attempt fencing, reuse, retry receipts, coverage observations and storage/startup integration.
- B/C: choose reviewer identity/access/exposure and the actual transaction/isolation mechanism before runtime; run conflict/rollback/restart checks after implementation.
- All: agree v0.1 or record revisions; select actual demonstration source, stage, deadlines and products at the appropriate course phase. Update workbook drawing links only in an authorized workbook-edit task.

Acceptance of the outline by the requester is not acceptance of all these design choices by A/C. Component and later integrated execution evidence have separate scopes in the [acceptance plan](../validation/ACCEPTANCE.md); the implemented runtime is described below.

## 9. Implemented subset and adapter boundary

Integrated `develop` at `8cde777` contains B's Evidence/ChangeSet/AnalysisRun/Candidate/Review storage, source citations, version-checked review, approved-only history/timeline, question Web/API with validated answer references and task/coverage ports. C's `task_runtime.__main__.build_app()` injects the real task/coverage service; its worker calls A and stores completed results in B. See [ADR-0002](../decisions/ADR-0002-b-review-implementation.md), the [integration guide](../runbooks/B_INTEGRATION.md) and [generated schemas/fixtures](../contracts/README.md). B schema version is 2, with a preserving v1 migration and B-only logical backup. C separately initializes runtime schema version 1. Raw originals and human snapshots remain separate; this integrated branch is not a stable `main` release or formal design acceptance.

Candidate/timeline/task collections use default 25/maximum 100 pagination. Reviews use ten-event pages and `before_version`; task attempts use up to 25 and `before_number`. C implements task/attempt/unit/mutation/observation tables, frozen manifests, fencing, recovery and atomic progress/result writes through `Store.store_analysis(data, session=session)`. A emits `b-canonical-json-v1` and C computes the same key before model execution; `synthetic-demo-v1` remains a separate demo label. A changed model/context produces new keys. The current Retry path reuses frozen old keys with the current provider, so changed settings require a new configuration reference, not Retry under the old reference; see [runtime limits](../runbooks/C_RUNTIME.md#context-changes-after-a-failure).

Historical B checks passed on native PostgreSQL 17.10 and SQLite, including migration, recovery, concurrent reviews/analysis and repeatable-read context/coverage. Its Docker harness also passed with PostgreSQL 17.11/Linux Python 3.12.15. C's separate scripted runtime checks and the later real NVIDIA/Qwen run on this project's `8cde777` snapshot extend execution coverage: the real run completed 20/20 units with context 16384. They do not establish complete PoC acceptance or semantic accuracy.

Question context remains bounded to 50 approved records/200,000 characters with explicit omissions; exact citations include content SHA-256. Update, 2026-12-15: a real answer provider is connected when `ANALYZER_PROVIDER=ollama` ([ADR-0008](../decisions/ADR-0008-local-model-checked-answers.md)). C's `coverage(session)` reads the supplied snapshot Session; the implemented `pending_review_count` is global across stored candidates/configurations, rather than the manifest-scoped ideal in the proposed model above. Only standalone B startup lacks both task and answer services; integrated startup connects tasks/coverage. B's archive format still excludes C's tables; `scripts/full_backup.py` saves the whole database (2026-12-16), and cross-configuration/merge-related semantic duplicates need explicit review.
