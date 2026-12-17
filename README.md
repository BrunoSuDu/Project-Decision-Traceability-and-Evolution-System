# Project Decision Traceability and Evolution System

IACD 2026/2027 project: explain how project decisions evolve, with source evidence and human review.

The PoC reads one small repository and branch, groups explicitly related changes, extracts zero or more decision candidates, and lets a reviewer edit, approve or reject them. Approved history supports cited single-question answers and a source-time timeline. A single worker periodically detects updates and tracks import/analysis tasks.

## Quick start from a fresh copy

These steps work from a ZIP file or a Git clone. They start the whole system and analyse a small sample repository ("Parcel tracker", made for testing) that is included in `samples/`.

**You need:** Docker Desktop or Docker Engine with Compose v2, Git, about 15 GB of free disk space, and a free port 8000. An NVIDIA graphics card is optional. The first start downloads several GB.

**1. Open a terminal in the project folder** (the folder that contains this README), then create the sample repository and the settings file.

Windows (PowerShell):

~~~powershell
git clone samples/parcel-tracker.bundle sample-repo
(Get-Content .env.example) -replace '^POSTGRES_PASSWORD=.*', "POSTGRES_PASSWORD=$([guid]::NewGuid().ToString('N'))" | Set-Content .env
~~~

Linux or macOS:

~~~sh
git clone samples/parcel-tracker.bundle sample-repo
sed "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" .env.example > .env
~~~

Do this only once. If you already have a `.env`, keep it: the database remembers its first password.

**2. Start the system.** Choose one option. The commands are the same on every system.

*Option A: real AI model with an NVIDIA graphics card* (recommended; the first analysis took about 3 minutes on our computer)

~~~sh
docker compose -f compose.poc.yaml --profile nvidia build web
docker compose -f compose.poc.yaml --profile nvidia up -d --wait --no-build ollama-nvidia
docker compose -f compose.poc.yaml --profile nvidia exec ollama-nvidia ollama pull qwen3.5:4b-q4_K_M
docker compose -f compose.poc.yaml --profile nvidia up -d --wait --no-build
~~~

*Option B: real AI model without a graphics card* (slower; the first analysis took about 7 minutes on our computer)

First set `ANALYZER_TIMEOUT=600` in `.env`. Then use the commands of option A with `--profile cpu` instead of `--profile nvidia`, and `ollama-cpu` instead of `ollama-nvidia`.

*Option C: no AI model* (fastest, to check that everything starts)

First set `ANALYZER_PROVIDER=scripted` in `.env`. The proposals are then fixed example texts, and Questions is not available.

~~~sh
docker compose -f compose.poc.yaml build web
docker compose -f compose.poc.yaml up -d --wait --no-build
~~~

**3. Use the system.** Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

1. **Tasks:** the first analysis starts by itself. Click **Refresh tasks** until it is `Completed`.
2. **Review:** read the proposals and their sources, then edit, approve or reject them.
3. **Timeline** and **History** show approved decisions only.
4. **Questions:** ask, for example, "Why did the project move from SQLite to PostgreSQL?" after approving the decision about PostgreSQL.
5. To see automatic update detection, add a commit to the sample repository. A new task starts within about one minute:

~~~sh
git -C sample-repo -c user.name=Tester -c user.email=tester@example.invalid commit --allow-empty -m "feat: keep parcel events for 30 days to save storage"
~~~

**To analyse your own repository,** change these four values in `.env`, then run the last `up` command of your option again. The folder must be a local Git repository. The system only reads it.

~~~dotenv
SOURCE_REPO=C:/path/to/your-repository
SOURCE_CONFIG_ID=your-repository
SOURCE_REPO_ID=your-repository
SOURCE_BRANCH=main
~~~

One repository is active at a time, and the folder cannot be chosen in the web page. Decisions that were already saved from another repository stay in the database.

**4. Stop the system.** The data is kept. Use the same profile as before, or no profile for option C.

~~~sh
docker compose -f compose.poc.yaml --profile nvidia stop
~~~

If something fails, read the worker log with `docker compose -f compose.poc.yaml logs --tail 50 worker`. More help: [runtime guide](docs/runbooks/C_RUNTIME.md), [monitoring with Grafana](docs/runbooks/MONITORING.md) and [Kubernetes](docs/runbooks/K8S_RUNTIME.md).

