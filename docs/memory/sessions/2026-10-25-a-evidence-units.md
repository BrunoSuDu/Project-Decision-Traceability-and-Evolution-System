# Session: 2026-10-25, member A, evidence and change-set units

## Attribution and scope

- Session ID: 2026-10-25-a-evidence-units
- Recorded at, timezone: 2026-10-25T15:47:28+00:00 (Europe/London, GMT).
- Occurred at: 2026-10-25; individual step times not recorded.
- Requester: BossCat9099, who stated in chat that they are member A (evidence acquisition and AI analysis). That is the username they gave; the account identity was not separately verified.
- Contributors / assistant: Claude Code (Claude Opus 5.5) wrote the code and records at the requester's direction.
- User objective and allowed actions: step one of A's plan: turn extractor output into B-shaped evidence and change-set records, with pluggable grouping (explicit PR/issue references plus a one-commit fallback, extensible to similarity grouping). Allowed: read files, run tests, edit files on this branch. Commit, push and PR need separate approval.
- Explicit exclusions: no LLM/Ollama calls, no merge of B's branch (option (b): A's code stays separate and only emits JSON matching B's schema), no commit/push.
- Original evidence and relevant IDs: FR-01, FR-02, NFR-02, NFR-05; AC-01/AC-02 in [acceptance](../../validation/ACCEPTANCE.md); B's proposed contract and handoff, read via `git show` from origin/feat/b-review-flow at 4d46893 (`review_app/contracts.py`, `review_app/identity.py`, `docs/contracts/*`, `docs/planning/B_TO_AC_HANDOFF.md`).

## Baseline

Branch feat/a-evidence-analysis at 8e3a933, tracking origin/feat/a-evidence-analysis (the same commit as develop). Working tree clean. Demonstration source: `./git-CI-tutorial-LAIA` (git-ignored by this project), branch main, HEAD 0c2d00869f78d4291e921abaa418f81433635527, 15 commits, clean before and after the run.

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| A1 | Assistant | Read AGENTS.md, README, memory rules, state, findings and B's handoff/contract (B's files only from Git) | Completed; the handoff is not on this branch |
| A2 | Assistant | Baseline: the extractor suite on Linux | 7 passed (Python 3.14.8, Git 2.56.0) |
| A3 | Assistant | Added `export_document` to `pipeline/extract_commits.py`; the export now records `head_revision` and `settings` (max diff lines, skip patterns, first-parent base, author-date source time) | Completed; existing output keys unchanged |
| A4 | Assistant | Added `pipeline/build_units.py` (stdlib only) | Completed |
| A5 | Assistant | Added `tests/test_build_units.py` (11 checks) | Completed |
| A6 | Assistant | Full suite | 18 passed |
| A7 | Assistant | Ran the extractor and the builder on the demonstration repo; output written only to the session scratchpad | 15 commits -> 15 single-commit change sets, 37 evidence records (35 available, 2 binary); no explicit references found; the source repo was unchanged |

## Decisions and reasoning

Every item below is a proposal written as code, pending review by B/C:

- Evidence granularity: one `commit_message` record per commit and one `diff` record per changed file. The locator holds the commit, the diff base (first parent or the empty tree), the path, the status and `old_path` on renames. IDs are `ev-<kind>-<sha12>-<hash16>`, where the hash covers context, revision, locator, kind, content and availability.
- Availability: binary -> `binary`, skip-pattern -> `skipped`, extractor truncation -> `truncated`, with the extractor's `... [N more lines truncated]` marker removed from the content and the counts moved into the limitation. A diff that is unexpectedly null -> `missing`.
- Grouping: strategies run in order. Each one receives the commits not yet grouped and returns (groups, remaining). The composer checks that each strategy's groups form an exact partition and that the last strategy leaves nothing. The default chain is `ExplicitReferenceGrouping` (shared `#N`, `GH-N`, `owner/repo#N` or GitHub URL; joined transitively) then `SingleCommitGrouping`. A similarity strategy can be inserted between them; a test shows this with a stand-in strategy.
- Change-set ID: a hash of repo_id, branch and the ordered member revisions. `input_digest` reimplements B's `b-canonical-json-v1` and matches B's synthetic baseline vector. This is provisional: A has not formally adopted the algorithm (handoff item 4).
- Grouping metadata stays outside `change_set`, because B's model forbids extra fields. It is kept at unit and file level so it can later go into `analysis_config`.
- Demonstration case: commits #5 8af5228 (adds `app/data/model.pkl`) and #6 e098b17 ("corrected mistake", deletes it) stay separate units. Their evidence is binary, with no content, and no reason is recorded. The reason remains unknown, as in the requester's ground truth.

## Validation and handoff

- Checks: `python3 -B -X utf8 -m unittest discover -s tests -v` -> 18 passed on Linux 6.18.56, Python 3.14.8, Git 2.56.0. The demo run used `python3 -B pipeline/extract_commits.py git-CI-tutorial-LAIA --branch main -o <scratchpad>/commits.json` and then `python3 -B pipeline/build_units.py <scratchpad>/commits.json --repo-id git-CI-tutorial-LAIA -o <scratchpad>/units.json`.
- Not checked: validation against B's actual pydantic models (pydantic is not installed here; nothing was installed). Shape checks in the tests compare field sets, the ID pattern and the availability/content/limitation rules by hand.
- Changed paths: `pipeline/extract_commits.py`, `pipeline/build_units.py`, `tests/test_build_units.py`, README, `docs/runbooks/LOCAL_RUN.md`, `docs/validation/ACCEPTANCE.md`, `docs/memory/PROJECT_STATE.md`, `docs/memory/OPEN_FINDINGS.md`, this session file.
- Final status: uncommitted on feat/a-evidence-analysis; nothing staged.
- Next: the requester reviews step one. Then step two: a pluggable LLM step (fake provider for tests, Ollama for real use) producing per-file -> per-commit -> per-group summaries and candidates.
- Git/external operations: none beyond reads of local refs.

## Appended: renumbering and publication authorization

- A8: The requester reported that origin/feat/b-review-flow already uses OF-14 to OF-22. I renamed this session's findings OF-14/15/16 to A-OF-01/02/03 and updated the references in OPEN_FINDINGS and PROJECT_STATE. Nothing else was renumbered.
- A9: The requester authorized the commit `feat(import): build evidence and change-set units for analysis` and a push to origin/feat/a-evidence-analysis. This does not cover a PR or a merge. The outcome is pending at this record and will be reported in chat, then backfilled at the next authorized write session.
- A10 (backfill, recorded in session 2026-10-25-a-llm-step): the commit succeeded as e475cb69b39b27b0012a2d82283bbb061f4b47bf on top of 8e3a933. A non-forced push updated origin/feat/a-evidence-analysis from 8e3a933 to e475cb6, and the local and remote heads matched afterwards. No PR or merge.
