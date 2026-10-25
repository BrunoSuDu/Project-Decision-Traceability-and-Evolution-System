# Docker Desktop startup diagnosis

**Later status, 2026-10-23T23:28:22+01:00:** the user manually started the same installed Desktop 4.35.1 successfully. The engine responded, the original analytics socket had a new last-write time of 22:20:12.6529157Z, and the actual B Web/PostgreSQL Docker harness passed nine build/runtime/browser/recovery/persistence groups. See the [verification session](../memory/sessions/2026-10-23-b-docker-verification.md). The earlier error below was reproduced in the assistant-launched attempt, but is not a diagnosis of permanent socket/data corruption or proof that upgrading is required. Launch context or transient state may explain the difference; the exact underlying difference was not isolated. No quarantine, reset, settings change or upgrade was applied by the assistant between these observations.

Recorded checkpoint: 2026-10-23T23:15:44+01:00, Europe/London. User explicitly requested another Docker attempt and an explanation if it crashed again. Assistant reproduced and investigated the failure. No application code, Docker settings, original runtime socket, image/container/volume data or installed versions were changed.

## Confirmed result

Docker Desktop crashed again at startup before any project image build or container start. The new backend log contains:

```text
2026-10-23T22:08:52.806890400Z
Service OTel manager failed with: removing stale socket:
remove <HOME>\AppData\Local\Docker\run\userAnalyticsOtlpHttp.sock:
The file cannot be accessed by the system.

2026-10-23T22:08:59.486256900Z
backend crashed, dumping error to file and reporting to user:
running services: running services: running OTel manager:
removing stale socket: remove <HOME>\AppData\Local\Docker\run\userAnalyticsOtlpHttp.sock:
The file cannot be accessed by the system.
```

Local source: `%LOCALAPPDATA%\Docker\log\host\com.docker.backend.exe.log`, final crash near line 4054 at the time of inspection. Logs can rotate; the UTC timestamps identify this attempt. The frontend log `electron-2026-10-23.log` also records the error-dialog request and unavailable backend APIs. No full private log bundle was copied into the repository or proactively uploaded.

The failure chain is: Desktop starts -> its OTel/analytics component tries to replace an old local communication endpoint -> Windows refuses access/removal -> that component fails -> Desktop treats it as fatal and cancels its services/WSL engine -> the CLI cannot find `dockerDesktopLinuxEngine`. The missing engine pipe is a downstream symptom. Project Web, database schema and Compose containers have not executed in this attempt.

## Observed environment

| Component | Installed/observed value |
| --- | --- |
| Docker Desktop executable | 4.35.1.173168 |
| Docker CLI | 27.3.1, `desktop-linux` context |
| Docker Compose | 2.29.7-desktop.1 |
| Operating system | Windows 11 Enterprise, 25H2, build 26200.9711 |
| WSL | 2.3.26.0; kernel 5.15.167.4-1 |
| Existing failing endpoint | `%LOCALAPPDATA%\Docker\run\userAnalyticsOtlpHttp.sock` |
| Endpoint metadata | Zero bytes; attributes 1056 (Archive + ReparsePoint); created 2025-12-16T11:21:37.4620529Z; last write 2026-10-09T15:18:26.1351849Z |

The endpoint predates today's implementation and tests. A zero-byte/reparse-point socket is not by itself proof of corruption. The abnormal finding is the failed removal/access, not the file's existence or size.

## Diagnostic checks and what they establish

