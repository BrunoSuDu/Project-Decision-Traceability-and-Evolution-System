# Session: 2026-11-13, member A, approved-history answer provider

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-11-13T14:44:39+00:00, Europe/London.
- Occurred at: 2026-11-13 (same session).
- Requester: GitHub CLI login BossCat9099, identified in earlier sessions as member A; the requester's name was not confirmed in chat.
- Contributors / assistant: Claude Code (Opus 5.5) wrote the code, tests and records at the requester's direction.
- User objective and allowed actions: list what remains in A's part (a teammate reported that Questions does not answer), then create a task branch and implement the missing answer provider.
- Explicit exclusions: no commit, push, PR, merge or deployment was requested. The untracked `partA.zip` and `repo.bundle` were left untouched at the requester's direction.
- Original evidence and relevant requirement/decision IDs: FR-06 / AC-06, R-06, work-plan task A-06, NFR-04, NFR-05; B's `AnswerProvider` port in [integrations.py](../../../review_app/integrations.py).

## Baseline

`develop` at 8a31bd1, matching origin/develop after a successful `git pull` ("Already up to date") once the requester replaced an invalid stored HTTPS token with a GitHub CLI login. Untracked: `partA.zip`, `repo.bundle`. New local branch `feat/a-answer-provider` created from 8a31bd1.

