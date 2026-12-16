# Session: runtime gap fixes (W1–W5), 2026-12-16

## Attribution and scope

- Session ID: `2026-12-16-runtime-gaps`
- Recorded at, timezone: `2026-12-16T02:55:00+00:00`, Europe/London (UTC+0)
- Occurred at: `2026-12-16T01:37:44Z` to `2026-12-16T02:55:00Z`
- Requester: unconfirmed identity (provided specification in `PROMPT-fix-five-gaps.md`, outside the repository)
- Contributors / assistant: Antigravity AI assistant (implemented code, tests, runs and documentation updates on local branches)
- User objective and allowed actions:
  1. Commit the 17 pre-existing documentation changes on `docs/final-acceptance` (`Project-Decision-Traceability-acceptance`) without editing their contents.
  2. Create a new worktree and branch `fix/runtime-gaps` from `docs/final-acceptance`.
  3. Implement, verify and commit W1 (incremental commit planning + planning heartbeat), W2 (cross-configuration startup recovery), W3 (model timeout/retry/keep_alive/output limit), W4 (full PostgreSQL backup/restore) and W5 (Kubernetes real model via external GPU Ollama) in order.
  4. Run tests, build `iacd-runtime:gaps-test`, use temporary `iacd-gaps*` Compose projects and minikube profile `iacd-model`, and update documentation and evidence.
- Explicit exclusions: no push, PR, merge, or changes to `develop`/`main`; no mutation or restart of `iacd-demo`; no changes to other worktrees, `demo-source`, `defence-2026-12-17` or the existing `minikube` profile; no `docker compose down -v` / volume pruning; no changes to ADR acceptance status (`Proposed` kept) or requirement satisfaction totals; no secrets in Git/logs/evidence; no GitHub token creation.
- Original evidence and relevant requirement/decision IDs: OF-21, C-OF-02, OF-26, OF-27, OF-30, OF-35, OF-36; ADR-0003, ADR-0004; FR-08, FR-09, NFR-01, NFR-02, NFR-03, NFR-04, NFR-06, NFR-07, C-02.

## Baseline

- `origin/develop`: `878a3a0` (49 commits).
- `docs/final-acceptance` worktree had the exact 17 expected modified/untracked documentation files; committed unmodified as `499e325` (`docs: record final acceptance and summarise decision records`).
- New worktree `D:\Desktop\IACD\Project-Decision-Traceability-fixes` created on `fix/runtime-gaps` from `499e325`.
- Baseline tests before code edits: SQLite 168 run (164 passed, 4 skipped, 111.0 s); disposable PostgreSQL 17.10 168 run (168 passed, 0 skipped, 140.3 s).
- `iacd-demo` baseline recorded read-only: 7 containers running (`web`/`worker`/`metrics` started `2026-12-15T19:20:04Z`, `db`/`ollama-nvidia`/`prometheus`/`grafana` started `2026-12-15T17:13:24-25Z`), `/health` ok, 27 pending candidates, 0 approved, 26 completed analyses, 11 completed tasks.

## Actions and outcomes

| Event | Contributor | Action | Result / evidence |
| --- | --- | --- | --- |
| E1 | Assistant | Committed 17 acceptance doc files on `docs/final-acceptance` (`499e325`) and created `fix/runtime-gaps` worktree | Completed |
| E2 | Assistant | Implemented W1 (`extract_commits.py`, `build_units.py`, `logging_setup.py`, `pipeline_bridge.py`, `worker.py`, `tests/test_incremental_plan.py`) | Verified: 87/87 targeted tests passed; byte-for-byte identical plans & analysis keys vs `878a3a0` on `parcel-tracker` and `develop`; Windows Docker bind-mount +1 commit plan time dropped from 183.0 s to 1.17 s (1/50 commits read). Committed `f37f8af` |
| E3 | Assistant | Implemented W2 (`worker.py` `recover()` across all configurations + per-config `tasks_recovered` logs + tests in `tests/test_c_runtime.py`) | Verified: 47/47 runtime/log/metrics tests passed. Committed `0f3c26c` |
| E4 | Assistant | Implemented W3 (`analyze_units.py`, `answer_questions.py`, `config.py`, `pipeline_bridge.py`, `__main__.py`, `worker.py`, `compose.poc.yaml`, `k8s/config.env`, `.env.example`, `tests/test_model_resilience.py`) | Verified: 81/81 tests passed (including loopback sockets for both timeout forms and `878a3a0` `config_digest` match); real `qwen3.5:4b-q4_K_M` confirmed `29 minutes from now` retention and automatic 1-attempt recovery after paused-container `ProviderTimeout`. Committed `3116913` |
| E5 | Assistant | Implemented W4 (`scripts/full_backup.py`, `tests/test_full_backup.py`) | Fixed a partial-file cleanup ordering bug caught by the new unit test; 3/3 unit tests passed; verified real-model backup & restore of all 13 tables (78 rows) into fresh Compose projects, sequence increment `1 -> 2`, all 3 error refusals, and `Running`-task snapshot recovery + retry. Committed `3b7ebd9` |
| E6 | Assistant | Implemented W5 (`k8s-real-model/kustomization.yaml`, `.gitattributes`), backed up `iacd-runtime:k8s` as `iacd-runtime:k8s-before-gaps`, started `iacd-gaps-k8s-ollama` (`127.0.0.1:11435`) and minikube `iacd-model` | First probe hit CoreDNS still starting; once Ready, `host.minikube.internal:11435` returned HTTP 200 with `qwen3.5:4b-q4_K_M`. All 7 W5 checks passed with 0 unexpected worker restarts and 0 duplicates (initial 5/5 real analysis, 2 approvals + 2 questions, AC-08 update reading 1/5 commits, AC-13 force-deleted worker recovery + post-reclone W1 reuse, Ollama outage + retry). Stopped test containers and `iacd-model` (profile kept). Committed `ef127e1` |
| E7 | Assistant | Added `--api` option to `scripts/measure_nfr.py` (`fbbd7a2`) and ran Section 9 final checks | Verified: real-model clean-DB E2E passed; scripted NFR-02 (5/5), NFR-03 analysis (5/5), NFR-03 planning (5/5) regressions passed; `iacd-runtime:final` -> `iacd-runtime:gaps-test` -> `iacd-runtime:final` upgrade & rollback passed; final full suites passed (SQLite 198 run / 194 passed / 4 skipped; PostgreSQL 17.10 198/198); `iacd-demo` verified completely untouched |
| E8 | Assistant | Updated ADRs, runbooks, `OPEN_FINDINGS.md`, `PROJECT_STATE.md`, `ACCEPTANCE.md`, `README.md`, this session record and stored 10 sanitized evidence JSON files | Completed and committed in the documentation commit |

