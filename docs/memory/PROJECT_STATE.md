# Current project state

## Checkpoint 2026-10-25T20:36:48+00:00 (member A, feat/a-evidence-analysis)

Committed and pushed 31a07a3 (the Docker setup). Since then, uncommitted: an empty ground-truth template for the demonstration repository and `pipeline/score_analysis.py`, which scores analyses.json against it (found, missed, wrong, duplicates, invented reasons); 43 checks passed. The real ground truth is still to be written by A. A-OF-09: single-commit grouping hides the #5/#6 reversal from the model. See the [session](sessions/2026-10-25-a-scoring.md).

## Checkpoint 2026-10-25T17:20:50+00:00 (member A, feat/a-evidence-analysis)

Committed and pushed f2af075 (the LLM step). Since then, uncommitted: the Part A Docker setup (`compose.analysis.yaml`, nvidia/amd/cpu profiles, `scripts/analysis-up.sh`, runbook). It has been verified on A's laptop: tests pass in Docker without a GPU, and one real nvidia run on the demo repository completed 15/15 units in 327 s. Analysis recall looks low (A-OF-07). See the [session](sessions/2026-10-25-a-docker.md).

## Checkpoint 2026-10-25T16:17:23+00:00 (member A, feat/a-evidence-analysis)

Committed and pushed e475cb6 (the builder). Since then, uncommitted: `pipeline/analyze_units.py`, a pluggable LLM step (file -> commit -> group) with fake and Ollama providers, which emits B's AnalysisInput or an explicit failure; 34 checks passed, and no real Ollama call has been made. A's laptop has a GTX 1650 Max-Q with 4 GB, Docker GPU access works, and native Ollama 0.40.4 is running. See the [session](sessions/2026-10-25-a-llm-step.md) and A-OF-04 to A-OF-06.

## Checkpoint 2026-10-25T15:47:28+00:00 (member A, feat/a-evidence-analysis)

Requester: BossCat9099, who says they are member A; the username is as they gave it. Added `pipeline/build_units.py`, which turns extractor output into B-shaped evidence and change-set records with pluggable grouping. The extractor now records its settings and head revision. 18 standard-library checks passed on Linux. Proposed demonstration source: `git-CI-tutorial-LAIA` main @ 0c2d008, which gives 15 single-commit change sets and 37 evidence records. The work is uncommitted, nothing is staged, and the base is 8e3a933. B's review-flow work exists only on origin/feat/b-review-flow (4d46893) and is not merged here. See the [session](sessions/2026-10-25-a-evidence-units.md) and A-OF-01 to A-OF-03. The earlier checkpoint below is kept as recorded.

