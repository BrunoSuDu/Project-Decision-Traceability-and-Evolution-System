# Current project state

Recorded checkpoint: 2026-10-23T15:11:25+01:00, Europe/London, before the second authorized local commit. This is a dated local handoff.
Requester identity: unconfirmed; the current chat authorized setup, selected code reuse and the two proposed local Conventional Commits.
Evidence: [setup session](sessions/2026-10-23-collaboration-setup.md), local Git reads and the [engineering package](../PL2_Engineering_Package_v2.1.xlsx).

## Purpose and scope

Build an evidence-supported project-decision history system for IACD 2026/2027. The PoC uses one small repository/branch, one host, a Web/API runtime, one worker and a separate database. Candidate extraction can produce zero results; review controls which records enter decision queries.

The workbook defines FR-01 through FR-10, NFR-01 through NFR-07, C-01/C-02, R-01 through R-11 and the view/technology IDs. FR-10 (multiple repositories) is Not Now.

## Verified local Git facts

- main, develop and local origin/main remain at e8db93bef6ace2dab5bf57f42903d1c4747fe6de. develop has no upstream.
- Current task branch: chore/project-bootstrap, created from develop while preserving all existing files.
- Verified local commit: aec64cc9fdea937f791822438a0d55f4a9d7a9c4, feat(import): add Git history extractor and acceptance checks. It contains the four pipeline files and tests/test_extract_commits.py.
- Local origin/bosscat snapshot: 0ae36f7b4b6acffb064bb2ed67eae62f00a35a4b.
- The user subsequently permitted useful files from that branch. Four pipeline files were read with git show and copied individually; no branch merge occurred.
- The 12 Markdown files and existing unchanged workbook are approved for the second local commit, docs: establish IACD project workflow and engineering records. That commit is pending at this pre-commit checkpoint.
- The task branch has no upstream. No push, remote branch creation, PR, merge or deployment was performed.
- A prior read-only git ls-remote --heads origin reported main and bosscat only; no remote develop was present at that observation. No fetch was performed. GitHub enforcement, CI and deployments remain unverified.

Final outcome verification after the second approved commit will be reported in chat and backfilled at the next authorized write session. No future commit hash or success is asserted here. Review/promotion into develop and publication remain separate authorized steps.

## Present implementation

| Component | Current evidence and boundary |
| --- | --- |
| Git-history extraction | Verified local commit aec64cc; reads commit metadata and per-file changes/diffs, writes JSON |
| File lifecycle observations | Added/deleted paths are reported; no inference of a decision or reason |
| Container packaging | Imported Dockerfile present; build and runtime not checked |
| Extractor acceptance | Seven standard-library tests passed locally after a Unicode path fix |
| Shared collaboration records | Entry points, memory rules, templates and session prepared for the approved documentation commit |
| Architecture | Three draft Mermaid views derived from the existing workbook |
| Decision rationale | ADR-0001 is Proposed; historical author/date and team acceptance remain unconfirmed |
| AI, Web/API, review, storage, worker, polling, timeline, chat | Planned; not implemented by this setup |
| Full application operations | Not verified; runbook documents the available extractor and pending work |

The pipeline is an initial acquisition tool, not the completed R-01 responsibility. Selected text-document ingestion and supplied discussion-export handling remain open.

## Validation

Command: python -B -X utf8 -m unittest discover -s tests -v.
Environment: Windows, Python 3.10.11, Git 2.47.1.windows.2.
Observed result: 7 tests passed. Tests create isolated temporary repositories, not project commits.

The first restricted attempt could not initialize temporary .git configuration. An approved environment retry exposed one Unicode path failure; after changing name/status parsing to NUL-delimited fields, all seven passed. This does not verify Docker, AI extraction, task processing or full PoC acceptance.

Documentation/link/source-preservation checks and working-tree observations are recorded in the setup session. Before committing, the extractor/test hashes matched the already tested version; no application code was changed or test result invented during commit preparation.

## Next work

1. Team-review the PoC scope, three architecture views and proposed ADR; name approvers and retain actual decision dates.
2. Update the workbook's pending drawing links only when a workbook edit is authorized.
3. Confirm a small demonstration repository/branch and representative evidence, including a genuine reason, an unknown reason and a non-decision change.
4. Review the extractor limitations and plan document ingestion before treating acquisition as complete.
5. Compare product choices against the workbook criteria; implement Web/API, worker and persistent storage incrementally.
6. Establish actual CI, PR protections and deployment verification through separately authorized work.

See [open findings](OPEN_FINDINGS.md), [acceptance](../validation/ACCEPTANCE.md) and the [runbook](../runbooks/LOCAL_RUN.md).
