# Session: 2026-12-15, local integration and NFR measurements

## Attribution and scope

- Recorded at, timezone: 2026-12-15, Europe/London.
- Requester: Unconfirmed in chat.
- Contributors / assistant: Claude Code (Opus 5.5) merged, wrote the script, ran the measurements and recorded them.
- User objective and allowed actions: merge the open branches locally and take the NFR measurements.
- Explicit exclusions: no push, no PR change; the source worktrees and older containers were not changed.
- Relevant IDs: NFR-02, NFR-03, NFR-04, AC-12, AC-13.

## Actions and outcomes

| Action | Result |
| --- | --- |
| Merge | Two branches merged; logs and monitoring applied as patches and committed locally. Conflicts only in appended document sections |
| Tests | 143 on SQLite (4 PostgreSQL-only skipped); 143 of 143 on a temporary PostgreSQL 17 |
| First interruption run | Stopped before any trial: the script reused fixture file names from the pilot, so Git had nothing to commit. Names now include a run ID |
| Planning-phase set | 20 of 20 recovered, but every kill fell in planning, not in analysis |
| Analysis-phase set | Kill time counted from the frozen plan: 18 of 18 recovered, 2 finished first |
| Reuse sets | 20 repeats scripted, 10 repeats with the real model: no change, no duplicate |
| Real-model first analysis | 26 units in 14 min 46 s, 27 pending candidates, 9 units without a candidate |

## Open

- The candidates are unreviewed. Precision and recall need the ground truth, which is still empty.
- OF-35 did not recur in this run (477 model calls). Planning time is OF-36.
- The script approved three and rejected one synthetic candidate on a disposable stack as test data. No decision of the real project was reviewed by the assistant.
