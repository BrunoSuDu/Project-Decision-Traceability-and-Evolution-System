# Session: 2026-12-15, runtime monitoring

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-15, Europe/London.
- Requester: Unconfirmed in chat.
- Contributors / assistant: Claude Code (Opus 5.5) designed, implemented and checked.
- User objective and allowed actions: the requester relayed, without being able to repeat the exact words, that the teacher said the team needs to know how the running system is doing and could use something like Grafana. The assistant read this as a request to add runtime monitoring on a separate local branch.
- The requester then authorized starting Docker, downloading the two images and a real run.
- Explicit exclusions: no commit, push or PR; other worktrees, containers and volumes were not changed.
- Relevant IDs: FR-08, FR-09, NFR-03, R-07, R-08, TN-09 / TC-09, VIEW-DEP.

## Baseline

New worktree `D:\Desktop\IACD\Project-Decision-Traceability-metrics` on `feat/runtime-metrics` from develop 8d9520a. It does not include the Kubernetes, timeline or diagnostic-log branches.

## Actions and outcomes

| Action | Result |
| --- | --- |
| `task_runtime/metrics.py`: read-only exporter | Implemented without changing Web, worker or schema |
| `compose.monitoring.yaml`, `monitoring/`: Prometheus, Grafana, one dashboard | Started and checked; see below |
| `tests/test_metrics.py` | First runs found a label name clashing with a function parameter (fixed in the exporter) and a wrong field name in the test (fixed). Then 9 passed |
| Full suite, Windows, Python 3.10.11, SQLite | 120 run, 116 passed, 4 PostgreSQL-only skipped |

## Decisions and reasoning

See [ADR-0006](../../decisions/ADR-0006-runtime-monitoring.md) (Proposed).

## Validation and handoff

- Not verified: Kubernetes, another machine, the PostgreSQL-only unit tests, the project's own history as source.
- Next: rehearse the demonstration in the [runbook](../../runbooks/MONITORING.md). Add a metrics need to the workbook if the team accepts ADR-0006.
- Git operations performed: `git worktree add -b feat/runtime-metrics`.

## Compose run, same day

Windows 11, Docker Engine 27.3.1, RTX 3070 Ti Laptop GPU (8 GiB), separate Compose project `iacd-montest` with its own database and image tag. Source: a synthetic four-commit repository, so the results say nothing about quality on real history.

| Check | Observed |
| --- | --- |
| Start | Six services up; Prometheus target `up`; Grafana 12.4.17 loaded the dashboard without login |
| New commit, scripted provider | Detected and started in about 9 s (polling interval 15 s); the three known units were reused without an AI call |
| Worker killed during the task | The task stayed Running; worker activity rose to 2 minutes and turned yellow; Web/API stayed Up |
| Worker started again | Task recorded as Interrupted about 1.3 s after the container started; manual retry completed 4/4 units |
| Database stopped | Metrics page still answered in 2.8 s with database and web 0 and no stored-record values; recovered after restart |
| Real model on the same database | Failed with `immutable_change_set`; shown as Failed on the dashboard. See OF-34 |
| Real model on a clean database, `qwen3.5:4b-q4_K_M`, context 16384 | 4/4 units completed in 16.3 s in total (median 4.1 s, slowest 5.4 s), model GPU memory about 3.4 GiB; 2 candidates, one with its documented reason quoted |

One run each; these are observations, not benchmarks.

Problems found by running and fixed: building one image tag from several services failed (`web` is now built alone); host port 9100 was taken, so the default is 9101; an unused model service looked like a fault; the bucket-based 95% estimate read 20 s when the slowest unit took 13.8 s, so exact values replaced the histogram; Grafana did not notice dashboard edits on a Windows bind mount, so it now polls; "OK" for the newest task became "Not failed".

## Dashboard redesign, same day

The requester asked for a better-looking dashboard and colours. The large red and green tiles became dark cards with coloured state text and a symbol, an availability timeline was added, and panels were grouped into health, work, results and resources. The three line colours passed a colour-blind separation check on the dark background. Checked at 1920 x 1080 in normal, worker-stopped and failed states.

During that check a worker was interrupted again (recovered as Interrupted), and its first retry failed on a model timeout (OF-35); the second retry completed 5/5 units.
