# Project Decision Traceability and Evolution System

IACD 2026/2027 project: explain how project decisions evolve, with source evidence and human review.

The planned PoC reads one small repository and branch, groups explicitly related changes, extracts zero or more decision candidates, and lets a reviewer edit, approve or reject them. Approved history supports cited single-question answers and a source-time timeline. A single worker periodically detects updates and tracks import/analysis tasks.

## Current implementation

The repository contains the initial Python Git-history extractor and B's first working review application. The extractor exports commit metadata, file changes, isolated diffs and added-then-deleted file observations; it does not identify project decisions or documented reasons.

The B application stores analyses/evidence, preserves original proposals and human changes, and provides review, approved history/timeline, a cited-question interface and task/coverage interfaces. Schema migration and logical backup/restore are implemented. SQLite, native PostgreSQL 17.10 and headless browser checks passed. The actual Dockerfile/Compose Web + PostgreSQL 17.11 harness also passed nine build/runtime/browser/recovery/persistence groups with Linux Python 3.12.15; see [acceptance](docs/validation/ACCEPTANCE.md). Real A acquisition/AI and C worker/polling/manifest services remain unconnected; normal startup shows this explicitly. Start with the [A/C handoff](docs/planning/B_TO_AC_HANDOFF.md), [integration guide](docs/runbooks/B_INTEGRATION.md), [project state](docs/memory/PROJECT_STATE.md) and [open findings](docs/memory/OPEN_FINDINGS.md).

Four pipeline files were imported selectively from the locally stored origin/bosscat commit [0ae36f7](https://github.com/BrunoSuDu/Project-Decision-Traceability-and-Evolution-System/commit/0ae36f7b4b6acffb064bb2ed67eae62f00a35a4b), with the requesting user's permission. The source branch was not merged. Its team ownership remains unconfirmed. Local adaptations fix Unicode file paths and describe file lifecycles without inferring decisions; see the [session record](docs/memory/sessions/2026-10-23-collaboration-setup.md).

## Project navigation

| Document | Purpose |
| --- | --- |
| [Shared AI instructions](AGENTS.md) | Scope, authorization, evidence and collaboration rules |
| [Engineering package](docs/PL2_Engineering_Package_v2.1.xlsx) | Requirements, responsibilities, architecture register and selection criteria |
| [Architecture](docs/architecture/ARCHITECTURE.md) | Context, Processing and Conceptual Deployment drafts |
| [Proposed worker decision](docs/decisions/ADR-0001-web-worker-separation.md) | An attributed proposed explanation of the existing runtime plan |
| [Decision template](docs/decisions/TEMPLATE.md) | Requirements, alternatives, rationale and verification |
| [Memory rules](docs/MEMORY_RULES.md) | Session recording, provenance and handoff |
| [Current state](docs/memory/PROJECT_STATE.md) | Dated implementation and Git observations |
| [Open findings](docs/memory/OPEN_FINDINGS.md) | Gaps, limitations and next validation |
| [Session template](docs/memory/sessions/TEMPLATE.md) | Concise records of authorized work |
| [Acceptance plan](docs/validation/ACCEPTANCE.md) | Requirement-linked checks and observed results |
| [Local operation](docs/runbooks/LOCAL_RUN.md) | Available extractor operation and future PoC runbook requirements |
| [Three-member work plan (Portuguese)](docs/planning/PLANO_TRABALHO_EQUIPA_PT.md) | Detailed A/B/C responsibilities, work packages, interfaces, milestones and acceptance |
| [B design outline](docs/planning/B_DESIGN_OUTLINE.md) | Proposed B deliverables, dependency gates, acceptance scenarios and open decisions |
| [B data and API contract](docs/architecture/B_DATA_AND_API_CONTRACT.md) | Proposed logical data model, review/task protocols, operations and synthetic examples |
| [B implementation technology record](docs/decisions/ADR-0002-b-review-implementation.md) | Local review implementation choices, PostgreSQL target and verification limits |

The existing engineering workbook remains unchanged. Its Architecture sheet still has pending drawing links; the Markdown views are drafts for review before updating that register.

## Try the review application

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

Merge commits are compared with their first parent. The file-lifecycle heuristic tracks paths in traversal order and does not follow all rename/branch relationships; it is an observation aid. File removal alone does not prove a reversed decision. Reasons require explicit source evidence.

## Run the available checks

~~~sh
python -B -m unittest discover -s tests -p test_extract_commits.py -v
~~~

These seven extractor checks use isolated temporary Git repositories with synthetic commits and do not commit to this project. For all 43 discovered checks, use the installed virtual environment; four PostgreSQL-specific cases are skipped on SQLite:

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -X utf8 scripts/verify_review_browser.py
.\.venv\Scripts\python.exe -B -X utf8 scripts/verify_workspace_browser.py
~~~

The browser check uses an installed Chrome/Edge browser headlessly, a disposable database and a temporary local server. It checks review actions, lost-response retry, stale-edit conflicts, original preservation, mobile layout and inert source text. It shuts down its server and browser. Restricted Windows environments need loopback access for these checks.

The workspace browser check additionally verifies timeline/questions/tasks using explicitly synthetic A/C adapters and checks normal unconnected behavior. Actual PostgreSQL checks without Docker are documented in the [runbook](docs/runbooks/LOCAL_RUN.md). Dependency versions are constrained by `constraints.txt`; the verified environment is Windows/Python 3.10.11, not a claim of cross-platform packaging verification.

The review-only [Compose harness](compose.review.yaml) has been built and run against the user's manually started Docker engine. To reproduce its isolated checks, run `.venv/Scripts/python.exe -u -B -X utf8 scripts/verify_review_docker.py`; it requires running Docker, Compose 2.24.4+ and installed Chrome/Edge. It removes only its disposable project resources and leaves Desktop running. The extractor image and complete Web/worker/database operation remain unverified; no image was published. See the [runbook](docs/runbooks/LOCAL_RUN.md).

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
