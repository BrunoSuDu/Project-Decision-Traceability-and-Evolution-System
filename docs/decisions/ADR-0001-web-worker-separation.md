# ADR-0001: Separate web interaction from background analysis

## Summary, 2026-12-15

- **Decision:** the Web/API and the background analysis run as separate processes. They exchange data only through PostgreSQL.
- **Why:** an analysis takes seconds to minutes and can fail. People must still be able to read and review decisions.
- **Cost:** we must handle an interrupted worker ourselves, and one host has no failover.
- **Current state:** implemented in `develop` at 878a3a0; interruption, restart and setup on a second computer were tested. Accepted by the three members on 2026-12-16. The sections below are the original record, with outdated points corrected.

## Record and provenance

- Status: Accepted on 2026-12-16; Proposed before that.
- Accepted by and when: Bruno Su Du, Amine Khalfallah and David Fernandes, 2026-12-16. Evidence: Bruno Su Du reported the agreement of all three members in chat; there is no separate written confirmation from each member ([session](../memory/sessions/2026-12-17-decision-acceptance.md)).
- Recorded: 2026-10-23, Europe/London, during the authorized collaboration setup.
- Proposed rationale: assistant-authored explanation for team review.
- Requester identity: unconfirmed.
- Original architecture decision date/author: Unknown from the available package.
- At the recorded 2026-10-23 setup: implementation was planned; that setup did not implement Web/API or worker/database.
- At that setup: runtime verification was planned; extractor checks did not validate separation.

Source: the [engineering package](../PL2_Engineering_Package_v2.1.xlsx), Architecture row VIEW-DEP, Responsibilities R-07/R-08/R-11 and Tech Selection TN-06/TN-08. The workbook already describes Web/API, one worker and an independent database on one host. This record proposes an explanation of that structure; it does not assert a recovered historical rationale.

Current implementation mapping, 2026-10-29: integrated `develop` at `8cde777` implements separate Web/worker processes with PostgreSQL and C's task service. The real-model run exercised analysis-to-storage; complete acceptance remains separate. [ADR-0003](ADR-0003-c-task-execution.md), the [runtime guide](../runbooks/C_RUNTIME.md) and [acceptance plan](../validation/ACCEPTANCE.md) describe the later implementation/verification scopes. This does not change this ADR's Proposed status or establish its original author/date.

## Context and traceability

A reviewer needs responsive access to records while repository import and AI analysis may take time or fail. New revisions need automatic detection, visible task status and recoverable execution.

- Requirements: FR-08, FR-09, NFR-01, NFR-02, NFR-03, NFR-04, NFR-07.
- Responsibilities: R-01/R-02/R-03/R-07/R-08 in worker; R-04/R-06/R-09 in Web/API; R-05 in persistent storage; R-10/R-11 configure and start them.
- Views: VIEW-PROC and VIEW-DEP in [Architecture](../architecture/ARCHITECTURE.md).
- Criteria: TN-04/SC-04, TN-06/SC-06 and TN-08/SC-08.

## Alternatives

| Option | Benefits | Costs and risks | Evaluation |
| --- | --- | --- | --- |
| Run import/analysis inside web requests | Fewer runtime entry points | Long requests, request-bound failures and awkward recovery | Compare against review responsiveness and retry requirements |
| One codebase, separate web and serial worker, database task records | Separates interaction/execution; keeps task state durable | Worker lifecycle and interruption handling must be implemented | Proposed within current PoC scope |
| External queue and multiple workers | Supports additional concurrency | Adds runtime and coordination complexity beyond the current single-worker scope | Revisit only with a demonstrated need |

These are design arguments, not measured results.

## Proposal and consequences

Retain the workbook's three-runtime allocation. Use database-backed task records and one worker; preserve evidence, results and completion state atomically. The Web/API handles browsing, review, timeline, questions and task actions.

A long-running task should not prevent record browsing. Failed/interrupted tasks expose an error and manual retry. Worker startup marks leftover Running tasks Failed. Stable analysis keys prevent repeated completed work from duplicating records or overwriting approved edits.

One worker and one host limit concurrency and availability. Revisit if the demonstrated workload requires parallel analysis, host-failure tolerance or operational separation beyond this PoC.

## Planned validation

Update, 2026-12-15: checks 2 to 5 passed on the final version (AC-13, AC-12, AC-14 and AC-17 in [acceptance](../validation/ACCEPTANCE.md#final-acceptance-status-2026-12-15-europelondon)). For check 1, the Web/API answered requests for task progress during an analysis, and stored decisions stayed readable while the worker was stopped. Review work during a running analysis was not recorded as a separate test.

Use AC-08, AC-09 and AC-11 through AC-17 in the [acceptance plan](../validation/ACCEPTANCE.md). In particular:

1. Browse/review while an analysis task is running.
2. Interrupt and restart the worker; inspect failure state and retry it.
3. Repeat the same source/configuration; verify record counts and approved edits.
4. Disable AI; verify saved evidence remains viewable.
5. Ask another member to start all three parts from documented configuration.

None of these runtime checks had run at the original setup checkpoint. Later component/scripted checks and real analysis execution are distinguished in the linked acceptance plan. Formal architecture acceptance still requires team review; implementation or authorization to edit documentation is not that acceptance.
