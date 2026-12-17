# Session: 2026-12-17, outdated sentences corrected

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-17, Europe/London.
- Requester: the GitHub account in use is BrunoSuDu (member B).
- Contributors / assistant: an AI assistant made the changes at the requester's direction. Another member's AI assistant reported the first six sentences.
- User objective and allowed actions: correct the outdated sentences and open a pull request into `develop`. The requester merges it.
- Explicit exclusions: no application code; the demonstration system `iacd-demo` was not touched.

## Changes

- `README.md`: the PoC is no longer called planned; newer review date; the October engineering package is separated from the final workbook; real answers, full backup and acceptance are no longer called open.
- `docs/runbooks/C_RUNTIME.md`: result of the 16 trial questions; ADR status.
- `docs/decisions/ADR-0002-b-review-implementation.md`: dated update about the full backup. The earlier text stays.
- `docs/runbooks/B_INTEGRATION.md` and `docs/architecture/B_DATA_AND_API_CONTRACT.md`: the answer provider is connected with the real model.
- Dated checkpoints in `docs/validation/ACCEPTANCE.md` and older session records are history and were not changed.

## Validation and handoff

- Checked: the new sentences against the code, the acceptance record and the evidence files; links in the changed files.
- Not run: the automated tests, because no code changed.
- After the merge into `develop` and `main`: rebuild the source code ZIP from `main` and update the version in the project workbook.
