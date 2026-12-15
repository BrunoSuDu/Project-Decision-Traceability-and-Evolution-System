# Monitoring the running system

Optional addition to the [C runtime](C_RUNTIME.md). Design and limits: [ADR-0006](../decisions/ADR-0006-runtime-monitoring.md). Status on 2026-12-15: run once on Windows with Docker Desktop, with the scripted provider and with the real model.

## Start

From the repository root, with the same `.env` as the normal start:

```powershell
docker compose -f compose.poc.yaml build web
```

```powershell
docker compose -f compose.poc.yaml -f compose.monitoring.yaml up -d --no-build
```

Build `web` alone first: `up --build` builds the same image tag from several services at once and can fail with "already exists".

Add `--profile nvidia` (or `cpu`) before `up` when using the real model. The first start downloads `prom/prometheus:v3.16.0` (about 116 MB) and `grafana/grafana:12.4.17` (about 298 MB).

| Address | What it shows |
| --- | --- |
| http://localhost:3000 | Grafana dashboard "IACD system status", view-only, no login |
| http://localhost:9090/targets | Whether Prometheus can collect the metrics |
| http://localhost:9101/metrics | The raw metrics |

## Reading the dashboard

| Question | Panel |
| --- | --- |
| Is everything running? | Web/API, Database, Model service; Availability over time shows past outages in red |
| Is the worker alive? | Worker last active. An idle worker checks the source every 60 s by default. One long unit records nothing until it ends, so check the worker log before concluding it stopped |
| Is work waiting? | Tasks waiting and running, Newest task progress |
| Has the newest commit been analysed? | Newest commit |
| Did anything fail? | Newest task, Finished attempts. Retry on the Tasks page |
| How long does analysis take? | Time per analysed unit: median, 95% within, slowest |
| Has human review kept up? | Decision candidates |

The four sections read from top to bottom: health, work, results, resources. Green, yellow and red are used only for state; blue, orange and aqua only tell lines apart. The page fits one 1920 x 1080 screen: add `?kiosk` to the address and press F11.

"No data" in every record panel while Database is Up means the stored records could not be read; see `docker compose logs metrics`.

## Before a demonstration

- Use a database that has only ever held one kind of analysis. Analysing the same commits with the scripted provider and then the real model fails with `immutable_change_set`, because stored units keep their synthetic label (OF-34).
- Do not use `docker compose down -v` to get a clean database: it also deletes the shared `iacd-analysis_ollama_models` volume with the downloaded model. Remove only the database volume.
- Run one analysis shortly before presenting, so the model is already loaded, and close other programs that use the GPU. One call right after an idle model was reloaded hung until the 300 s timeout (OF-35).

## Demonstration: make a change visible

1. Open the dashboard with the system idle.
2. Commit to the analysed branch. Newest commit turns to "Not analysed" and the task appears within the polling interval.
3. Run `docker compose -f compose.poc.yaml -f compose.monitoring.yaml kill worker` while the task is running. The task stays Running and Worker last active keeps rising.
4. Start the worker again with the same two files and `up -d worker`. The task becomes Failed and Interrupted goes up by one. Retry it on the Tasks page.
