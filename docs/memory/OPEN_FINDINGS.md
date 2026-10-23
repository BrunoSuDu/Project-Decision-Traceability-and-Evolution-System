# Open findings

Checkpoint: 2026-10-23, Europe/London; refreshed after the user's manual Desktop startup and successful B Docker verification. Requester role B confirmed; identifying name/A/C identities remain unknown. Other owners are unassigned unless confirmed. Full PoC integration remains distinct from the verified B component.

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-01 | The workbook Architecture sheet still has pending drawing paths | Open; three Markdown view drafts now exist | Team review, then an authorized workbook update; unassigned |
| OF-02 | Both initial commits were published and integrated through PR #1 at a8b4d58 | Resolved under the user's explicit initialization-only review exception | Normal teammate review remains required for later PRs; see the session backfill |
| OF-03 | develop was published, configured with origin/develop and synchronized to the PR #1 merge | Resolved at the verified merge checkpoint | No further remote action performed during work-plan authoring |
| OF-04 | Four useful files were reused from local origin/bosscat; branch/team ownership is unconfirmed | Reuse authorized in current chat; integration limited to four files | Confirm attribution/team ownership before team-level acceptance; unassigned |
| OF-05 | B review/timeline/questions/task interfaces are implemented; real A/C services and full PoC are absent | Independent B component verified | Connect real services using the [handoff](../planning/B_TO_AC_HANDOFF.md); retain limited [acceptance evidence](../validation/ACCEPTANCE.md) |
| OF-06 | The PoC demonstration repository/branch is not selected in the available package | Open | Named small repository, branch, snapshot and representative history; unassigned |
| OF-07 | Extractor uses first-parent diffs; path-based lifecycle observations do not follow every rename/branch relationship | Known limitation | Assess against demonstration history; never infer a reversal or reason from file removal alone; unassigned |
| OF-08 | Actual B Dockerfile/Compose Web + PostgreSQL build/runtime now passed | Nine scenario groups verified after user manual startup | Extend to real C worker/A integration and source mounts; extractor image/full PoC still unverified; see [Docker session](sessions/2026-10-23-b-docker-verification.md) |
| OF-09 | GitHub review protections and CI enforcement are not established by Markdown policy | Unverified | Fresh service evidence and authorized configuration; unassigned |
| OF-10 | ADR-0001 rationale is a new proposal explaining an existing workbook structure | Proposed | Team decision with actual reviewer/date and alternatives; unassigned |
| OF-11 | Text-document/discussion ingestion, grouping and provenance need implementation | Open; FR-01/FR-02/NFR-05 | Source IDs, exact revisions, explicit grouping and missing-source cases; unassigned |
| OF-12 | Requester confirmed role B; identifying name/username, A/C identities and wider team adoption remain unconfirmed | Partially clarified | Confirm actual identities/approvers when recording contributions; do not infer them from Git/OS |
| OF-13 | The Portuguese work plan uses A/B/C placeholders; role B is now confirmed by the requester, but capacity, dates, source and final contracts remain open | Detailed B proposal now available; team agreement pending | Complete M0 in the [B outline](../planning/B_DESIGN_OUTLINE.md); B coordinates shared schema, A/C review their interfaces |
| OF-14 | Saved handoff lagged the work-plan commit/merge | Corrected in the current summary using local history | d2548d1 and 8e3a933 observed locally; no fresh remote status/review/CI claim; see [B session](sessions/2026-10-23-b-design-contracts.md) |
| OF-15 | B storage composes into caller transactions; task/coverage ports and key vectors ready, C lifecycle/storage still proposed | SQLite/PostgreSQL B component verified; shared integration open | A/C review concrete schemas/vectors, then implement task/fence/manifest/coverage writes and real services |
| OF-16 | Local declared identity and Python/SQLAlchemy stack implemented; integrated identity/exposure and team adoption open | Partially clarified; [ADR-0002](../decisions/ADR-0002-b-review-implementation.md) | B/C review identity, PostgreSQL behavior and deployment needs; dates/capacity unknown |
| OF-17 | Assistant launch reproduced OTel socket cleanup error; subsequent user manual launch of same version succeeded | Current engine healthy; exact launch-context/transient-state difference unknown | Failure logs retained, analytics socket recreated by successful startup; no quarantine/update/reset was applied; [diagnosis follow-up](../runbooks/DOCKER_STARTUP_DIAGNOSIS.md) |
| OF-18 | First flow used only SQLite; later native PostgreSQL 17.10 component checks now passed | B target-database gap addressed; deployment remains open | All 43 tests pass on PostgreSQL, including concurrency/recovery; final containers/worker/runtime reproduction still required for NFR-07 |
| OF-19 | Native Windows initdb misencoded the Unicode installation path | Test setup fixed and verified | Helper copies binaries into an ASCII temporary directory, runs hidden loopback cluster and removes the copy/data; see extension session |
| OF-20 | Question/task tests use labelled in-process substitutes; no actual A AI or C worker ran | Explicit integration boundary | Normal startup reports not connected; A/C supply real adapters and semantic/operational evidence |
| OF-21 | B schema v2 backup excludes future C tables/configuration; declared identity is local/demo | Open full-system integration work | B/C agree next migration, complete-schema recovery and intended identity/exposure before full runtime acceptance |
| OF-22 | Agent-context socket probe failed in Docker runtime directory; manual Desktop subsequently recreated its endpoint successfully | Earlier probe observation retained; permanent directory/data corruption not established | Deeper launch/token/transient-state explanation requires a dedicated comparison if it recurs; no repair is needed for current B test execution |

## Resolved in the setup

- OF-R01: Git quoted Unicode paths instead of retaining the original file name. Reproduced by an acceptance test; fixed with NUL-delimited name/status output and parsing. All seven extractor checks passed afterward. See the [session](sessions/2026-10-23-collaboration-setup.md). This closure concerns the tested Unicode case, not all possible path encodings or operating systems.

Append new findings and closure evidence as work proceeds. Retain old records through session/decision history rather than claiming planned remediation has occurred.