## Current implementation

Implementation baseline: `main` at `8f53733` (PR #15); the program code has not changed since then. Documentation reviewed 2026-12-17. The proposed final status is 16 of 19 requirements satisfied, 2 partly satisfied and 1 not in scope; see the [final acceptance status](docs/validation/ACCEPTANCE.md#final-acceptance-status-2026-12-15-europelondon). A's Git evidence/grouping/Ollama pipeline, B's persistent review application and C's task service/worker are connected. The worker reads a configured local Git branch, freezes the required units, calls A and stores each successful result with its task progress in B's database. The extractor records changes; the analysis step proposes zero or more decisions.

The B application stores analyses/evidence, preserves original proposals and human changes, and provides review, approved history/timeline with a decision map of shared evidence files, a cited-question interface and task/coverage interfaces. Schema migration and logical backup/restore are implemented. Its 2026-10-23 checks covered SQLite, native PostgreSQL 17.10, headless browsers and nine Docker Web/PostgreSQL 17.11 scenario groups; see [acceptance](docs/validation/ACCEPTANCE.md).

The integrated entry point is `python -m task_runtime web`, packaged with a separate worker and PostgreSQL by [compose.poc.yaml](compose.poc.yaml). It connects real Tasks/coverage operations. The standalone `python -m review_app demo`/`serve` commands still run B without those integrations. Selected versioned documents can be imported with `SOURCE_DOCUMENTS`; the import of discussion exports is not implemented. A's approved-history answer provider (`pipeline/answer_questions.py`) is connected when `ANALYZER_PROVIDER=ollama`; with the scripted provider, Questions reports the answer service as not connected. Answers were tested with the real model on 2026-12-15 and can still be wrong; see [ADR-0008](docs/decisions/ADR-0008-local-model-checked-answers.md).

A real NVIDIA/Qwen run on 2026-10-28 analysed this repository's `develop` at `8cde777`: all 20 units completed with `num_ctx=16384`, producing 24 candidates stored in B. The earlier 8192-context task stopped after 6 units on `input_too_large`; its 6 candidates remain alongside the new results. This demonstrates analysis-to-storage execution, not candidate accuracy, a fully exercised real-data review/recovery workflow or full PoC acceptance. See [runtime operation and limits](docs/runbooks/C_RUNTIME.md), [integration contracts](docs/runbooks/B_INTEGRATION.md) and [acceptance boundaries](docs/validation/ACCEPTANCE.md). Memory/session files retain their dated checkpoints.

The same three parts also run on Kubernetes (minikube), cloning the source branch by URL instead of mounting a folder; see the [Kubernetes runbook](docs/runbooks/K8S_RUNTIME.md). The default `k8s/` manifests use the scripted provider, and the `k8s-real-model/` overlay connects the cluster to a real local Ollama model served on the host (verified on Windows 11 with a local sample repository; a private repository with a token and another member's Kubernetes run have not been run yet). For full PostgreSQL database backup and restore (including task tables), use `scripts/full_backup.py` (see [C_RUNTIME.md](docs/runbooks/C_RUNTIME.md#full-database-backup-and-restore)).

At the 2026-10-23 setup checkpoint, four pipeline files were imported selectively from the locally stored origin/bosscat commit [0ae36f7](https://github.com/BrunoSuDu/Project-Decision-Traceability-and-Evolution-System/commit/0ae36f7b4b6acffb064bb2ed67eae62f00a35a4b), with the requesting user's permission. That source branch was not merged and its team ownership was unconfirmed. Local adaptations fix Unicode file paths and describe file lifecycles without inferring decisions; see the [session record](docs/memory/sessions/2026-10-23-collaboration-setup.md). The later A pipeline contribution has its own attributed [session](docs/memory/sessions/2026-10-25-a-evidence-units.md).

## Project navigation

| Document | Purpose |
| --- | --- |
| [Shared AI instructions](AGENTS.md) | Scope, authorization, evidence and collaboration rules |
| [Engineering package](docs/PL2_Engineering_Package_v2.1.xlsx) | Requirements, responsibilities, architecture register and selection criteria |
| [Architecture](docs/architecture/ARCHITECTURE.md) | Context, processing and deployment views of the implemented system |
| [Web/worker separation decision](docs/decisions/ADR-0001-web-worker-separation.md) | Why the Web/API and the worker are separate processes (Accepted) |
| [Decision template](docs/decisions/TEMPLATE.md) | Requirements, alternatives, rationale and verification |
| [Memory rules](docs/MEMORY_RULES.md) | Session recording, provenance and handoff |
| [Recorded project state](docs/memory/PROJECT_STATE.md) | Preserved dated handoff checkpoints; use Current implementation above for the maintained runtime summary |
| [Recorded findings](docs/memory/OPEN_FINDINGS.md) | Dated findings; current operation and remaining limits are maintained in the C runtime guide |
| [Session template](docs/memory/sessions/TEMPLATE.md) | Concise records of authorized work |
| [Acceptance plan](docs/validation/ACCEPTANCE.md) | Requirement-linked checks and observed results |
| [Local operation](docs/runbooks/LOCAL_RUN.md) | Integrated startup, standalone B/A operation, checks and B-only backup scope |
| [A analysis in Docker](docs/runbooks/A_ANALYSIS_DOCKER.md) | Standalone pipeline, Ollama profiles, source/output configuration and measured-run limits |
| [Three-member work plan (Portuguese)](docs/planning/PLANO_TRABALHO_EQUIPA_PT.md) | Detailed A/B/C responsibilities, work packages, interfaces, milestones and acceptance |
| [B design outline](docs/planning/B_DESIGN_OUTLINE.md) | Proposed B deliverables, dependency gates, acceptance scenarios and open decisions |
| [B data and API contract](docs/architecture/B_DATA_AND_API_CONTRACT.md) | Proposed logical data model, review/task protocols, operations and synthetic examples |
| [B implementation technology record](docs/decisions/ADR-0002-b-review-implementation.md) | Local review implementation choices, PostgreSQL target and verification limits |
| [C runtime runbook](docs/runbooks/C_RUNTIME.md) | Web + worker + PostgreSQL startup, configuration, failure behaviour and checks |
| [Monitoring runbook](docs/runbooks/MONITORING.md) | Optional Prometheus metrics and Grafana system-status dashboard |
| [C task execution decision](docs/decisions/ADR-0003-c-task-execution.md) | Database-backed tasks, fenced serial worker, recovery and trade-offs (Accepted) |
| [Kubernetes runbook](docs/runbooks/K8S_RUNTIME.md) | The same Web + worker + PostgreSQL on minikube: build, secrets, private-repository token, demonstrations, reset |
| [Kubernetes deployment decision](docs/decisions/ADR-0004-kubernetes-deployment.md) | Why and how the PoC also runs on Kubernetes, alternatives and limits (Accepted) |
| [Runtime monitoring decision](docs/decisions/ADR-0006-runtime-monitoring.md) | Read-only metrics exporter with Prometheus and Grafana (Accepted) |
| [Selected documents decision](docs/decisions/ADR-0007-selected-documents.md) | Import of explicitly listed, versioned documents (Accepted) |
| [Checked answers decision](docs/decisions/ADR-0008-local-model-checked-answers.md) | A small local model answers, and a second call checks each statement (Accepted) |
| [Task-linked diagnostic logs decision](docs/decisions/ADR-0005-task-diagnostic-logs.md) | Standard-library structured logs (`text`/`json`), stages, events, exclusions and deferred observability tools (Accepted) |

The engineering package in `docs/` is the October version and stays unchanged, so its Architecture sheet has no drawing links. The [architecture views](docs/architecture/ARCHITECTURE.md) describe the implemented system. The final requirement status and results are in the project workbook submitted for the final defence and in [acceptance](docs/validation/ACCEPTANCE.md).

## Run A+B+C with a real model

To start from a new copy with the sample repository, use the [quick start](#quick-start-from-a-fresh-copy). This section analyses the history of this project itself. It needs a Git clone, because a ZIP file has no Git history. This checkout can also be the analysed source; no second program or source clone is required. This self-analysis example includes committed project/test records, which can produce maintenance-noise candidates; it is an execution example without an authored quality baseline. Run from its root with Docker Engine/Desktop and Compose available. The following profile requires Docker NVIDIA GPU access; CPU operation is described in the [runtime guide](docs/runbooks/C_RUNTIME.md).

Configure once:

~~~powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
~~~

Replace the password placeholder with a random hexadecimal value; PowerShell can generate one with `[guid]::NewGuid().ToString('N')`. Keep an existing database's password. To analyse this repository, set `SOURCE_REPO=.`, `SOURCE_CONFIG_ID=develop-ctx16384`, `SOURCE_REPO_ID=Project-Decision-Traceability-and-Evolution-System` and `SOURCE_BRANCH=develop`. A new clone has only `main`: create the local branch with `git branch develop origin/develop`, or set `SOURCE_BRANCH=main`. The example file selects real Ollama/Qwen, context 16384 and a 60-second polling interval. Compose loads `.env` on subsequent runs; existing shell environment variables take precedence. Keep credentials outside Git.

First startup, or after a runtime code update:

~~~powershell
docker compose -f compose.poc.yaml --profile nvidia build web
docker compose -f compose.poc.yaml --profile nvidia up -d --wait --no-build ollama-nvidia
docker compose -f compose.poc.yaml --profile nvidia exec ollama-nvidia ollama pull qwen3.5:4b-q4_K_M
docker compose -f compose.poc.yaml --profile nvidia up -d --wait --no-build
~~~

`web` and `worker` share the built image. Building it once avoids concurrent exports to the same image tag. The model pull reuses the existing model cache. Run only one Ollama instance using that cache/GPU at a time; stop a previous standalone A Ollama service before switching to this stack.

Open [http://127.0.0.1:8000](http://127.0.0.1:8000), then **Tasks**. With polling enabled the worker checks on startup, so work can appear before **Sync configured source** is clicked. **Refresh tasks** reads progress. Any candidates from completed units appear in **Review**; a successful unit can also yield none. Only human-approved records enter **History** and **Timeline**.

Before approval, check that cited text supports the actual claim and reason, preserves proposed/open status, and identifies a decision rather than routine record maintenance. Quote existence alone does not prove those semantics. Older configurations and merge commits can produce repeated proposals requiring explicit review.

Routine shutdown and resume preserve the containers, database, models and their existing configuration:

~~~powershell
docker compose -f compose.poc.yaml --profile nvidia stop
docker compose -f compose.poc.yaml --profile nvidia start
~~~

`start` resumes existing containers. To apply edited configuration or rebuilt code, use `up -d --wait --no-build` instead. Polling reads the local branch and does not fetch GitHub; pull source updates deliberately. Full configuration, model/context changes, failures and persistence are in the [runtime guide](docs/runbooks/C_RUNTIME.md).

## Try B alone with synthetic data

Requires Python 3.10+. From this repository root in PowerShell:

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m review_app demo
~~~

Open [the local review application](http://127.0.0.1:8000). Stop with Ctrl+C. This explicit demo command seeds three synthetic proposals and one successful empty analysis in `.local/review-demo.sqlite3`; rerunning it preserves saved reviews. It uses a declared demo reviewer and requires neither Docker nor an AI service. It is a local component demonstration, not the full three-runtime PoC. PostgreSQL setup and test instructions are in the [runbook](docs/runbooks/LOCAL_RUN.md).

## Use the extractor

Requires Python 3.8+ and Git on PATH; no third-party Python packages are required. The acceptance suite was checked with Python 3.10.11 and Git 2.47.1.windows.2.

From the repository root, replace the example paths and branch with an existing local source repository, its chosen ref, and an output directory that already exists:

~~~sh
python -B pipeline/extract_commits.py /path/to/source-repository --branch main --output /path/to/results/commits.json
~~~

Keep output outside the source repository. The extractor does not clone or poll a repository. Its Git commands read history; the caller controls where the JSON is written. The full PoC's read-only source boundary still needs integration verification.

The output contains repository path, selected ref, commit count, file lifecycles and commits. Each commit has its SHA, parents, author, source timestamp, message and file changes. Long diffs are explicitly truncated; selected lock/minified files retain status with diff_skipped. Binary content has no text diff.

Then build evidence records and change sets from that export (no AI involved):

~~~sh
python -B pipeline/build_units.py /path/to/results/commits.json --repo-id <source-id> --output /path/to/results/units.json
~~~

Records follow B's proposed EvidenceInput/ChangeSetInput shapes (contract 0.1). Commits sharing an explicit PR/issue reference form one change set, and every other commit forms its own. Grouping strategies are pluggable, so a similarity-based strategy can be added later. A change set says only which commits belong together, not whether they contain a decision.

Then propose decision candidates for each change set with a local model served by Ollama:

~~~sh
python -B pipeline/analyze_units.py /path/to/results/units.json --model qwen3.5:4b-q4_K_M --output /path/to/results/analyses.json
~~~

Analysis runs in small steps: per file, then per commit, then per change set. A documented reason must include a quote found in cited source text; otherwise the unit fails, and failures are never reported as empty results. This checks text presence, not whether the quote supports the proposed interpretation. Scripted-provider checks cover these guards; A's [Docker session](docs/memory/sessions/2026-10-25-a-docker.md) records the separate real run. The analysis result file contains completed or failed unit records; a completed record's `analysis` payload follows B's proposed `AnalysisInput` contract. Running this command does not import it into B's database.

The reconciled analyzer uses `a-prompts-v1.1` / `a-analyser-0.2`: candidate citations must point to captured available/truncated text, while binary/skipped/missing source records remain preserved. Synthetic A-to-B checks exercise actual B validation/storage, including reuse after a human review. A's 2026-10-25 measured standalone run used the earlier versions; the later integrated run above exercised the corrected versions on a different source. The historical resource figures below are not measurements of that later run.

To check a run against decisions a person listed by hand, fill in a ground-truth file such as the [demonstration template](docs/validation/ground_truth/git-CI-tutorial-LAIA.json) and score it. The shipped template contains only an ignored fictional example; it is not a completed quality baseline:

~~~sh
python -B pipeline/score_analysis.py /path/to/results/analyses.json docs/validation/ground_truth/git-CI-tutorial-LAIA.json
~~~

The script reads `units.json` from the same folder (or `--units`). It reports decisions found (partial if only some of their commits were analysed together), missed, wrong candidates, duplicates, invented reasons and reasons missed. A candidate matches a decision when they share a commit, so read the listed pairs; the score is an evaluation aid, not evidence.

Merge commits are compared with their first parent. The file-lifecycle heuristic tracks paths in traversal order and does not follow all rename/branch relationships; it is an observation aid. File removal alone does not prove a reversed decision. Reasons require explicit source evidence.

## Run the available checks

~~~sh
python -B -m unittest discover -s tests -p test_extract_commits.py -v
~~~

These seven extractor checks use isolated temporary Git repositories with synthetic commits and do not commit to this project. The A/B reconciliation checkpoint discovered 83 checks: 79 passed and four PostgreSQL-specific cases were skipped on SQLite; A's standard-library subset passed all 44. C's later recorded checkpoint includes 95 tests (95 passed on PostgreSQL; 91 passed/four skipped on SQLite). These are historical results, not a fresh test run during this documentation update. Use the installed development environment for full discovery; commands and revision boundaries are in [acceptance](docs/validation/ACCEPTANCE.md).

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -X utf8 scripts/verify_review_browser.py
.\.venv\Scripts\python.exe -B -X utf8 scripts/verify_workspace_browser.py
~~~

The browser check uses an installed Chrome/Edge browser headlessly, a disposable database and a temporary local server. It checks review actions, lost-response retry, stale-edit conflicts, original preservation, mobile layout and inert source text. It shuts down its server and browser. Restricted Windows environments need loopback access for these checks.

The workspace browser check additionally verifies timeline/questions/tasks using explicitly synthetic A/C adapters and checks normal unconnected behavior. Actual PostgreSQL checks without Docker are documented in the [runbook](docs/runbooks/LOCAL_RUN.md). Dependency versions are constrained by `constraints.txt`; the verified environment is Windows/Python 3.10.11, not a claim of cross-platform packaging verification.

The review-only [Compose harness](compose.review.yaml) was built and run on 2026-10-23 against the user's manually started Docker engine. To reproduce its isolated checks, run `.venv/Scripts/python.exe -u -B -X utf8 scripts/verify_review_docker.py`; it requires running Docker, Compose 2.24.4+ and installed Chrome/Edge. It removes only its disposable project resources and leaves Desktop running. This harness covers only the review application. Answers from the real model, backup and restore of the whole database, and the final acceptance were checked later, on 2026-12-15 and 2026-12-16; see [acceptance](docs/validation/ACCEPTANCE.md). No image publication is claimed. See the [runbook](docs/runbooks/LOCAL_RUN.md).

## Run Part A in Docker

`compose.analysis.yaml` runs the extract -> build -> analyse pipeline with Ollama in a container, using the `nvidia`, `amd` or `cpu` profile. Commands for PowerShell and bash, configuration and troubleshooting are in the [Part A Docker runbook](docs/runbooks/A_ANALYSIS_DOCKER.md). `scripts/analysis-up.sh` is a Linux/macOS shortcut that picks the profile automatically. A natively installed Ollama does not conflict on ports, but stop it while it has a model loaded (`ollama ps`), because it competes for GPU memory.

### Hardware requirements

Measured once, on 2026-10-25, on member A's laptop. These are observations from one machine, not guaranteed minimums.

| Item | Measured value |
| --- | --- |
| Setup | `nvidia` profile, `ollama/ollama:0.40.3`, `qwen3.5:4b-q4_K_M`, `num_ctx` 8192, demonstration repository (15 commits, 15 change sets) |
| Machine | GTX 1650 Max-Q (4096 MiB VRAM; Ollama reported 3.6 GiB usable), i7-1185G7, 15 GiB RAM, Arch Linux, driver 615.78.08 |
| Peak GPU memory | 2869 MiB in use (61 MiB before the run) |
| GPU/CPU split | The model did not fit on the GPU: `ollama ps` showed 65% GPU / 35% CPU throughout |
| Peak RAM | Ollama container 4.0 GiB; analyzer container under 20 MiB; host used RAM rose from 8.5 to 10.4 GiB |
| Time | 327 s in total: first change set 123 s (includes loading the model), the other 14 took 7-21 s each |
| Disk | Ollama image 9.4 GB unpacked (3.8 GB download), model volume 3.3 GB, analyzer image 0.3 GB |

The `amd` profile is provided but unverified. The later integrated NVIDIA run used Windows with an RTX 3070 Ti Laptop GPU (8 GiB) and context 16384; no comparable peak-resource measurements were captured. CPU/macOS performance and a portable minimum-memory requirement are not established by these observations.

## Working together

main holds stable releases; develop is the integration branch. Use a task branch, then a PR into develop, another member's review and applicable checks. Release promotion to main is separate. Do not commit or push directly to main or develop.

Use Conventional Commits such as docs(architecture): clarify source-time semantics or fix(import): preserve Unicode file paths. Reference actual issues/PRs where available. Issue/PR references are useful to the planned change-set grouping; commit type alone never establishes a decision.

The initial work was published and merged into develop through PR #1 at a8b4d58. The user explicitly waived the additional teammate-review requirement for that initialization only; later PRs retain the normal review policy. GitHub review protections, CI enforcement and deployment protections are not established by these documents.

Local history now also contains the initial work-plan merge at 8e3a933 (PR #2 in the recorded commit). Its message records a separate one-time exception for initial work allocation. This does not waive review for subsequent changes. The B requester has confirmed their role and authorized detailed design; the new B contracts remain proposed pending affected-member review. No new remote verification is implied.

## Working with AI

Give the assistant a confirmed identifying name/username and the task scope. Read AGENTS.md, this README, current state and relevant evidence. Example:

~~~text
My identifying name/GitHub username is <identity>.
Read AGENTS.md, README.md and the relevant project records.
Task: <specific objective>.
Allowed actions: <analysis, documentation, implementation or specific Git operations>.
Preserve unrelated work and record meaningful findings within that scope.
~~~

These files provide shared context when contributors and their assistants read them. They do not automatically synchronize separate chats or AI providers. For read-only work, report findings in chat without writing memory.

During authorized edits, keep a concise session record with decisions, changed paths, checks and remaining questions. Record known attribution and uncertainty. Full transcripts are optional; source exports must remain distinguishable from summaries.

## Course evidence

Maintain the chain from requirements and responsibilities through views, alternatives, criteria, implementation and validation. The final report should explain choices, failures, limitations and individual contributions using inspectable evidence. Current acceptance plans and diagrams do not establish a running system.

The PoC remains one repository, one branch, one host, Web/API, one worker and an independent database. Multi-repository correlation, live discussion connectors and product selection beyond demonstrated needs remain outside the present scope.
