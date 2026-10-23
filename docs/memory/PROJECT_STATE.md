# Current project state

Recorded publication checkpoint: 2026-10-23T23:59:20+01:00, Europe/London, before the user-authorized feature-branch commit and push. See the [publication session](sessions/2026-10-23-b-publication.md). Implementation verification remains the 23:28:22 checkpoint: [Docker session](sessions/2026-10-23-b-docker-verification.md), earlier [diagnosis](sessions/2026-10-23-b-docker-diagnosis.md) and [independent B tests](sessions/2026-10-23-b-independent-completion.md).
Requester role B confirmed; identifying name remains unconfirmed. They asked to finish all currently independent B work before preparing A/C synchronization material, and have now explicitly authorized a Conventional Commit followed by a push. Local implementation, project-local dependency downloads and validation were performed. Commit/push outcomes are pending at this pre-publication checkpoint and will be reported in chat without an extra logging commit. No PR, merge, deployment or external teammate message is authorized/performed in this publication task.
Evidence: [setup history](sessions/2026-10-23-collaboration-setup.md), [B design](sessions/2026-10-23-b-design-contracts.md), [initial implementation](sessions/2026-10-23-b-review-implementation.md), [extension session](sessions/2026-10-23-b-independent-completion.md), actual files/tests and unchanged [engineering package](../PL2_Engineering_Package_v2.1.xlsx). A fresh `git ls-remote --heads` before publication found no same-named feature branch; remote develop/main still matched 8e3a933/e8db93b. No fetch, pull or merge was performed; primary documentation/dependency downloads are separate from Git service evidence.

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
- The older work-plan handoff stopped before publication. At this B intake, local history shows d2548d112322cd52d296059ba6be4f0216fb89e8 and the work-plan merge 8e3a933f1407daeae7df5d8f88f252a95af1bca2. Local develop and origin/develop point to 8e3a933; the working tree/index were clean and all tracked index flags were ordinary H entries.
- The 8e3a933 merge message records a separate user-authorized one-time exception for initial work allocation. This is local recorded provenance, not a new independent service check. Subsequent work still requires normal teammate review.
- Created local docs/b-design-contracts from 8e3a933 for the authorized design documentation. HEAD and develop remain unchanged. The new branch has no configured upstream; only local documentation changes are pending.
- For implementation, preserved the six pending design paths and created local feat/b-review-flow from the same HEAD. Intake contained 20 tracked and three untracked design/session files; captured their hashes before edits. No staging or commit.

The publication scope includes the design/review app plus timeline/questions/task ports, additive migration, backup/restore, canonical key proposal/vectors, generated contracts, constrained dependencies, A/C handoff and Docker verification. At this pre-commit checkpoint these remain local and unstaged/uncommitted on `feat/b-review-flow`, HEAD `8e3a933`; the authorized plan is `feat(review): add persistent decision review workspace`, then a non-forced push to the same-named origin branch with upstream tracking. Actual outcomes are deferred to chat and the next authorized memory refresh. Original Portuguese plan, workbook, architecture/ADR-0001, extractor/tests and prior sessions are preserved. Exact implementation scope is in the extension session. Runtime data, virtual environment, project-local PostgreSQL binaries and screenshots are ignored.

GitHub protections and production operation remain unverified. The assistant-launched Desktop retry failed at OTel socket cleanup, but the user then manually started the same Desktop 4.35.1 successfully. Engine 27.3.1 responded and the analytics socket was recreated at 22:20:12Z. The assistant applied no quarantine/update/reset. Earlier logs prove the failed cleanup condition, not permanent data corruption; exact launch-context/transient-state differences remain unproven. Actual B Docker image/Compose verification now passes nine groups with Linux Python 3.12.15/PostgreSQL 17.11. Owned test containers/network/volume and generated credentials were cleaned up, with the manually started Desktop left running. Earlier native PostgreSQL and PR observations remain separate evidence.

## Present implementation and documents

