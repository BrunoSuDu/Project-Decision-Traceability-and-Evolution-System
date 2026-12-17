# Architecture views

Status: views of the implemented system, updated 2026-12-17 for `develop` at `a5b2922`. First recorded 2026-10-23 as a draft; the earlier mapping of 2026-10-29 (`8cde777`) is in the Git history. Only the import of discussion exports is not implemented; its edge is marked. The main design decisions are in [ADR-0001 to ADR-0008](../decisions/), accepted by the three members on 2026-12-16. Original source: the Architecture and Responsibilities sheets of the [engineering package](../PL2_Engineering_Package_v2.1.xlsx); the submitted project workbook has the final version of these sheets.

| Path | Current implementation / boundary |
| --- | --- |
| Git acquisition -> grouping -> AI -> stored candidates | A's pipeline runs through C's worker into B; tested with the real local model. An update reads only new commits |
| Review, approved history and timeline | B's persistent Web/API with a list and a map of decisions; source/group time is not a verified decision date |
| Task execution, polling, configuration and packaging | C's database-backed serial worker, task/coverage service and `compose.poc.yaml`; Web and worker share one image, PostgreSQL is separate. [Kubernetes](../runbooks/K8S_RUNTIME.md) is a second deployment |
| Selected versioned documents | Implemented: `SOURCE_DOCUMENTS` lists the files ([ADR-0007](../decisions/ADR-0007-selected-documents.md)) |
| Answers from approved decisions | Implemented: the local model answers and a second call checks each statement ([ADR-0008](../decisions/ADR-0008-local-model-checked-answers.md)); an answer can still be wrong |
| Running state | Optional read-only exporter with Prometheus and Grafana ([monitoring](../runbooks/MONITORING.md)) |
| Discussion exports | Not implemented (FR-01 is partly satisfied) |

See the [runtime guide](../runbooks/C_RUNTIME.md) for actual configuration and execution limits.

## VIEW-CTX: Context View

Question: who uses the system, and which external sources/services cross its boundary?

```mermaid
flowchart LR
    User["Reviewer / User"]
    Git["Demonstration Git Repository<br/>Commits, diffs and selected text documents"]
    Exports["User-Supplied Discussion Exports<br/>Original URL or ID retained"]
    AI["Local AI Service<br/>Ollama"]
    System["Decision History PoC"]
    User -->|"Review, questions, timeline and task actions"| System
    System -->|"Evidence-supported history and task status"| User
    User -->|"Optional supplied material"| Exports
    Exports -.->|"Read exported content (not implemented)"| System
    System -->|"Read-only history and document requests"| Git
    Git -->|"Source evidence and revisions"| System
    System -->|"Inference requests"| AI
    AI -->|"Candidate proposals and answers"| System
```

The system is one black box. Internal runtimes and storage are deferred to VIEW-DEP. No live discussion-platform connector or source write-back is required. Trace: R-01, R-03, R-04, R-06, R-09; FR-01/FR-04/FR-06/FR-09 and C-01/C-02.

## VIEW-PROC: Processing View

Question: how do import, analysis, review, chat and updates collaborate?

```mermaid
flowchart TB
    Sources["Configured history and selected source material"]
    Web["R-09 Present the Web Interface"]
    Poll["R-07 Detect Repository Updates"]
    Tasks[("R-05 Persistent Task Records")]
    Runner["R-08 Run and Track Tasks<br/>One serial worker"]
    Acquire["R-01 Acquire Project Evidence"]
    Group["R-02 Group Related Changes<br/>Explicit PR or issue references"]
    Extract["R-03 Extract Candidate Decisions<br/>Zero or more per change set"]
    Records[("R-05 Persistent Evidence, Results and Run Metadata")]
    Review["R-04 Review Candidate Decisions<br/>Edit, approve or reject"]
    Answer["R-06 Retrieve and Answer<br/>Approved history and version coverage"]
    AI["Local AI Service<br/>Ollama"]
    Sources -->|"New branch revision"| Poll
    Poll -->|"Queue unseen change batch once"| Tasks
    Web -->|"Manual sync or retry of failed task"| Tasks
    Tasks -->|"Claim queued task"| Runner
    Runner --> Acquire
    Sources -->|"Original content and source identifiers"| Acquire
    Acquire --> Group
    Group --> Extract
    Extract -->|"Inference request"| AI
    AI -->|"Structured proposals"| Extract
    Extract -->|"Save result and completion atomically"| Records
    Runner -->|"Queued, Running, Completed or Failed"| Tasks
    Web -->|"Candidate edits and review"| Review
    Records -->|"Original proposals and evidence"| Review
    Review -->|"Preserve original plus review edits and status"| Records
    Web -->|"Question"| Answer
    Records -->|"Approved decisions and evidence"| Answer
    Answer -->|"Answer request, then check request"| AI
    AI -->|"Statements and check result"| Answer
    Answer -->|"Checked answer with citations and coverage"| Web
    Records -->|"Approved source-time timeline"| Web
```

