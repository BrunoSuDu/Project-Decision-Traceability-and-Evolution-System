# C runtime: Web/API + worker + PostgreSQL

Owner: member C. Status 2026-10-28: verified as native processes against PostgreSQL 16.15, and with `docker compose -f compose.poc.yaml up --build` on the requester's Windows PC (Docker Desktop 29.8.2): sync, detection, `docker compose kill worker` recovery, retry and `down`/`up` persistence ([Docker evidence](../validation/evidence/2026-10-28-c-docker-run.txt)). Not yet reproduced by another member; Ollama profile not run. See the [session](../memory/sessions/2026-10-28-c-runtime.md).

## What runs

| Runtime | Command (same image / code base) | Responsibility |
| --- | --- | --- |
| `db` | `postgres:17` | B's review schema v2 + C's runtime schema v1 (`tasks`, `task_attempts`, `task_units`, `task_mutations`, `source_observations`) |
| `web` | `python -m task_runtime web` | B's Web/API (`review_app.web.create_app`) composed with C's real `RuntimeTaskService` |
| `worker` | `python -m task_runtime worker` | Startup recovery, polling, one serial task at a time; reads the source read-only |
| `ollama-*` (optional) | profile `nvidia` or `cpu` | Real model for `ANALYZER_PROVIDER=ollama`; shares A's model volume |

Task states: `Queued -> Running -> Completed | Failed`. Failed tasks wait for a manual **Retry**; polling never re-creates them.

## Configuration (outside the code, NFR-06)

Copy `.env.example` to `.env` and set at least `POSTGRES_PASSWORD` and `SOURCE_REPO` (path to a local clone of the demonstration repository). Two supported configurations:

| Setting | Local demo (no GPU) | Real AI |
| --- | --- | --- |
| `ANALYZER_PROVIDER` | `scripted` (no model call; all stored records labelled **synthetic**) | `ollama` |
| Ollama | not needed | `--profile nvidia` or `--profile cpu`; pull the model once with A's runbook |
| `POLL_INTERVAL_SECONDS` | e.g. `60`; `0` disables polling | same |
| `SOURCE_EXPECTED_HEAD` | empty, or a pinned revision | pinned demo snapshot `0c2d008...` |

Secrets (database password) are never part of the configuration digest, task records or logs.

## Start with Docker (one host)

```powershell
copy .env.example .env      # then edit POSTGRES_PASSWORD and SOURCE_REPO
docker compose -f compose.poc.yaml up --build -d
docker compose -f compose.poc.yaml ps          # db, web, worker should be healthy
docker compose -f compose.poc.yaml logs -f worker
```

Open http://localhost:8000 -> **Tasks** -> *Sync configured source*. With real AI:

```powershell
docker compose -f compose.poc.yaml --profile cpu up --build -d   # ANALYZER_PROVIDER=ollama in .env
```

Stop / restart (data stays in the `poc_postgres` volume): `docker compose -f compose.poc.yaml down` then `up -d`. `down -v` deletes the data.

## Start without Docker (as verified)

```bash
export DATABASE_URL=postgresql+psycopg://user@127.0.0.1:5432/db   # or sqlite:///.local/poc.sqlite3
export SOURCE_CONFIG_ID=demo-source SOURCE_REPO_PATH=/path/to/repo SOURCE_REPO_ID=demo SOURCE_BRANCH=main
export ANALYZER_PROVIDER=scripted POLL_INTERVAL_SECONDS=60
python -m task_runtime init-db
python -m task_runtime web --port 8000     # terminal 1
python -m task_runtime worker              # terminal 2
python -m task_runtime status              # tasks + coverage as JSON
```

## Failure behaviour (NFR-03)

| Situation | Behaviour |
| --- | --- |
| Worker killed while a task runs | Next worker start marks it `Failed` ("Interrupted…") and bumps its fence; the old attempt cannot write a late result |
| A unit's AI output is invalid / provider down | Task `Failed` with a sanitized error; completed units are kept; **Retry** analyses only the rest |
| Same source + configuration again | Units whose analysis key already exists are reused without an AI call (NFR-02); approved edits are untouched |
| Second sync while one is active | `already_active`; a DB partial unique index allows one Queued/Running task per source |
| Database down | Worker loop logs and retries; Web returns 503 `storage_unavailable` |
| Source path / branch missing | Observation records the error; task fails with a message that does not expose host paths |

## Checks

```bash
python -B -m unittest tests.test_c_runtime -v          # 12 C checks, SQLite
IACD_TEST_POSTGRES_URL=postgresql+psycopg://iacd_test@127.0.0.1:PORT/postgres \
  python -B -m unittest discover -s tests              # full suite on PostgreSQL
```

## Known limits

- One worker, one host; no external queue (see [ADR-0003](../decisions/ADR-0003-c-task-execution.md)).
- B's logical backup covers B schema v2 only, not C's runtime tables (OF-21 remains open).
- The frozen plan (A's units document) is stored with the task as JSON; fine for a small demo repository, not for large histories.
- `pending_review_count` counts all candidates in the database (single-source PoC).
- B's task panel shows "no real worker execution" for synthetic tasks; with the scripted provider the worker **does** run, only the AI is scripted.
