# ADR-0007: Explicitly selected versioned documents (`SOURCE_DOCUMENTS`)

## Summary, 2026-12-15

- **Decision:** besides commits, the system can import text documents from the repository. A person lists each document by hand.
- **Why:** many reasons are written in documents and not in commits. A fixed list keeps AI-written notes out of the evidence.
- **Cost:** the list needs manual care. When a document changes, similar decisions can be proposed again.
- **Current state:** implemented in `develop` at 878a3a0; tested with the real model on a small sample. Exports of discussions are not supported (FR-01 is partly satisfied). Accepted by the three members on 2026-12-16. The sections below are the original record, with outdated points corrected.

## Record and provenance

- Record status: Accepted on 2026-12-16; Proposed before that.
- Implementation: `pipeline/extract_documents.py` (new), `pipeline/build_units.py`, `pipeline/analyze_units.py`, `task_runtime/config.py`, `task_runtime/pipeline_bridge.py`, `task_runtime/logging_setup.py`, `task_runtime/worker.py`, `task_runtime/service.py`, `review_app/static/app.js`, `compose.poc.yaml`, `.env.example`, `k8s/config.env`, and `tests/test_documents.py` (new). Recorded on branch `feat/document-import` before its commit; merged into `develop` on 2026-12-15 (PR #13).
- Verification: commit-unit regression check on `demo-source` (`8d9520a`), 18 new unit/end-to-end tests (`tests/test_documents.py`), full suite on SQLite (161 run, 157 passed, 4 skipped) and disposable PostgreSQL 17.10 (161/161 passed), 57/57 standard-library-only pipeline tests, `node --check review_app/static/app.js`, and one Docker Compose + Ollama (`qwen3.5:4b-q4_K_M`, `num_ctx=16384`) real-model check on a disposable 3-commit fixture repository (`iacd-docs`).
- Recorded at: 2026-12-15, Europe/London.
- Decision occurred at: 2026-12-15.
- Proposed by: requester (identity unconfirmed in chat), with an AI assistant (Antigravity) implementing and verifying.
- Accepted by and when: Bruno Su Du, Amine Khalfallah and David Fernandes, 2026-12-16. Evidence: Bruno Su Du reported the agreement of all three members in chat; there is no separate written confirmation from each member ([session](../memory/sessions/2026-12-17-decision-acceptance.md)).
- Original sources: `docs/PL2_Engineering_Package_v2.1.xlsx` (FR-01, AC-01, C-02, NFR-02, NFR-05, NFR-06); `AGENTS.md` and `docs/MEMORY_RULES.md`; existing `review_app/contracts.py` (`EvidenceInput.kind` already permits `"document"`), `review_app/projections.py` (timeline graph already reads `locator.path` for `"document"`), `pipeline/answer_questions.py` (`EVIDENCE_CHARS = 1200`), and `task_runtime/` at `ba95d31`.
- Later additions: None.
- Builds on: [ADR-0001](ADR-0001-web-worker-separation.md), [ADR-0002](ADR-0002-b-review-implementation.md), [ADR-0003](ADR-0003-c-task-execution.md), and [ADR-0005](ADR-0005-task-diagnostic-logs.md).

## Context and traceability

Previously, the pipeline acquired evidence only from Git commits (commit messages and per-file diffs). Authored project documents such as Architecture Decision Records (ADRs) committed inside the repository were analysed only indirectly through diffs when they were added or edited, rather than as complete versioned documents with line-level provenance.

- Requirements and constraints:
  - **FR-01 / AC-01**: import commits/diffs and explicitly selected, versioned documents while preserving source revisions, locators and reporting missing/unreadable material.
  - **C-02**: strictly read-only source access; never mutate the repository and never read uncommitted working-tree files.
  - **NFR-02**: analysis-key reuse; enabling selected documents must not invalidate existing commit-unit keys, unrelated new commits must not force unchanged documents to be re-analysed, and adding one document must not force other documents to be re-analysed.
  - **NFR-05 / NFR-06**: traceable source/configuration provenance; external configuration without source edits, disabled by default.
- Governance boundary (`AGENTS.md` / `MEMORY_RULES.md`): external documents must be chosen explicitly one by one; AI-generated candidates, answers, refreshed memory summaries, templates and internal task logs must not be ingested as fresh evidence by default.
- Compatibility boundary: no database schema change, no new HTTP API endpoints, no contract changes (`EvidenceInput.kind` already accepts `"document"`), and no changes to commit prompts, `PROMPT_VERSION`, `ANALYSER_VERSION`, commit grouping, or commit-unit keys.

## Alternatives

| Option | Benefits | Costs and risks | Evidence |
| --- | --- | --- | --- |
| **Explicit `SOURCE_DOCUMENTS` paths from frozen Git revision + line-number selection with JSON schema `enum` (chosen)** | Satisfies FR-01 / C-02 / NFR-02 with zero schema/API changes; deterministic line citations; fast on local 4B model (2–4.3 s per document in verification); off by default | Requires listing each document explicitly (up to 20); document edits re-analyse the document; does not cover standalone discussion exports or binary formats (PDF/Word) | Unit/PostgreSQL suites, regression check, and `iacd-docs` real-model run ([session](../memory/sessions/2026-12-15-selected-documents.md)) |
| Wildcards or whole-directory import (rejected) | Less manual configuration | Violates `AGENTS.md` explicit-selection rule; risks ingesting templates, session logs and AI-generated outputs back as fresh evidence (circular citations) | Rejected by policy and validated at startup (`*`, `?`, `[` forbidden) |
| Reading selected files from the working tree (rejected) | Avoids Git subprocesses | Violates C-02 / frozen-revision reproducibility; leaks uncommitted edits; breaks deterministic retry from a frozen task manifest | Rejected; `extract_documents.py` reads only from `<target_revision>` |
| Asking the 4B model to copy verbatim reason quotes (rejected) | Reuses commit-style free-text quoting directly | Earlier trials on `qwen3.5:4b-q4_K_M` repeatedly miscopied sentences (failing grounding validation) and missed ADR-0001 completely | Superseded by line-number selection with JSON schema `enum` plus programmatic verification |
| Standalone chat / discussion export import (rejected / out of scope) | Would also cover the discussion-export portion of FR-01 / AC-01 | `ChangeSetInput.commits` requires at least one full Git commit (`min_length=1`), so unversioned standalone exports would require contract and storage changes | Deferred; discussions can be curated into a committed Markdown file and selected via `SOURCE_DOCUMENTS` |

## Decision or proposal

1. **External configuration (`SOURCE_DOCUMENTS`)**:
   - Comma-separated, repository-relative POSIX paths (default empty, feature off). Shared by both `web` and `worker` in `compose.poc.yaml`, `.env.example` and `k8s/config.env`.
   - `RuntimeConfig.documents` strips whitespace, ignores empty items, sorts paths (so reordering never changes `config_digest`), and rejects at startup with `RuntimeError`: absolute paths, drive letters, backslashes, leading `:`, `..`/`.`/empty segments, wildcards (`*`, `?`, `[`), duplicates, and lists exceeding 20 paths.
   - `RuntimeConfig.requested()` includes `"documents"` only when non-empty, preserving exact existing `config_digest` when disabled.
2. **Read-only frozen extraction (`pipeline/extract_documents.py`, stdlib only)**:
   - For each configured path at the frozen `target_revision`, uses at most three Git commands with `-c safe.directory=*`: `ls-tree -z` (verifying regular file mode `100644`/`100755`), `log -1 --format=%H%x1f%aI -- :(literal)<path>` (recording the **last-modifying commit** and author timestamp as `revision` / `source_time` so unrelated commits do not invalidate document keys), and `show <target>:<path>` read as raw bytes and strictly decoded as UTF-8.
   - Non-importable paths do not fail the task; they are recorded in `not_imported` with one of five fixed reasons: `not_found`, `not_a_regular_file`, `not_text` (invalid UTF-8 or NUL byte), `empty` (empty or whitespace-only), or `too_large` (> 60,000 characters, never truncated). Git failures raise `GitError`, wrapped as `SourceError`.
3. **Markdown section chunking and document change sets (`pipeline/build_units.py`)**:
   - Splits at Markdown ATX headings (`#` to `######`), ignoring `#` inside fenced code blocks (```` ``` ```` and `~~~`). Adjacent small sections merge up to 1,200 characters (matching `answer_questions.EVIDENCE_CHARS`); oversized sections split at line boundaries while keeping any single oversized line intact; blank-only chunks merge into an adjacent chunk. Chunks are contiguous and concatenate back to the exact original text.
   - Each chunk becomes a `kind="document"`, `availability="available"` evidence record with `locator = {"commit": rev, "path": path, "heading": heading_or_null, "lines": [start, end]}` (1-based inclusive, JSON lists only) and ID `_with_id("doc", rev, record)`.
   - Each imported document becomes one `selected-document` change set appended after commit units, with `commits: [{"revision": rev, "source_time": source_time}]`, `explicit_references: []`, and `id` derived from `kind: "document"`, `repo_id`, `branch`, `path`, `revision`, `splitter` (name + limits) and `synthetic` (preventing collisions with commit units and avoiding OF-34). Top-level `plan["documents"]` is written only when documents are configured; commit `grouping` and `extraction_settings` remain untouched.
4. **Line-number selection analysis (`pipeline/analyze_units.py`)**:
   - Why line numbers instead of verbatim copying: on `qwen3.5:4b-q4_K_M`, constraining `decision_lines` (1–6 items) and `reason_lines` (0–4 items) with JSON schema `enum` over selectable body line numbers prevents misquoted text while keeping latency low and outputs reproducible.
   - Consecutive chunks are grouped into parts up to 12,000 characters (`step="document_part"`). Only body lines receive `[line_number]` prefixes and enter the schema `enum`; blank lines, headings, fenced code blocks (tracked across chunk boundaries), and table rows (leading `|`, preventing rejected rows in Alternatives tables from being proposed as decisions) are shown unnumbered as context. Parts with no selectable lines skip model calls.
   - Python always re-validates returned line numbers (`invalid_citation` on any invalid, unselectable, boolean or empty `decision_lines`). Duplicate candidates whose `decision_lines` are already covered by an earlier candidate are dropped and logged in `dropped_candidates` inside `original_ai_output`. Reasons with at least one line >= `MIN_QUOTE_CHARS` become `documented` using the verbatim source lines joined by `\n` (longest line as quote); otherwise `unknown`. Every candidate still passes `validate_candidates()`.
   - A single `requested_configuration(provider, units_doc, unit)` helper in `analyze_units.py` is shared with `pipeline_bridge.py`: commit units keep identical fields, while document units use `a-document-prompts-v1`, `a-document-analyser-0.1`, `selected-document` grouping, and the splitter/1,200/12,000 limits (excluding the full document list so adding another document does not invalidate other document keys).
5. **Observability, review UI and scripted demo**:
   - Worker logs `document_imported` (INFO: `document_path`, `document_revision`, `chunk_count`) and `document_not_imported` (WARNING: `document_path`, `reason`) in `task_runtime/logging_setup.py`'s structured fields without logging document content.
   - `RuntimeTaskService.coverage()` appends a notice when the latest frozen plan has `not_imported` entries and handles legacy plans without a `documents` field.
   - `review_app/static/app.js` displays `· lines <start>–<end>` after the path on `document` evidence cards.
   - `ScriptedDemoProvider` handles `document_part` by selecting the first selectable line and returning one clearly labelled synthetic candidate.

## Consequences and limitations

- **Re-analysis on document edits**: modifying a selected document changes its last-modifying commit, unit ID and analysis key. The document is re-analysed and may propose similar candidates again; automatic supersession or semantic deduplication is not implemented.
- **Overlap between commit and document units**: the same project decision may be proposed both by the commit unit that added/edited the document and by the selected-document unit (directly observed for ADR-0003 during verification). Human review resolves duplicates.
- **Grounded citations do not guarantee AI correctness**: verified line numbers and verbatim reason text prove that the cited lines exist at that exact revision, not that the model's judgement about whether a passage is a decision or a valid reason is accurate.
- **Scope limits**: standalone discussion exports, PDF/Word parsing, browser uploads, files over 60,000 characters (`too_large`), and automatic supersession remain unimplemented. Retries always reuse the frozen task plan without re-reading the repository.

## Validation

- Acceptance links: **AC-01 / FR-01** (partial: commits/diffs and selected versioned documents implemented; standalone discussion exports remain unimplemented), **C-02**, **NFR-02**, **NFR-05**, **NFR-06**.
- Regression check (`demo-source` at `8d9520a172f74dc65ee428b5525126633a3b827c`):
  - Without `SOURCE_DOCUMENTS`: 26 commit units, key MD5 `4646fa30f2cfd46518150832fe9321dc`, config digest `7c34387cb3f149645d8ae97da5d409cdcde6a55cf3f5ea75c8955cb04b9be9be` (unchanged).
  - With two ADRs (`ADR-0001-web-worker-separation.md`, `ADR-0003-c-task-execution.md`): first 26 commit units kept identical MD5 `4646fa30f2cfd46518150832fe9321dc`, plus 2 distinct `selected-document` units.
- Automated suites (Windows 11, Python 3.10.11):
  - `tests/test_documents.py`: 18 passed.
  - Full SQLite suite: 161 run, 157 passed, 4 PostgreSQL-only skipped (up from 143 baseline).
  - `scripts/verify_postgres.py` (disposable PostgreSQL 17.10): 161/161 passed.
  - Standard-library-only A pipeline tests (`-S`): 57/57 passed.
  - `node --check review_app/static/app.js`: passed.
- Real-model Docker Compose run (`iacd-docs`, `iacd-runtime:docs-test`, `qwen3.5:4b-q4_K_M`, `num_ctx=16384`, PostgreSQL 17, disposable 3-commit fixture repo):
  - Task 1 completed 5/5 units (3 commits + 2 imported docs); ADR-0003 produced 1 candidate (`Database-backed tasks with one fenced serial worker`) with verbatim documented reason and no rejected alternatives in 4.3 s; `DOCKER_STARTUP_DIAGNOSIS.md` produced 0 candidates in 2.0 s; missing `docs/does-not-exist.md` appeared in coverage notices and `document_not_imported` WARNING without failing the task.
  - Browser check at `http://127.0.0.1:8000` confirmed `docs/decisions/ADR-0003-c-task-execution.md · lines 1–11`..`38–46` and exact revision `58a0bcb...` on Review cards (0 JS errors) and the missing-document notice on Tasks & coverage.
  - Repeat sync (`Task 2`) completed in 3.4 s with 5/5 units reused (`reused=true`, 0 model calls, 2 candidates unchanged). Fixture repository remained unmodified.