Observation at intake: no `AnswerProvider` implementation existed; `task_runtime.build_app` passed `Services(tasks=...)` with no answerer, so `POST /api/v1/questions` returned 503 `answer_service_not_connected` whenever approved history existed.

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| S1 | assistant | Added `pipeline/answer_questions.py`: `HistoryAnswerer` ranks approved entries by shared words, fits them into the context budget with evidence shortened to 1200 characters, labels decisions/evidence D1/E1, asks the model for claims with labels and maps labels back to B's exact citation tuples | Implemented; unsupported claims are dropped, and no supported claim gives `insufficient_evidence` |
| S2 | assistant | `OllamaProvider` gained an optional `system_prompt` argument (default unchanged), so the answerer uses its own system prompt | Implemented; `describe()` is unchanged, so analysis config digests and keys do not change |
| S3 | assistant | `task_runtime/__main__.py`: `make_answerer(config)` connects the answerer when `ANALYZER_PROVIDER=ollama`, reusing model/URL/timeout/num_ctx; the scripted provider gets none | Implemented; scripted demos still report answers as not connected instead of inventing them |
| S4 | assistant | Added `tests/test_answer_questions.py` (9 standard-library tests) and three tests in `tests/test_a_b_contract.py` (answer through B's `answer_question` and SQLite storage; insufficient-evidence path; runtime wiring) | Verified, see below |
| S5 | assistant | Added the new module to the A test selection in `compose.analysis.yaml` and the A runbook; updated README, runbooks, acceptance, state and findings | Completed |

## Decisions and reasoning

Proposed by the assistant and implemented at the requester's direction; not yet reviewed by another member:

- Short labels instead of copying identifiers: a 4B model copying 64-character digests is error-prone, and B rejects any mismatch. Labels are resolved locally to the exact tuple from B's snapshot.
- Drop rather than repair: a claim without a valid label is removed and counted in `limitation`; the answerer never attaches citations the model did not name.
- The prompt labels each reason as documented in the source, unknown, or written by a human reviewer, and calls source times commit times, not verified decision dates.
- Retrieval is word overlap only (no embeddings). Alternative: embedding similarity (see A-OF-05); deferred.
- Answer provenance (model and `a-answer-prompts-v1`) is written into `limitation`, because B's `AnswerOutput` forbids extra fields. A dedicated provenance field would need a B contract change.

## Validation and handoff

- Environment: Linux, Python 3.14.10. Development dependencies were installed into a disposable virtual environment outside the repository from `requirements-dev.txt` with `constraints.txt`.
- `python3 -S -B -X utf8 -m unittest tests.test_extract_commits tests.test_build_units tests.test_analyze_units tests.test_score_analysis tests.test_answer_questions`: 53 passed (44 earlier plus 9 new), site packages disabled.
- `<venv>/bin/python -B -X utf8 -m unittest tests.test_a_b_contract tests.test_answer_questions -v`: 15 passed.
- `<venv>/bin/python -B -X utf8 -m unittest discover -s tests -t .`: 107 run, all passed, 4 PostgreSQL-only skipped; one `ResourceWarning` about an unclosed SQLite connection was printed; its origin was not investigated.
- Not run: a real Ollama model answering questions, the Web UI in a browser, Docker images, PostgreSQL. Answer quality is unmeasured.
- Changed paths: `pipeline/answer_questions.py` (new), `pipeline/analyze_units.py`, `task_runtime/__main__.py`, `tests/test_answer_questions.py` (new), `tests/test_a_b_contract.py`, `compose.analysis.yaml`, `README.md`, `docs/runbooks/A_ANALYSIS_DOCKER.md`, `docs/runbooks/C_RUNTIME.md`, `docs/runbooks/LOCAL_RUN.md`, `docs/validation/ACCEPTANCE.md`, `docs/memory/PROJECT_STATE.md`, `docs/memory/OPEN_FINDINGS.md`, this session.
- Final branch and working tree: `feat/a-answer-provider`, uncommitted changes listed above; `partA.zip` and `repo.bundle` still untracked and untouched.
- Open: real-model run of Questions on approved demonstration decisions (A-OF-10), teammate review, ground truth (A-OF-07a).
- Git/external operations actually performed: `git pull` on develop (no change), `git switch -c feat/a-answer-provider`. No commit, push or PR.

## Addendum, recorded 2026-11-13T20:28:05+00:00 (Europe/London): real-model run and prompt v2

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| S6 | requester | Started `compose.poc.yaml` with `--profile nvidia` and `ANALYZER_PROVIDER=ollama`, source this checkout's `develop` (8a31bd1), context 16384, on a GTX 1650 Max-Q 4 GiB laptop with 15 GiB RAM | Task task-7d34f7c9… froze 22 units |
| S7 | assistant (diagnosis) | Attempt 1 failed at 16:37 UTC: `provider_unavailable: HTTP 500 … unexpected EOF` after 6/22 units | Kernel log: OOM killer killed `llama-server` (about 5.3 GB anon RSS) at 16:37:34; model split 39% CPU / 61% GPU. Hardware/memory limit, not a code fault |
| S8 | requester | Closed unrelated applications and retried with unchanged settings | Attempt 2 completed 22/22 (16:44–19:22 UTC); the 6 earlier units were reused |
| S9 | requester | Reviewed the candidates: approved 25 and rejected 5. The requester described the choice as random, so these approvals are test data, not a content review | Approved records in the local PoC database only |
| S10 | requester | Asked "what was the split of work? how many parts?" in the Web UI (prompt v1) | `insufficient_evidence`. Diagnosis: 16 of 25 decisions in a 36,060-character prompt, the relevant two ranked 10–11, and the 4B model refused although one decision stated "A/B/C work packages" |
| S11 | assistant | Prompt v2 (`a-answer-prompts-v2`): at most 8 decisions; evidence capped at 2400 characters per decision; words split on punctuation with light plural stemming; reviewed summary matches weighted double; partial answers allowed | 13,203-character prompt; the model still refused without thinking (three variants tried, 38–39 s each) |
| S12 | assistant | Enabled Ollama thinking for answering only (`OllamaProvider(think=...)`; default stays off, so analysis keys are unchanged). Status is `answered` whenever supported cited claims remain | Verified in the running web container with the working-tree modules copied to /tmp (image not rebuilt): split-of-work question answered in 80 s, citing the two work-plan decisions with a caveat; "Which cloud provider is the system deployed to?" gave `insufficient_evidence` in 101 s |

Checks after S11–S12: the standard-library A selection passed 56 tests; the full suite passed, with 4 PostgreSQL-only skipped. Two real questions are a smoke test, not a quality evaluation; the approved set was not a curated review. The Web UI uses the new code only after the image is rebuilt.

## Addendum, recorded 2026-11-14T00:25:53+00:00 (Europe/London): shorter answer page and prompt v4

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| S13 | requester | Rebuilt the image and asked the split-of-work question in the Web UI; reported that the answer page shows too much | Page showed process notes, B notices, snapshot, record counts and a coverage box with the same weight as the claims, and every claim repeated what was missing |
| S14 | assistant | `review_app/static/workspace.js` and `app.css` (B's files; B review requested): claims and their source titles stay visible with one caveat line; process notes, notices, snapshot, counts and coverage move into a collapsed "How this answer was made". `limitation` now has the form "<model caveat>\n\nAbout this answer: <process notes>"; the page shows everything when the marker is absent | `node --check` passed; the browser verification script was not run (no Playwright browser installed in this environment) |
| S15 | assistant | Prompt v3 asked for at most 4 one-sentence claims | Real model thought without stopping: about 6,400 and 8,600 tokens before the 5- and 10-minute timeouts. A UI question asked at the same time queued behind it |
| S16 | assistant | Prompt v4: v2 wording plus "do not repeat what is missing in every claim"; `OllamaProvider(num_predict=...)` added (answers only, 1500 tokens; analysis options and digests unchanged, confirmed by the existing analysis test); trailing space before punctuation removed after label stripping | Real model through `answer_question` with the working-tree modules copied into the container: answered in 61 s with two claims (three parts, A/B/C) and one caveat sentence |

Checks: the standard-library A selection passed 57 tests; the full suite ran 111, all passed, 4 PostgreSQL-only skipped. The Web UI shows these changes only after another image rebuild.
