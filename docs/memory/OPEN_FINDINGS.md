# Open findings

Checkpoint: 2026-10-23, Europe/London. Owners are unassigned unless explicitly confirmed. A proposed next action is not completed work.

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-01 | The workbook Architecture sheet still has pending drawing paths | Open; three Markdown view drafts now exist | Team review, then an authorized workbook update; unassigned |
| OF-02 | Setup has moved to chore/project-bootstrap; extractor commit aec64cc is verified; approved documentation commit is pending at the pre-commit checkpoint | Commit preparation in progress; integration review remains open | Verify the second commit, then publish/review only within later authorization; unassigned |
| OF-03 | develop is local only and has no upstream | Open | Publish and configure tracking only within an authorized push scope; unassigned |
| OF-04 | Four useful files were reused from local origin/bosscat; branch/team ownership is unconfirmed | Reuse authorized in current chat; integration limited to four files | Confirm attribution/team ownership before team-level acceptance; unassigned |
| OF-05 | Product implementation beyond initial Git extraction is absent | Open | Incremental implementation and requirement-linked evidence; unassigned |
| OF-06 | The PoC demonstration repository/branch is not selected in the available package | Open | Named small repository, branch, snapshot and representative history; unassigned |
| OF-07 | Extractor uses first-parent diffs; path-based lifecycle observations do not follow every rename/branch relationship | Known limitation | Assess against demonstration history; never infer a reversal or reason from file removal alone; unassigned |
| OF-08 | Dockerfile exists but image build, container operation and read-only source mount were not checked | Unverified | Authorized build/runtime checks and recorded environment; unassigned |
| OF-09 | GitHub review protections and CI enforcement are not established by Markdown policy | Unverified | Fresh service evidence and authorized configuration; unassigned |
| OF-10 | ADR-0001 rationale is a new proposal explaining an existing workbook structure | Proposed | Team decision with actual reviewer/date and alternatives; unassigned |
| OF-11 | Text-document/discussion ingestion, grouping and provenance need implementation | Open; FR-01/FR-02/NFR-05 | Source IDs, exact revisions, explicit grouping and missing-source cases; unassigned |
| OF-12 | Requester identity and wider team adoption were not explicitly confirmed in this chat | Unconfirmed | Confirm names/approvers when recording their contributions; unassigned |

## Resolved in the setup

- OF-R01: Git quoted Unicode paths instead of retaining the original file name. Reproduced by an acceptance test; fixed with NUL-delimited name/status output and parsing. All seven extractor checks passed afterward. See the [session](sessions/2026-10-23-collaboration-setup.md). This closure concerns the tested Unicode case, not all possible path encodings or operating systems.

Append new findings and closure evidence as work proceeds. Retain old records through session/decision history rather than claiming planned remediation has occurred.