| Component | Evidence and boundary |
| --- | --- |
| Git-history extraction | Implemented in aec64cc; exports commit metadata and file changes/diffs as JSON |
| File lifecycle observations | Added/deleted paths are reported without inferring a decision or reason |
| Container packaging | Actual B Dockerfile/Compose build/startup/browser/recovery/persistence passed nine groups; extractor/full worker runtime pending |
| Extractor acceptance | Seven checks passed again within the expanded suite; extractor sources unchanged |
| B storage/API | review_app implements immutable source/analysis records, append-only versioned review and approved-only history |
| B Web | Review/evidence, approved history/timeline, cited-question interface, task/attempt/sync/retry interface and coverage display |
| Local persistence | SQLite demo/test adapter verified; explicit synthetic seeding preserves reviews; not an independent-server deployment |
| PostgreSQL target | Native 17.10 checks passed; container 17.11 review/recovery/recreation persistence also passed; production/full worker runtime pending |
| Schema/recovery | Additive v1 -> v2 migration, consistent B-schema logical backup and atomic empty-target restore verified |
| A/C adapters | Typed ports, exact citation validation, shared-transaction composition, key proposal/vectors and generated fixtures ready; real services absent |
| Collaboration records | Shared rules, navigation, memory and templates integrated in develop |
| Architecture | Three draft views; team review and workbook drawing links remain open |
| ADR-0001 | Proposed; PR integration does not establish architectural acceptance or historical rationale |
| Three-member work plan | [Portuguese plan](../planning/PLANO_TRABALHO_EQUIPA_PT.md) exists in local develop at 8e3a933; role B confirmed, remaining identities/capacity/contracts open |
| Detailed B design | [Outline](../planning/B_DESIGN_OUTLINE.md)/[contract](../architecture/B_DATA_AND_API_CONTRACT.md) include implemented-subset notes; C/coverage contracts still await integration review |
| ADR-0002 | [Implementation choices](../decisions/ADR-0002-b-review-implementation.md) recorded; team adoption pending, local slice verified within stated limits |
| Remaining PoC | Real A acquisition/AI, C task schema/worker/manifests/fencing/polling/coverage, full deployment and team reproduction pending |
| Full operation | Not verified; runbook and acceptance matrix describe planned evidence |

Independent B work is prepared, including the B side of B-D4. Full M1/M2/M3 still need real A/C integration. The [handoff](../planning/B_TO_AC_HANDOFF.md) states deliverables, remaining owners and order. Identities, capacity, dates, actual source, shared keys/task contracts and integrated identity/product choices remain open. No affected-member approval is invented.

## Validation boundary

Current check: 43 discovered tests, 39 passed and four PostgreSQL-specific cases skipped on SQLite. `scripts/verify_postgres.py` ran all 43 successfully on actual PostgreSQL 17.10, including cross-adapter recovery. Windows/Python 3.10.11; constrained installed dependencies and `pip check` passed. Extractor sources unchanged.

Both headless browser scripts passed, ten scenario groups each, with no JavaScript errors. This includes original review behavior, timeline, cited/invalid questions, task states/attempts, lost-response confirmation, mobile layout and normal unavailable A/C states. QA uses disposable SQLite and synthetic adapters, then shuts down its owned servers/browser. No real AI or worker ran.

The [acceptance matrix](../validation/ACCEPTANCE.md) now includes actual B Docker verification, without declaring full integration passed. Real worker/AI and NFR-07 remain unverified. Native PostgreSQL init initially failed on a Unicode installation path; its helper uses an ASCII temporary copy. Actual Docker verification used the existing Dockerfile/Compose and a unique disposable test project. Application source and the engineering workbook were unchanged.

Docker timeline: 22:08:52Z assistant launch -> 22:08:59Z OTel cleanup crash; 22:20:12Z user manual launch -> same-version healthy engine/new socket -> successful B container checks. Final raw evidence is under ignored `.local/iacd-b-verify-55e2ee369987/`. The earlier source ZIP remains the earlier checkpoint; the new reusable Docker helper and updated records are in the working tree. No image publication or production deployment occurred.

The original Portuguese plan and prior session history remain unchanged. New shared B documents use English under AGENTS.md; user-facing discussion is Chinese.

## Next work

1. Share the prepared [A/C handoff](../planning/B_TO_AC_HANDOFF.md); agree actual source/cases, concrete schemas/keys, task semantics, identity/exposure, capacity and deadlines.
2. A supplies real acquisition/grouping/analysis payloads and its answer adapter; B validates/maps them without changing original provenance.
3. C supplies task/manifest/fence/coverage schema/services and worker/polling. B/C add a versioned schema migration and atomic shared completion/coverage operations using the prepared transaction API.
4. Wire actual A/C services, then run real review/timeline/questions and unchanged/changed-source, failed/interrupted-worker and stale-attempt acceptance.
5. Extend the verified B Web/PostgreSQL package to the actual C worker/real A configuration, then verify full backup/restart/source-read-only behavior and another member's reproduction. Use the user's running engine; do not restart/repair Desktop unsolicited.
6. Record actual review decisions and workbook drawing registration within authorized scope; use normal teammate-reviewed PRs for any later authorized integration.

See the [work plan](../planning/PLANO_TRABALHO_EQUIPA_PT.md), [open findings](OPEN_FINDINGS.md), [acceptance](../validation/ACCEPTANCE.md) and [runbook](../runbooks/LOCAL_RUN.md).
