# Acceptance plan and evidence

Source: Requirements and Tech Selection sheets of the [engineering package](../PL2_Engineering_Package_v2.1.xlsx). Recorded 2026-10-23. This matrix is a plan, with limited component evidence noted separately. No full PoC requirement is marked passed by this setup.

## Available component evidence

Command: python -B -X utf8 -m unittest discover -s tests -v.
Environment: Windows, Python 3.10.11, Git 2.47.1.windows.2.
Result: seven tests passed after fixing Unicode path parsing. See [tests](../../tests/test_extract_commits.py) and the [session](../memory/sessions/2026-10-23-collaboration-setup.md).

Coverage: root/later commit metadata and changes; rename paths; Unicode paths; binary detection; diff truncation and skip markers; file-lifecycle observations; CLI JSON export outside a disposable source repository. This is partial acquisition evidence, not a pass for FR-01 or the full read-only integration boundary.

### 2026-10-25: evidence and change-set builder (member A, assistant-run)

Command: python3 -B -X utf8 -m unittest discover -s tests -v.
Environment: Linux 6.18.56, Python 3.14.8, Git 2.56.0. Revision: uncommitted working tree on feat/a-evidence-analysis based on 8e3a933.
Result: 18 passed: the original 7 extractor checks plus 11 builder checks. The builder checks cover reference parsing, explicit-reference grouping with a single-commit fallback, an inserted custom strategy, partition validation, binary/truncated/skipped availability, rename locators, deterministic identity and a CLI run. They also include an `input_digest` match against B's synthetic baseline vector.
Limitation: shape conformance is checked by field sets and rules in the tests, not by B's pydantic models. This is partial AC-01/AC-02 component evidence, not a pass. See the [session](../memory/sessions/2026-10-25-a-evidence-units.md).

### 2026-10-25: LLM analysis step with fake providers (member A, assistant-run)

Same command and environment as above, uncommitted working tree on e475cb6. Result: 34 passed (16 new). The new checks cover a zero result, a documented reason quoting verbatim source text, an unknown reason for the add-then-delete binary case, an invented reason, unsupported quotes, broken or malformed output, citations outside the change set, no response or an empty response, provider errors, verification of quotes taken from diffs, a refused changed input, key stability, and the Ollama request shape through a fake transport. Limitation: no real model was called, so the semantic quality of the analysis is untested (AC-03 not run).

### 2026-10-25: Part A in Docker (member A, assistant-run)

Commands: `docker compose -f compose.analysis.yaml --profile test run --rm tests` -> 34 passed in python:3.12-slim with no GPU. Then `--profile nvidia up -d --wait ollama-nvidia`, `run --rm analyzer pull` and `run --rm analyzer run` on git-CI-tutorial-LAIA main @ 0c2d008 -> 15/15 change sets completed in 327 s, with the source unchanged afterwards. Environment: Arch Linux, Docker 29.9.0, Compose 5.6.0, ollama/ollama:0.40.3, qwen3.5:4b-q4_K_M, GTX 1650 Max-Q. Limitation: one run on one machine; cpu/amd profiles and Windows/macOS not run; analysis quality not evaluated (1 candidate from 15 units, see A-OF-07). See the [session](../memory/sessions/2026-10-25-a-docker.md).

### 2026-10-25: ground-truth scorer (member A, assistant-run)

Command: python3 -B -X utf8 -m unittest discover -s tests -v on the host (as above), working tree on 31a07a3. Result: 43 passed (9 new). They cover found/missed/wrong counts and ratios, a decision spread over two change sets (partial), duplicates, invented and missed reasons, failed units, ignored examples, refused ground truth and the CLI. Limitation: the scorer is an evaluation aid. There is no ground truth yet, so AC-03 has not been run. See the [session](../memory/sessions/2026-10-25-a-scoring.md).

## Requirement-linked acceptance

