# Session: B Docker verification using the user's running Desktop

## Attribution and scope

- Requester: role B confirmed; identifying name remains unconfirmed. Assistant authored/executed the checks and documentation.
- User stated that earlier Desktop launches were by the assistant, that Desktop was now manually started, and asked to retry. The agent used that running engine; no Desktop start/restart/stop or host repair was performed in this session.
- Final run: 2026-10-23T23:27:45.874578+01:00–23:28:22.258993+01:00, Europe/London. Initial healthy-engine check was at approximately 22:21Z.
- Scope: actual B Dockerfile/Compose build, isolated synthetic Web/PostgreSQL execution, browser/recovery/recreation persistence and cleanup; update current evidence and the earlier diagnosis. No real ingestion, AI, C worker or production deployment.
- Trace: FR-04/05/07 and NFR-01/02/03/04/05 -> R-04/R-05/R-09 -> VIEW-PROC/VIEW-DEP -> TN-03/SC-03, TN-04/SC-04 and implementation ADR-0002 -> current working tree/image -> component AC-04/05/07/11/12/13/14/15 evidence. Supports packaging for NFR-07 but does not pass full three-runtime reproduction.

## Baseline and changed interpretation

Reused `feat/b-review-flow`, HEAD `8e3a933f1407daeae7df5d8f88f252a95af1bca2`; no staging/upstream/remote changes. Captured hashes for all 67 intake Git-visible files before source/document edits. Existing implementation/workbook/plans and pending work were preserved.

The manually started engine returned Docker Desktop 4.35.1 / Engine 27.3.1 and no running containers at intake. Backend processes started at approximately 22:20:12Z and the analytics socket last-write time was now 22:20:12.6529157Z. The installed version was unchanged from the failed assistant-launched attempt. No runtime-directory quarantine, reset, settings change, socket deletion or upgrade was applied by the assistant between these observations.

This is new evidence that limits the earlier interpretation: logs establish that OTel socket cleanup failed in that earlier attempt, but not permanent data corruption or a mandatory upgrade. A launch-context or transient-state difference is plausible, not proven. The [diagnosis](../../runbooks/DOCKER_STARTUP_DIAGNOSIS.md) now leads with this successful follow-up, and its prior session received an append-only observation. No claim is made that the exact underlying startup bug is fixed for every future launch.

## Actual implementation and test procedure

Added `scripts/verify_review_docker.py`. It uses the existing root Dockerfile and `compose.review.yaml`, not a substitute application image. It requires an already-running engine, Compose 2.24.4+ and installed headless Chrome/Edge. The temporary override only replaces Web port publishing with a random loopback port. Unique `iacd-b-verify-*` project/volume names are checked for collisions; no pre-existing user resources are reused. The real `.env` is not read, and generated test credentials are excluded from evidence logs and deleted after cleanup.

| Group | Observed result |
| --- | --- |
| Build | Linux Web image built from existing Dockerfile, constrained dependencies and unchanged application source |
| Startup | Actual PostgreSQL and Web start; health reports PostgreSQL adapter; new database stays empty until explicit seed |
| Seed | Three synthetic candidates and four completed analyses, including a zero-result run |
| Save/retry/conflict | Save stays pending; exact mutation retry returns same receipt; stale edit returns 409 |
| Review/history/timeline | Approve/reject and original-versus-reviewer provenance work; approved-only history/timeline, unknown source time last |
| Real unconnected services | Questions/tasks return honest unavailable results; coverage unknown count stays null |
| Browser | Container-served UI, approved history/timeline, mobile layout and disabled unconnected task actions pass; zero JS page errors |
| Recovery | Container CLI backup restores exact evidence/review versions into a second empty database; candidate digest matches |
| Persistence/reuse | Remove/recreate Web/database containers while retaining the named test volume; approvals/reviews survive and repeated seeding does not duplicate or overwrite |

The final helper handles interruption in its summary and keeps the fully resolved credential-bearing Compose configuration in memory. Only sanitized port/volume configuration is written as evidence. After that logging/cleanup improvement, the complete helper was rerun successfully.

## Environment and raw evidence

- Docker Desktop 4.35.1 (173168), Linux Engine 27.3.1, Compose 2.29.7-desktop.1.
- Container Python 3.12.15; PostgreSQL 17.11 (Debian 17.11-1.pgdg13+2).
- Final Web image ID: `75bd41381b7189e445b3d10d4dc8a383cbe8822554cca0d97797fcd78494ae7c`.
- Final test project: `iacd-b-verify-55e2ee369987`.
- Command: `.venv/Scripts/python.exe -u -B -X utf8 scripts/verify_review_docker.py`.
- Final raw evidence: ignored `.local/iacd-b-verify-55e2ee369987/summary.json`, build/startup/review-support/backup/restore/recreation/cleanup logs, sanitized `configuration-check.json`, `history-desktop.png`, `timeline-mobile.png`.
- First successful run: `.local/iacd-b-verify-62de4790ad83/`, nine groups also passed. Its resolved configuration log was removed; final helper no longer writes such a log.
- Both runs returned success with `cleanup_complete=true`; owned container/network/volume queries were empty afterward. Generated test env files were deleted. Built local images/cache are retained; no image was published.

The existing 43-test native PostgreSQL/SQLite and 20 browser-group evidence remains its earlier checkpoint; it was not claimed as rerun inside this image. This check supplies actual container packaging/runtime evidence that was previously missing. The source extractor image and real A/C integration remain unverified.

## Records and handoff

Updated README, runbook, acceptance, ADR-0002, current state/findings and B design/contract/handoff notes to distinguish verified B containers from the still-pending worker/real AI/full PoC. Appended the prior Docker diagnosis session rather than rewriting its failed observation. The older source ZIP remains its original dated snapshot and excludes this newer helper/record; it was not silently overwritten.

All application/fixture/schema/extractor/workbook bytes remain unchanged from intake. Final document/preservation/Git checks are recorded below. No branch change, staging, project commit, push, PR, merge, image publication, production deployment or teammate notification occurred. Test resources were removed; the user's manually started Desktop was kept running.

## Final preservation and cleanup verification

Of 67 intake Git-visible files, 56 retain identical hashes; the 11 intentional changes are documentation/status updates, including the append-only prior diagnosis follow-up. That session's pre-append byte prefix matches its intake hash. No intake file is missing. The only new files are this session and the Docker verification helper. Markdown link checks found zero broken local targets, `git diff --check` passed and the index/HEAD/branch remained unchanged. Final Docker inspection confirmed Engine 27.3.1 still responds and both uniquely named test projects have zero remaining containers, volumes or networks.