Recorded checkpoint: 2026-10-23T19:56:19+01:00, Europe/London, before the authorized work-plan commit and push.
Requester identity: unconfirmed. The user now authorizes committing the pending work using Conventional Commits and pushing the task branch. This does not authorize PR creation or integration into develop/main.
Evidence: the [session history](sessions/2026-10-23-collaboration-setup.md), local Git/files, the [engineering package](../PL2_Engineering_Package_v2.1.xlsx), and the previously verified [PR #1](https://github.com/BrunoSuDu/Project-Decision-Traceability-and-Evolution-System/pull/1).

## Purpose and scope

Build an evidence-supported project-decision history system for IACD 2026/2027. The PoC uses one small repository/branch, one host, a Web/API runtime, one worker and a separate database. Analysis can produce zero candidates; review controls which decisions enter history queries.

The engineering package defines FR-01 through FR-10, NFR-01 through NFR-07, C-01/C-02, R-01 through R-11 and view/technology IDs. FR-10, multiple repositories, is Not Now.

## Verified Git and integration facts

- Feature commit: aec64cc9fdea937f791822438a0d55f4a9d7a9c4, containing four pipeline files and the acceptance-test file.
- Documentation commit: 7af26e76748485c56c511bdd9e5b69e8a6c4c218, containing 12 Markdown documents and the existing unchanged engineering workbook.
- Both were published on chore/project-bootstrap; matching remote heads and tracking were verified.
- develop was published from the original main baseline, then PR #1 integrated the two commits.
- PR #1 merged at 2026-10-23T14:29:42Z into a8b4d5886527799aae5d308186334c913fe910d0. Its tree matched the approved task-branch tree.
- The user explicitly authorized a one-time initialization exception to additional teammate review. No teammate approval is claimed; subsequent changes retain the standing review policy.
- Local develop was fast-forwarded to origin/develop at a8b4d58 and the working tree was verified clean.
- main remained at e8db93bef6ace2dab5bf57f42903d1c4747fe6de in local and last verified remote observations.
- Source snapshot origin/bosscat remains at 0ae36f7b4b6acffb064bb2ed67eae62f00a35a4b; four selected files were reused, not its branch history.
- At this documentation intake, local develop and origin/develop matched a8b4d58, with no tracked, staged or untracked changes.
- Created local docs/team-work-plan from that checkpoint. Current additions/edits are limited to the Portuguese plan, README navigation and refreshed state/findings/session records. They are not staged, committed or pushed.

At the current pre-commit inspection, docs/team-work-plan still points to a8b4d58, has no upstream, and contains exactly the five intended documentation paths. The index is empty and all tracked index flags are ordinary H entries. The proposed commit is docs(planning): add detailed Portuguese team work plan, followed by a non-forced push to the same-named origin branch with upstream tracking. Both outcomes are pending at this dated checkpoint; report their actual results in chat after execution.

No fresh remote query or service execution is implied by this documentation checkpoint. GitHub protections and operational deployment remain unverified. PR #1 had no registered CI checks/statuses at its merge; local extractor checks are separate evidence.

## Present implementation and documents

| Component | Evidence and boundary |
| --- | --- |
| Git-history extraction | Implemented in aec64cc; exports commit metadata and file changes/diffs as JSON |
| File lifecycle observations | Added/deleted paths are reported without inferring a decision or reason |
| Container packaging | Dockerfile exists; image build/runtime not checked |
| Extractor acceptance | Seven checks previously passed; application code is unchanged by this documentation task |
| Collaboration records | Shared rules, navigation, memory and templates integrated in develop |
| Architecture | Three draft views; team review and workbook drawing links remain open |
| ADR-0001 | Proposed; PR integration does not establish architectural acceptance or historical rationale |
| Three-member work plan | New [Portuguese proposal](../planning/PLANO_TRABALHO_EQUIPA_PT.md): A for evidence/AI, B for storage/Web/review, C for worker/operations |
| Remaining PoC | AI extraction, selected-document/discussion ingestion, review Web, database, worker, polling, timeline and chat remain unimplemented |
| Full operation | Not verified; runbook and acceptance matrix describe planned evidence |

The A/B/C plan contains 18 work packages and milestones M0-M4. Names, availability, dates, demonstration source, final contracts and products remain for team confirmation. Writing the plan does not establish implementation or nominal assignment.

## Validation boundary

Previous code check: python -B -X utf8 -m unittest discover -s tests -v, 7 passed on Windows, Python 3.10.11, Git 2.47.1.windows.2.

This concerns the extractor, not Docker, AI, worker processing or the full PoC. Repeating it is unnecessary for documentation-only work while code remains unchanged.

Documentation, link, traceability, language, preservation and status checks are recorded in the current session appendix.

The subsequent Chinese translation was printed in chat only, without creating another file or editing the Portuguese plan. Current preparation preserves the Portuguese deliverable and limits record updates to this authorization and verification.

## Next work

1. Assign confirmed names to A/B/C; agree availability and actual course deadlines.
2. Complete M0: demonstration source/cases, shared contracts, identities, transaction boundaries and architecture review.
3. Evaluate minimum implementation products against existing criteria and record the rationale.
4. Build M1: evidence acquisition/grouping, candidate analysis, minimal persistence/review and serial task execution.
5. Add timeline, cited questions, update detection and operational checks in later milestones.
6. Update workbook drawing links only within authorized workbook-edit scope.
7. Apply normal task-branch review to subsequent PRs; the initialization-only exception has ended.

See the [work plan](../planning/PLANO_TRABALHO_EQUIPA_PT.md), [open findings](OPEN_FINDINGS.md), [acceptance](../validation/ACCEPTANCE.md) and [runbook](../runbooks/LOCAL_RUN.md).
