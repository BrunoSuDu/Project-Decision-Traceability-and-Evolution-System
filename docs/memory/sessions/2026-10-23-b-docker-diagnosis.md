# Session: requested Docker retry and startup diagnosis

## Attribution and authorized scope

- Session: `2026-10-23-b-docker-diagnosis`.
- Recorded checkpoint: 2026-10-23T23:15:44+01:00, Europe/London. Actual retry occurred at 22:08:52Z (23:08:52+01:00).
- Requester role B confirmed; identifying name remains unconfirmed. Assistant performed launch/analysis and authored this record.
- User explicitly requested trying Docker again and analysing a repeated crash. This supersedes the earlier voluntary decision not to restart Docker unsolicited; it does not authorize a factory reset or application-data deletion.
- Scope: one retry, local logs/metadata and Windows/WSL checks, isolated diagnostic file/socket probes, cleanup of owned probes, Compose static validation and a written diagnosis. No application implementation, Git publication or external teammate messaging.

## Baseline

Existing `feat/b-review-flow` working tree, HEAD `8e3a933f1407daeae7df5d8f88f252a95af1bca2`, no staged files, same pending B design/application files as the prior checkpoint. Captured SHA-256 for all 65 Git-visible files before documentation edits. Runtime binaries, databases, logs and the earlier B handoff archive remain ignored and were excluded from that source baseline.

Read repository instructions, memory/current state/findings and relevant run configuration; the unchanged workbook had already been read for B scope. No workbook/artifact edit or reread was needed to diagnose the host startup failure.

## Actions and evidence

1. Default sandbox WSL queries initially returned `Wsl/E_ACCESSDENIED`, and `%LOCALAPPDATA%` was redirected into the app sandbox. Those results were not treated as host/WSL defects. Used authorized host execution and explicit real Docker paths for the relevant evidence.
2. Started the installed `Docker Desktop.exe` with a hidden launch at 22:08:52Z. Host logs record the same analytics socket removal failure at 22:08:52.8068904Z and a fatal backend crash at 22:08:59.4862569Z. The frontend also requested the error dialog. No project image build or container start occurred.
3. Verified host Windows 11 Enterprise 25H2/build 26200.9711, Desktop 4.35.1.173168, CLI 27.3.1, WSL 2.3.26.0/kernel 5.15.167.4-1 and Compose 2.29.7-desktop.1. Host WSL responds, and boot/cancellation is visible in the Docker log. Do not attribute the earlier sandbox denial or the later context-cancelled cleanup to the primary crash.
4. Inspected the existing analytics socket and parent ACL without altering it. Its last write is 2026-10-09T15:18:26.1351849Z, before today's work. Parent gives the user Full Control, but a read-only `fsutil reparsepoint query` returns Windows 1920.
5. Ordinary file create/delete tests passed. Python's socket module lacks AF_UNIX on this build, so an isolated native Winsock/ctypes socket test was used: temporary-directory bind/close/delete passed and temporary directories were removed.
6. A fresh uniquely named socket probe in Docker's `run` directory became inaccessible to Win32 removal as well. The probe's Python existence check raised 1920 before printing its aggregate result; follow-up enumeration/native `DeleteFileW` confirmed the created probe and the same error after the process had exited. This is an investigation finding, not a claimed successful cleanup.
7. Removed only the owned `.iacd-probe-5e5b8538.sock` through Ubuntu's filesystem layer, with the exact basename and resolved parent asserted inside Linux before unlink. Ubuntu was Stopped before cleanup and returned to Stopped afterward. Original endpoint untouched. Final enumeration showed only the original endpoint with unchanged metadata. No destructive operation targeted any other Docker path.
8. Ran `docker compose --env-file <isolated-empty-file> -f compose.review.yaml config --quiet` using a dummy process-only password: exit 0, no errors. Real credentials and any `.env` were not displayed or needed. Temporary environment file was removed. No containers started.
9. Read Docker first-party issue reports and official release notes. Later releases list a stuck-socket Windows startup fix. Kept confirmed local cause separate from hypotheses and update suggestions.

The [diagnosis report](../../runbooks/DOCKER_STARTUP_DIAGNOSIS.md) contains the error timeline, environment, checks, confidence/limits and concrete unexecuted recovery options. Local original logs remain under `%LOCALAPPDATA%\Docker\log\host`; no full private logs were copied into Git or proactively uploaded. Docker's own preconfigured reporting behavior is outside a claim that the assistant uploaded a diagnostic package.

## Outcome and boundaries

Confirmed: OTel runtime-socket cleanup error causes fatal Desktop startup; engine pipe absence follows. Evidence implicates socket handling specific to the Docker runtime directory in this Windows/Desktop environment; ordinary writes and fresh temporary-directory sockets work. Exact kernel/driver/file-state origin remains unproven. The existing endpoint's zero size/reparse attribute is not, by itself, proof of corruption. A later user report or release note is not a diagnosis of this machine.

At final host check, Docker Desktop/backend process count was zero, both Docker and Ubuntu WSL distributions were Stopped, and `docker version` still had no server. The agent did not issue a global WSL shutdown, unregister distributions, prune/reset, reboot, original socket deletion, settings change or installer/update. Further restoration and actual B image/Compose execution remain separate next work. Current Compose parsing passed; Docker runtime acceptance remains blocked by startup.

Only new diagnosis/session documents and the replaceable current state/findings were changed. All application/fixture/schema/test files and older sessions are to retain their captured baseline hashes. No new project tests were needed because application source was unchanged; local diagnostic checks and document/preservation checks are the relevant evidence. No staging, commit, push, PR, merge, deployment or teammate notification occurred. The prior source ZIP remains an immutable earlier checkpoint.

## Final verification, 2026-10-23T23:18:43+01:00

Hash comparison: all 63 intake files outside the intentionally updated current state/findings are unchanged; no intake file is missing. Exactly two new files are present: this session and the diagnosis report. Local Markdown link checking found zero broken targets and `git diff --check` passed. Index remains empty; branch `feat/b-review-flow` and HEAD `8e3a933f1407daeae7df5d8f88f252a95af1bca2` are unchanged. Final runtime/socket/WSL inspection and Compose parsing results are recorded above; further repair was not performed.

## Later observation, 2026-10-23T23:28:22+01:00

The user subsequently reported manually starting Desktop and requested a retry. The same Desktop 4.35.1/Engine 27.3.1 was healthy; the analytics socket last-write time advanced to 22:20:12.6529157Z. Actual B image/Compose/browser/recovery/persistence verification then passed nine groups on Linux Python 3.12.15/PostgreSQL 17.11. The assistant did not apply the earlier quarantine/update/reset proposals. This limits the earlier interpretation: the fatal cleanup error is established for the earlier attempt, but permanent corruption and a mandatory upgrade are not established. Different launch context or transient state remains a hypothesis. See the [new verification session](2026-10-23-b-docker-verification.md); the earlier record is preserved as the failed checkpoint.