| Actual check | Result | Interpretation / limit |
| --- | --- | --- |
| Requested launch of installed Desktop, hidden process launch | Backend crash reproduced with the same OTel/socket error | Reproduced Desktop startup failure; no project build/run |
| `docker version --format '{{json .Server}}'` | Server null; `dockerDesktopLinuxEngine` pipe absent | Engine unavailable after the crash |
| Host `wsl --status`, `--version`, `--list --verbose` | Host WSL works; distributions registered as WSL2; Docker's log shows WSL bootstrap before later cancellation | No evidence that WSL is simply uninstalled/disabled; not a complete WSL health test |
| `icacls` on the runtime directory | Current user has inherited Full Control | Argues against simple missing parent-directory write permission; does not exclude every driver/security interaction |
| `fsutil reparsepoint query` on the existing endpoint | Windows error 1920, `The file cannot be accessed by the system` | Reproduces the filesystem access failure without modifying the endpoint |
| Ordinary uniquely named file created/deleted in Docker's `run` directory | Passed | The directory supports ordinary writes/deletion |
| Native Winsock AF_UNIX bind/close/delete in an isolated temporary directory | Bind 0, close 0, deletion passed; directory removed | Windows AF_UNIX is supported and functional in that location |
| Fresh uniquely named native AF_UNIX probe in Docker's `run` directory | File was created; after the probe process exited, Win32 `DeleteFileW` still returned 1920 | The observed failure is broader than only the old analytics filename; directory/location-specific socket handling is implicated |
| Strictly scoped WSL unlink of only `.iacd-probe-5e5b8538.sock` created by this investigation | Succeeded; original analytics socket preserved | The Linux filesystem layer could remove the probe where Win32 removal failed; this was cleanup, not a Docker repair |
| Compose `config --quiet` with an isolated empty env file and dummy process-only password | Exit 0, no errors | Configuration parsing/variable resolution passed; image build/container behavior remains untested |

Python 3.10's socket module on this machine does not expose `AF_UNIX`, so the valid native probes used `Ws2_32.dll` directly through ctypes. The initial Python capability check was not counted as a successful socket test. In the directory-specific probe, Python's existence/stat check itself raised 1920; follow-up parent enumeration and native deletion supplied the actual evidence. No diagnosis rests on that failed existence check alone.

Cleanup is verified: both temporary probe directories were removed, ordinary probe files were removed and the problematic diagnostic socket was removed through WSL. Ubuntu was stopped before cleanup and returned to Stopped afterward. Final inspection found only the original analytics endpoint with its unchanged October 9 modification time; no Docker Desktop/backend processes remained and both Docker/Ubuntu WSL distributions were Stopped.

## Conclusion and uncertainty

**Confirmed immediate cause:** Desktop aborts when its OTel manager cannot remove its runtime socket. Retrying the unchanged startup state reproduces the fatal condition.

**Best-supported deeper diagnosis:** Windows/Docker runtime-directory Unix-socket lifecycle or filesystem compatibility/state problem, combined with this older Desktop version treating the cleanup error as fatal. Ordinary directory access works and fresh sockets work in a temporary directory, while socket cleanup fails in Docker's runtime directory. These tests do not establish the exact kernel driver, a retained kernel handle, physical disk corruption, antivirus interference or a particular Windows update as the cause. They also do not prove how the old endpoint originally entered this state.

Related first-party repository reports describe inaccessible stale AF_UNIX endpoints, including the analytics path and Windows build 26200. These are corroborating user reports, not a maintainer diagnosis of this machine: [Docker issue #460](https://github.com/docker/desktop-feedback/issues/460), [Docker issue #527](https://github.com/docker/desktop-feedback/issues/527).

Docker's own release notes for later versions, including 4.89.0, list a Windows startup fix for a stuck socket remaining after an ungraceful shutdown: [official release notes](https://docs.docker.com/desktop/release-notes/#4890). This makes an in-place Desktop update a relevant recovery option, not proof that a specific update will fix this endpoint/directory. An ungraceful shutdown on this machine was not established from the available evidence.

## Recovery options proposed at the failed checkpoint, not executed

These proposals predate the successful manual startup above. They are not required actions for the currently working engine.

1. Keep Docker stopped and preserve its existing data. The inspected `run` directory currently contains only the analytics endpoint. A targeted reversible experiment would rename that runtime directory to a dated quarantine sibling and let Desktop recreate `run`; do not rename or delete `wsl`, data disks, images, containers or volumes. This needs a new observed startup result before any success claim. The fresh-socket failure means clearing the old filename alone may not provide a lasting solution.
2. Evaluate an in-place update from the installed 4.35.1 to a supported current Desktop release, preserving data and configuration, then retry startup and inspect the same logs. No installer/update has been downloaded or run in this task.
3. After the engine responds, build and start the isolated B review Compose harness, check health/review persistence, and stop its owned test services. Current syntax validation is not runtime acceptance.

No factory reset, pruning, WSL unregister, reboot, global WSL shutdown, original socket deletion, settings change, diagnostic-package upload or Docker upgrade was performed. See the [session](../memory/sessions/2026-10-23-b-docker-diagnosis.md). The earlier [B source bundle](../planning/B_TO_AC_HANDOFF.md) remains the prior checkpoint; application source is unchanged by this investigation.
