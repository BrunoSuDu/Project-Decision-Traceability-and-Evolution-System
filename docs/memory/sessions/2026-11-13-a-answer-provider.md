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