## Decisions and reasoning

- Reused `tasks.plan` with top-level `"reuse_version": "1"` instead of adding a new cache table (avoids schema migration and keeps rollback to `878a3a0` seamless) or an in-memory cache (survives restarts and Kubernetes pod recreation).
- Kept `timeout`, `keep_alive`, retry count and `max_output_tokens` outside `describe()`, `requested()`, `config_digest` and `analysis_key` so existing stored analyses stay valid and no duplicate candidates are produced; truncated replies (`done_reason == "length"`) fail explicitly with `output_limit`.
- Kept `k8s/` defaulting to `scripted` and added a sibling `k8s-real-model/` overlay targeting an external host-bound (`127.0.0.1:11435`) GPU Ollama container so GPU-less hosts still deploy `k8s/` and Ollama is never exposed to the LAN.
- All ADRs remain `Proposed`; no requirement status count was changed.

## Validation and handoff

- Final checks: SQLite 198 run (194 passed, 4 skipped); PostgreSQL 17.10 198 run (198 passed, 0 skipped); `git diff --check` clean; 10 evidence files in `docs/validation/evidence/2026-12-16-runtime-gaps/` scanned with 0 secret matches; `iacd-demo` container timestamps and record counts unchanged.
- Not tested: private GitHub repo with `SOURCE_GIT_TOKEN` in Kubernetes, Linux host-gateway networking for `k8s-real-model`, CPU-only inference timing, teammate reproduction on the new branch, and browser UI tests (UI untouched).
- Changed paths (on `fix/runtime-gaps` relative to `499e325`): `pipeline/extract_commits.py`, `pipeline/build_units.py`, `pipeline/analyze_units.py`, `pipeline/answer_questions.py`, `task_runtime/config.py`, `task_runtime/logging_setup.py`, `task_runtime/pipeline_bridge.py`, `task_runtime/worker.py`, `task_runtime/__main__.py`, `compose.poc.yaml`, `k8s/config.env`, `k8s-real-model/kustomization.yaml`, `.env.example`, `.gitattributes`, `scripts/full_backup.py`, `scripts/measure_nfr.py`, `tests/test_incremental_plan.py`, `tests/test_c_runtime.py`, `tests/test_model_resilience.py`, `tests/test_full_backup.py`, plus documentation and evidence files under `README.md` and `docs/`.
- Git/external operations actually performed: local commits only on `docs/final-acceptance` (1 commit) and `fix/runtime-gaps` (7 commits including docs). No push, no PR, no merge.
- Leftover local test artefacts (outside Git): stopped containers `iacd-gaps-k8s-ollama`, `iacd-gaps-k8s-git`, stopped `iacd-gaps` Compose stack and temporary `iacd-gaps*` Docker volumes, stopped minikube profile `iacd-model`, image tags `iacd-runtime:gaps-test` and `iacd-runtime:k8s-before-gaps`, and git-ignored `.env`, `.local/`, `k8s/secrets.env`. All cleanup commands are reported to the requester.
- Open items: team review/acceptance of ADR-0001..ADR-0008 (OF-39), requester decision on whether to merge `fix/runtime-gaps` before or after the 2026-12-17 defence, and updating defence materials only if merged.

## Addendum: second check and demonstration upgrade, 2026-12-16

- Another AI-assisted session reviewed the code, ran both test suites again, compared plans and keys with `878a3a0` at five revisions and tried the backup tool in a throwaway project. No code change was needed.
- Outdated sentences in ADR-0003 and ADR-0004 were corrected (`b10e0b6`). Both stay `Proposed`.
- With the requester's approval, `iacd-demo` was backed up and upgraded; its saved records did not change. The previous image is kept locally as `iacd-runtime:final-before-gaps`.
- With the requester's approval, the branch is pushed and a pull request into `develop` is opened. The requester decides on the merge.
- Evidence: [review-and-demo-upgrade.json](../../validation/evidence/2026-12-16-runtime-gaps/review-and-demo-upgrade.json).
