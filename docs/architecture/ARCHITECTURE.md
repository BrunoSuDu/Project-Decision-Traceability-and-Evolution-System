# Architecture views

Status: Draft for team review, originally recorded 2026-10-23; implementation mapping reviewed 2026-10-29 against integrated `develop` at `8cde777`. These conceptual views include both implemented and intended paths; they do not establish formal architecture acceptance. Source: the Architecture and Responsibilities sheets of the [engineering package](../PL2_Engineering_Package_v2.1.xlsx).

| Path | Current implementation / boundary |
| --- | --- |
| Git acquisition -> grouping -> AI -> stored candidates | A's pipeline runs through C's worker into B; real NVIDIA/Qwen analysis completed 20/20 units on the named snapshot with context 16384 |
| Review, approved history and timeline | B's persistent Web/API; source/group time is not a verified decision date |
| Task execution, polling, configuration and packaging | C's database-backed serial worker, task/coverage service and `compose.poc.yaml`; Web/worker share `iacd-runtime:local`, PostgreSQL is separate |
| Discussion/selected-document import and approved-history AI answers | Intended paths, not connected production capabilities; answer edges below are marked as planned |

See the [runtime guide](../runbooks/C_RUNTIME.md) for actual configuration and execution limits. Its Python/relational/Docker implementation choices do not settle every product/criterion in the unchanged engineering workbook.

The unchanged workbook still marks drawing links pending. After review, an authorized workbook update can reference this file and its view headings.

## VIEW-CTX: Context View

Question: who uses the system, and which external sources/services cross its boundary?

```mermaid
flowchart LR
    User["Reviewer / User"]
    Git["Demonstration Git Repository<br/>Commits, diffs and selected text documents"]
    Exports["User-Supplied Discussion Exports<br/>Original URL or ID retained"]
    AI["External AI Service"]
    System["Decision History PoC"]
    User -->|"Review, questions, timeline and task actions"| System
    System -->|"Evidence-supported history and task status"| User
    User -->|"Optional supplied material"| Exports
    Exports -.->|"Read exported content (planned)"| System
    System -->|"Read-only history and document requests"| Git
    Git -->|"Source evidence and revisions"| System
    System -->|"Inference requests"| AI
    AI -->|"Candidate proposals; answers planned"| System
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
    AI["External AI Service"]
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
    Web -.->|"Question interface; real answerer pending"| Answer
    Records -.->|"Approved context for planned answerer"| Answer
    Answer -.->|"Grounded answer request (planned)"| AI
    AI -.->|"Answer text (planned)"| Answer
    Answer -.->|"Citations and coverage (planned)"| Web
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
- Answers include exact record/source revisions and newer detected/imported updates awaiting analysis or review.
- R-10 supplies runtime configuration and R-11 packages/starts the system; these support the complete flow.

## VIEW-DEP: Conceptual Deployment View

Question: where do the three runtime parts execute, and where is state retained?

```mermaid
flowchart LR
    Browser["User Browser"]
    Git["Demonstration Git Repository<br/>Read-only access"]
    AI["External AI Service"]
    Config["R-10 Runtime Configuration<br/>No source edits"]
    subgraph Host["One Host - Intended PoC"]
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
    Web -.->|"History-answer inference (planned)"| AI
    Config -.-> Web
    Config -.-> Worker
```

Web and worker share one application codebase with separate entry points. Task coordination uses persistent database records; no extra queue runtime is assumed. R-11 packages all three runtime parts and supplies documented startup.

Stored records and evidence remain accessible when AI is unavailable. Source repository access is read-only; credentials, local output paths and external service connections require explicit runtime configuration. Database persistence must survive runtime restarts.

The exact authentication boundary, network exposure, backup procedure and final products require team decisions and implementation evidence. One host and one worker are current scope limits.

## Review and decision links

- [ADR-0001](../decisions/ADR-0001-web-worker-separation.md) proposes rationale for the existing web/worker/database allocation.
- [Acceptance plan](../validation/ACCEPTANCE.md) separates historical component/scripted checks, integrated real-model execution and the remaining full PoC checks.
- [Open findings](../memory/OPEN_FINDINGS.md) records unresolved scope, source selection and operational questions.

VIEW-DATA remains an optional supporting view. It is not claimed complete by these three drawings.
