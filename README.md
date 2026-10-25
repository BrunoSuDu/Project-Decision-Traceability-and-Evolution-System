# Project Decision Traceability and Evolution System

IACD 2026/2027 project: explain how project decisions evolve, with source evidence and human review.

The planned PoC reads one small repository and branch, groups explicitly related changes, extracts zero or more decision candidates, and lets a reviewer edit, approve or reject them. Approved history supports cited single-question answers and a source-time timeline. A single worker periodically detects updates and tracks import/analysis tasks.

## Current implementation

The repository contains an initial Python Git-history extractor, an evidence/change-set builder, a Dockerfile and standard-library acceptance checks. The extractor exports commit metadata, file changes, isolated diffs and added-then-deleted file observations. The builder turns these into evidence records and grouped change sets. Neither tool identifies project decisions or documented reasons.

The Web/API, AI extraction, review interface, database, task worker, polling, timeline and chat are planned. The full application has not been deployed. See the dated [project state](docs/memory/PROJECT_STATE.md) and [open findings](docs/memory/OPEN_FINDINGS.md).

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

The existing engineering workbook remains unchanged. Its Architecture sheet still has pending drawing links; the Markdown views are drafts for review before updating that register.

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

Analysis runs in small steps: per file, then per commit, then per change set. A documented reason must quote source text that appears verbatim in cited evidence; otherwise the unit fails, and failures are never reported as empty results. This has been tested only with scripted providers so far.

To check a run against decisions a person listed by hand, fill in a ground-truth file such as the [demonstration template](docs/validation/ground_truth/git-CI-tutorial-LAIA.json) and score it:

~~~sh
python -B pipeline/score_analysis.py /path/to/results/analyses.json docs/validation/ground_truth/git-CI-tutorial-LAIA.json
~~~

The script reads `units.json` from the same folder (or `--units`). It reports decisions found (partial if only some of their commits were analysed together), missed, wrong candidates, duplicates, invented reasons and reasons missed. A candidate matches a decision when they share a commit, so read the listed pairs; the score is an evaluation aid, not evidence.

Merge commits are compared with their first parent. The file-lifecycle heuristic tracks paths in traversal order and does not follow all rename/branch relationships; it is an observation aid. File removal alone does not prove a reversed decision. Reasons require explicit source evidence.

## Run the available checks

~~~sh
python -B -m unittest discover -s tests -v
~~~

The suite creates and removes isolated temporary Git repositories with synthetic commits; it does not commit to this project. It covers reference parsing, change-set grouping and B-shape conformance, as well as source metadata, modifications, rename paths, Unicode names, binary detection, skipped/truncated diffs, file lifecycles and CLI JSON export. Restricted environments may need permission to initialize those temporary repositories.

The Dockerfile is available for later build validation. No Docker build, image publication or container execution has been verified in this setup. Full application startup instructions will follow implementation; use the [runbook](docs/runbooks/LOCAL_RUN.md) for current scope.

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

The `amd` profile is provided but unverified. The `cpu` profile and Windows/macOS hosts have not been measured. Add a row when someone measures another setup.

## Working together

main holds stable releases; develop is the integration branch. Use a task branch, then a PR into develop, another member's review and applicable checks. Release promotion to main is separate. Do not commit or push directly to main or develop.

Use Conventional Commits such as docs(architecture): clarify source-time semantics or fix(import): preserve Unicode file paths. Reference actual issues/PRs where available. Issue/PR references are useful to the planned change-set grouping; commit type alone never establishes a decision.

The initial work was published and merged into develop through PR #1 at a8b4d58. The user explicitly waived the additional teammate-review requirement for that initialization only; later PRs retain the normal review policy. GitHub review protections, CI enforcement and deployment protections are not established by these documents.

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
