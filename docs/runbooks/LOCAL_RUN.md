# Local operation

Status, 2026-10-28: A's standalone Git evidence/grouping/Ollama analysis/scoring tools and B's review/history/timeline/questions/task interfaces are present together. Their runtime wiring, A's approved-history answer provider, C's worker/polling/manifest services and full Web/worker/database PoC startup remain pending. The separate historical checks are in [acceptance](../validation/ACCEPTANCE.md); use the [A/C integration guide](B_INTEGRATION.md) for the remaining connections.

## B review demo without Docker

From the repository root in PowerShell, with Python 3.10+:

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m review_app demo
~~~

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Add `--port 8001` if that port is occupied. Stop with Ctrl+C. On Linux/macOS use `.venv/bin/python` instead of the Windows executable path.

The explicit `demo` command initializes `.local/review-demo.sqlite3` and seeds three synthetic candidates plus a completed zero-candidate run. It never reads a real source repository or calls AI. The file survives restart; seeding the same keys reuses saved results and keeps approvals/edits. It does not reset data. Test automation uses separate temporary databases, not this demo file.

Walkthrough:

1. Open a pending candidate; inspect source content, full revision, source time and analysis provenance. Sample 1 has an unknown reason; sample 3 has an unknown source time.
2. Edit title, description or reason, then Save edits. The candidate remains pending and is absent from History.
3. Approve the visible version. History now shows that record; original AI content remains visible and human additions are labelled.
4. Reject another pending candidate. It remains available under Rejected and is absent from History.
5. Reload/restart and inspect saved content/review events. No AI credentials are needed. Terminal reviews are read-only in this first version.
6. Open Timeline: approved records use earliest linked commit time, with undated records last and review time separate. This does not establish the historical decision date.
7. Open Questions or Tasks. Normal demo startup has no A/C adapters: answer/task services report not connected, sync is disabled and unknown coverage is not displayed as zero. Browser tests inject explicitly labelled test adapters; the ordinary demo does not generate fake AI answers or worker progress.

The local reviewer is explicitly a declared demo identity, not authenticated identity. The server resolves the name/ID; client payloads cannot choose another reviewer. This adapter binds to loopback by default, checks local hosts/origins and is not a public multi-user deployment. Later identity/access choices remain B/C review work.

## PostgreSQL target and review-only packaging

The [technology record](../decisions/ADR-0002-b-review-implementation.md) retains PostgreSQL as the independent-database target. SQLite is only the local demo/test adapter. Native PostgreSQL 17.10 checks passed; the actual Dockerfile/Compose Web + PostgreSQL 17.11 harness now also passes with Linux Python 3.12.15. The user's manual Desktop startup succeeded on the same installed version after earlier assistant-launched attempts failed; see the [diagnosis follow-up](DOCKER_STARTUP_DIAGNOSIS.md) and [Docker verification session](../memory/sessions/2026-10-23-b-docker-verification.md).

With a running Docker engine:

1. Copy [.env.example](../../.env.example) to an ignored `.env`; replace the password placeholder with a generated hexadecimal password. Set the declared local reviewer values as needed. The password is interpolated into a connection URL, so this example deliberately uses URL-safe hexadecimal values.
2. Run `docker compose -f compose.review.yaml up --build -d`.
3. On this separate demo database only, run `docker compose -f compose.review.yaml run --rm web seed-demo`.
4. Open the loopback URL above; inspect health with `GET /health`.
5. Use `docker compose -f compose.review.yaml stop` to stop services. The named volume retains data; removing volumes is not part of normal shutdown.

This harness contains only review Web/API and PostgreSQL. It neither implements nor simulates C's worker and does not prove NFR-07/full PoC acceptance. Database port 5432 is not exposed to the host; Web binds only `127.0.0.1:8000` on the host. Image build, constrained Linux dependencies, review/history/timeline, browser rendering, backup/restore and container-recreation persistence have actual B verification evidence.

To run the disposable container check instead of the persistent manual demo:

~~~powershell
.\.venv\Scripts\python.exe -u -B -X utf8 scripts/verify_review_docker.py
~~~

Requirements: an already-running Docker engine, Compose 2.24.4+ for port `!override`, the dev dependencies and installed Chrome/Edge. This command never starts/stops Desktop. It uses the actual base Compose file, a unique `iacd-b-verify-*` project and named volume, an automatically assigned loopback Web port and generated process/test-file credentials without reading the real `.env`. Resolved credentials are not written to evidence logs. It checks ordinary review/retry/conflict/provenance, approved timeline, unavailable real A/C services, browser layout, exact backup restoration into a second database, and persistence through container removal/recreation and reseeding. Its `finally` removes only its owned containers/network/test volume, deletes the generated env file and leaves built images/cache available. Logs, screenshots and `summary.json` remain ignored under `.local/<test-project>/`. It is intentionally a synthetic B component test.

For an existing PostgreSQL service, set `DATABASE_URL` to a `postgresql+psycopg://` URL outside Git, then run `python -m review_app init-db` followed by `python -m review_app serve`. `seed-demo` is explicit and refuses a database containing real analysis runs. Configuration is read from the environment; the application does not automatically load `.env` outside Compose. Optional `REVIEWER_ID` and `REVIEWER_NAME` configure the declared local actor.