| ID | Requirement | Planned check and expected evidence | Current status |
| --- | --- | --- | --- |
| AC-01 | FR-01 | Import commits/diffs, selected versioned documents and an optional supplied discussion export; retain content/revisions/URLs or IDs and report missing material | Partial helper coverage; full check not run |
| AC-02 | FR-02 | Shared explicit PR/issue references form a change set; an unlinked commit forms its own; retain source membership without assuming one decision | Component checks passed on synthetic fixtures (2026-10-25); demonstration repo has no explicit references; full check not run |
| AC-03 | FR-03 | Formatting-only input yields zero candidates; documented reasons cite evidence; removing reason evidence yields Unknown | Not run |
| AC-04 | FR-04 | Edit title/description/reason; approve one and reject another; only approved history appears in queries | Not run |
| AC-05 | FR-05 | Inspect original evidence/proposal alongside later human edits, status and review time; human additions retain their origin | Not run |
| AC-06 | FR-06 | Ask one question; cite exact approved record/source revisions and coverage; flag newer detected/imported work awaiting analysis/review | Not run |
| AC-07 | FR-07 | Sort approved records by earliest linked commit time, display review time separately, open evidence, and preserve records on later import | Not run |
| AC-08 | FR-08 | New branch changes queue once without manual sync; unchanged source queues nothing; completed zero-candidate results remain valid | Not run |
| AC-09 | FR-09 | Trigger sync, observe Queued/Running/Completed/Failed, inspect an error and retry a failed task | Not run |
| AC-10 | FR-10 | Multi-repository correlation | Not Now; excluded from PoC |
| AC-11 | NFR-01 | Restart application and worker; evidence, decisions, review data and task records retain content and status | Not run |
| AC-12 | NFR-02 | Repeat unchanged source/configuration; reuse completed analysis and retain unique counts and approved edits | Not run |
| AC-13 | NFR-03 | Simulate failure and worker interruption; startup marks leftover Running tasks Failed with an interruption error; manual retry creates no duplicate decisions | Not run |
| AC-14 | NFR-04 | Disable AI; browsing/review of stored material works; AI-dependent actions expose service unavailability | Not run |
| AC-15 | NFR-05 | Trace a candidate to repository, branch, analysed revision, analysis time and model/prompt configuration version | Not run |
| AC-16 | NFR-06 | Run the same package under two supported configurations without source edits | Not run |
| AC-17 | NFR-07 | Another member starts Web/API, one worker and database, then demonstrates import, review, timeline, chat and update detection | Not run |
| AC-18 | C-01 | Record the selected small repository/branch and snapshot; import available branch history without adding arbitrary-scale/range requirements | Not run |
| AC-19 | C-02 | Compare source files/refs before and after import/analysis/review; verify read-only source access and internal-only review changes | Full integration not run |

The timeline's source time and review time are not verified historical decision dates. A cited historical record does not establish the latest code or deployment state.

## Planned delivery gates

| Stage | Evidence required | Current state |
| --- | --- | --- |
| Task PR into develop | Applicable extractor/application checks, source/doc consistency, another member's review | Policy documented; GitHub enforcement and CI not configured here |
| Integrated PoC | End-to-end acceptance on a named source snapshot, recorded configuration and known limitations | Not implemented |
| Release PR from develop to main | Reviewed source revision, passed applicable checks, documented release/startup and recovery procedure | Not established |
| Authorized deployment | Exact deployed revision/artifact identity, healthy startup, restart/persistence evidence and recovery result | Not run |

Choose CI/deployment products only after evaluating the architecture-derived criteria. The existing exploratory Python/Docker files do not require a final stack selection.

## Evidence recording

For each executed check record the AC ID, tester/assistant, recorded time, source and application revisions (or identified working-tree state), configuration, environment, input, command/procedure, expected/actual result, raw evidence location and limitation.

Use Not run, Failed, Passed or Blocked with evidence. Record limited component coverage explicitly. Keep secrets and sensitive source content out of published evidence. Correct a result by appending a new observation, preserving the earlier failure and its fix.