Trace and invariants:

- R-01 -> R-02 -> R-03 -> R-05 is the analysis path run by R-08.
- Group commits only by explicit shared PR/issue references within the analysis batch; an unlinked commit forms its own change set. A group is not necessarily one decision.
- Completed processing may yield zero candidates. Store each result and its completion marker together, retaining a stable source/configuration analysis key.
- R-07 compares the local configured branch with saved detection/processing state; it does not fetch remote changes. Unchanged input/configuration creates no duplicate model work; failed tasks await manual retry under unchanged analysis settings.
- On worker startup, leftover Running tasks become Failed with an interruption message. Retry preserves completed results and approved edits.
- Review preserves original AI content and later human additions with separate provenance. Only approved decisions enter history answers/timeline.
- The timeline uses the earliest linked commit timestamp; review time is separate. Neither is a verified decision date.
- Each answer statement is checked in a second model call, and unsupported statements are removed. If none is left, the answer is "insufficient evidence".
- Answers include exact record/source revisions and newer detected/imported updates awaiting analysis or review.
- R-10 supplies runtime configuration and R-11 packages/starts the system; these support the complete flow.

## VIEW-DEP: Conceptual Deployment View

Question: where do the three runtime parts execute, and where is state retained?

```mermaid
flowchart LR
    Browser["User Browser"]
    Git["Demonstration Git Repository<br/>Read-only access"]
    AI["Local AI Service<br/>Ollama"]
    Config["R-10 Runtime Configuration<br/>No source edits"]
    subgraph Host["One Host"]
        Web["Web/API Runtime<br/>R-04, R-06, R-09"]
        Worker["Single Worker Runtime<br/>R-01, R-02, R-03, R-07, R-08"]
        DB[("Independent Database<br/>R-05 Evidence, Reviews, Runs and Tasks")]
        Web -->|"Queries, reviews and queued task records"| DB
        Worker -->|"Claim tasks and persist results"| DB
    end
    Browser -->|"Web interaction"| Web
    Web -->|"History responses and task status"| Browser
    Worker -->|"Read history and detect updates"| Git
    Worker -->|"Candidate inference"| AI
    Web -->|"Answer and check requests"| AI
    Config -.-> Web
    Config -.-> Worker
```

Web and worker share one application codebase with separate entry points. Task coordination uses persistent database records; no extra queue runtime is assumed. R-11 packages all three runtime parts and supplies documented startup.

Stored records and evidence remain accessible when AI is unavailable. Source repository access is read-only; credentials, local output paths and external service connections require explicit runtime configuration. Database persistence must survive runtime restarts.

There is no login: the reviewer's name is declared, and Docker Compose publishes the Web/API only on `127.0.0.1`. `scripts/full_backup.py` saves and restores the whole database. One host and one worker are current scope limits. Optional monitoring (a read-only exporter, Prometheus and Grafana) is not drawn.

## Review and decision links

- [ADR-0001](../decisions/ADR-0001-web-worker-separation.md) explains the web/worker/database allocation.
- [Acceptance plan](../validation/ACCEPTANCE.md) records the final status of each requirement and the evidence.
- [Open findings](../memory/OPEN_FINDINGS.md) records unresolved scope, source selection and operational questions.

VIEW-DATA, the supporting data view, is in the [data and API contract](B_DATA_AND_API_CONTRACT.md), section 2.