## B API, storage and checks

Current API includes workspace, candidates/detail/reviews/evidence, approved history, timeline, questions, tasks/detail/attempts/sync/retry and coverage; prefixes are `/api/v1`. The machine-readable request contracts are in [contracts](../contracts/README.md); `/openapi.json` serves the current route specification, and `/docs` redirects to that offline JSON reference. History/timeline always apply the approved filter. Candidate/timeline pages use bounded opaque cursors; review events use `before_version` and ten-event pages. Tasks require C's injected service; see the [integration guide](B_INTEGRATION.md).

`Store.store_analysis(AnalysisInput)` commits one immutable unit result atomically, including zero candidates, and verifies completed-key identity before reuse. `store_analysis(data, session=session)` flushes within C's caller-owned active transaction without committing; C must validate attempt/fence/manifest and update completion/coverage in that same transaction. Error handling must roll back the whole transaction. Real task claim/manifest/fencing remain C integration work. There is no public arbitrary-source import endpoint.

Schema version 2 adds query indexes through a transactional v1 -> v2 migration. Existing evidence, originals, approvals and mutation receipts survive the verified upgrade; unknown versions, unversioned retained tables and missing tables fail explicitly. Coordinate C's future task tables through a new migration rather than silently extending/stamping v2.

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -X utf8 scripts/verify_review_browser.py
.\.venv\Scripts\python.exe -B -X utf8 scripts/verify_workspace_browser.py
node --check review_app/static/app.js
node --check review_app/static/workspace.js
~~~

Historical B-only checkpoint, 2026-10-23: 43 discovered tests; 39 passed on SQLite and four PostgreSQL-specific cases skipped. The PostgreSQL runner passed all 43 without those skips, including cross-adapter backup recovery. Both browser scripts passed ten scenario groups each with no JavaScript errors. These counts describe that B revision; full discovery on the combined A/B tree also includes A's builder, analyzer and scorer. Current results are recorded in [acceptance](../validation/ACCEPTANCE.md). Test adapters prove interface behavior, not real AI quality or worker operation. Starlette emitted an httpx deprecation warning; tests passed with the pinned set, and `pip check` reported no broken requirements.

Current combined-tree check, 2026-10-28: full discovery ran 83 tests, with 79 passed and four PostgreSQL-only checks skipped on SQLite. This includes three synthetic A-to-B checks using actual B validation/storage. The A standard-library subset passed all 44 tests with Python's `-S` option; see [A's Docker runbook](A_ANALYSIS_DOCKER.md) for the explicit four-module command used by its isolated test service. Compose configuration was validated, but no container, browser, native PostgreSQL cluster or real model was rerun in this reconciliation. The existing Starlette/httpx deprecation warning remains.

## Disposable PostgreSQL verification without Docker

On Windows with npm available, download the pinned binaries only into the ignored project directory:

~~~powershell
npm.cmd install --prefix .local/pg-tools --ignore-scripts --no-save --package-lock=false '@embedded-postgres/windows-x64@17.10.0-beta.17' --cache .local/npm-cache
.\.venv\Scripts\python.exe -B -X utf8 scripts/verify_postgres.py
~~~

The helper initializes a temporary `iacd_test` cluster, binds only `127.0.0.1` on a random port, uses hidden native processes, tests in separate disposable databases, stops the cluster and removes its temporary data. Trust authentication is restricted to this disposable loopback test cluster; it is not the deployment configuration. No Windows service, Docker launch, real configured database or default port is used. Native Windows initdb misencoded the Unicode workspace installation path; the helper copies its binaries into an ASCII temporary path for the test, then removes that copy. On another platform set `POSTGRES_BIN` to an installed PostgreSQL bin directory; that route has not been verified here. Do not set the runner's internal `IACD_TEST_POSTGRES_URL` to an existing user database.

## B-schema backup and restore

Stop application writers for a restore. Backup obtains a consistent database snapshot. These commands operate on the isolated demo; the destination must be new and its parent directory must exist:

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m review_app backup --local-demo --output .local/review-backup.json
~~~

For restoration, configure `DATABASE_URL` outside Git to a **new empty** target database, then:

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m review_app init-db
.\.venv\Scripts\python.exe -B -X utf8 -m review_app restore --input .local/review-backup.json
~~~

Omit `--local-demo` for backup of the configured database. Restoration requires matching schema v2, a valid archive checksum and an empty target; it never clears existing records. Validation/inserts roll back together. Verified checks preserve original evidence/proposals, current reviews, receipts and completed empty runs; changed evidence content/history fails. The 64 MiB logical restore limit is explicit. The checksum detects accidental changes, not an authenticated signature: use trusted backups. Archives contain captured sources and reviewer information, so keep them outside Git/source ingestion. Current archives cover B's present tables; C task tables and operational configuration require an expanded full-system procedure after integration.

## Available extractor

Prerequisites: Python 3.8+ and Git on PATH. No extra Python package is needed. From the repository root:

~~~sh
python -B -m unittest discover -s tests -p test_extract_commits.py -v
~~~

The checks use disposable local repositories and fixture commits, with cleanup restricted to those temporary directories. They do not commit to the project. A restricted environment may require permission to create temporary .git metadata.

For real input, use an existing local source repository and an existing output directory. Replace all example paths and the ref:

~~~sh
python -B pipeline/extract_commits.py /path/to/source-repository --branch main --output /path/to/results/commits.json
~~~

This command writes a JSON result, so it is not a read-only task as a whole. Keep the output outside the analysed repository, preserve the source, and inspect the selected source/ref before running it. The 2026-10-23 setup checked CLI behavior on synthetic fixtures; A's later real-source run is recorded below.

The tool reads commits reachable from the ref, compares each commit with its first parent (root with the empty tree), and records file metadata/diffs. Added/deleted paths are observations; documented reasons and decision extraction require later processing.

Next, build evidence records and change sets from the export:

~~~sh
python -B pipeline/build_units.py /path/to/results/commits.json --repo-id <source-id> --output /path/to/results/units.json
~~~

Add `--github-repo owner/name` so that `owner/name#12` is treated as the same reference as `#12`. The builder reads only the export and writes one JSON file. On 2026-10-25 both commands were run against the demonstration repository `git-CI-tutorial-LAIA` (main, 0c2d008), with output written outside the project; see the [session](../memory/sessions/2026-10-25-a-evidence-units.md).

The [Dockerfile](../../pipeline/Dockerfile) now packages the whole Part A pipeline. It is built and run through [compose.analysis.yaml](../../compose.analysis.yaml), with the source mounted read-only and output written to a separate folder. See the [Part A Docker runbook](A_ANALYSIS_DOCKER.md) for commands and verification status.

## Standalone A analysis and evaluation

With the exported units above and a reachable Ollama server, run:

~~~sh
python -B pipeline/analyze_units.py /path/to/results/units.json --model qwen3.5:4b-q4_K_M --output /path/to/results/analyses.json
~~~

Use `--ollama-url`, `--num-ctx`, `--seed` and `--timeout` for the provider configuration. `ANALYZER_MODEL` and `ANALYZER_OLLAMA_URL` supply the model/server defaults. Each unit either completes with an `analysis` payload or reports a specific failure; successful zero-candidate runs have `candidates: []`. The tool saves after every unit and returns a nonzero exit status if any unit failed. Its JSON file is not automatically stored in B or processed by a C worker.

Current prompt/analyzer versions are `a-prompts-v1.1` / `a-analyser-0.2`. Only captured available/truncated text may support a candidate citation. For a binary-file change, an original commit message can supply the citation; the binary evidence record is retained with its limitation. Citing unavailable content fails the unit instead of passing an incompatible completed proposal to B. The version change produces a new analysis identity rather than reusing results from the earlier rules.

A's [2026-10-25 session](../memory/sessions/2026-10-25-a-docker.md) reports 15/15 completed units and one candidate from the proposed `git-CI-tutorial-LAIA` main snapshot `0c2d00869f78d4291e921abaa418f81433635527`, in 327 seconds on Linux/NVIDIA with the earlier `a-prompts-v1` / `a-analyser-0.1`. That source has no explicit PR/issue references, so its units exercise the single-commit fallback. The real run has not been repeated after the compatibility correction; it demonstrates provider operation on one machine, not validated decision quality or the integrated review flow. Document/discussion import and approved-history answers are not implemented by these commands.

For evaluation, a person must first fill in the real decisions and authorship fields in the [ground-truth template](../validation/ground_truth/git-CI-tutorial-LAIA.json). The shipped fictional example is ignored and supplies no real decisions. Then run:

~~~sh
python -B pipeline/score_analysis.py /path/to/results/analyses.json /path/to/completed-ground-truth.json --units /path/to/results/units.json
~~~

The scorer matches by shared commits, not semantic equivalence; inspect the printed matches before interpreting its counts. An empty template cannot establish recall, precision or reason quality. Quote checks establish that text exists, not that it explains the decision. Do not feed generated summaries, candidate output or these project records back in as original source evidence.

## Full PoC runbook to complete

The current [architecture](../architecture/ARCHITECTURE.md) calls for Web/API, one worker and an independent database on one host. There is no full application start command yet.

Before declaring NFR-07 satisfied, add and actually verify:

1. Supported runtime/dependency versions and package/artifact identity.
2. Configuration for the demonstration repository/branch, polling interval, AI service and database; an example with placeholders and no secrets.
3. Persistent data locations and startup order/health conditions for the three runtime parts.
4. Actual start, health inspection, controlled stop and restart commands.
5. Initial import, candidate review, timeline, cited question and update detection walkthrough.
6. Failure diagnosis and retry; worker startup recovery for leftover Running tasks.
7. AI-unavailable browsing/review and database persistence across runtime restarts.
8. Backup/restore and release-recovery procedures appropriate to the chosen implementation.
9. Reproduction by another member, with actual version/configuration and observed results.

Use the [acceptance plan](../validation/ACCEPTANCE.md) to attach evidence. Do not substitute the separate course LAB application for this project's implementation.
