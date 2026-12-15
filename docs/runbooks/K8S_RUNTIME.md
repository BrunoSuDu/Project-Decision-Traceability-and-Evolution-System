# Kubernetes runtime (minikube): Web/API + worker + PostgreSQL

Second deployment of the same application, next to [Docker Compose](C_RUNTIME.md). The design and its trade-offs are in [ADR-0004](../decisions/ADR-0004-kubernetes-deployment.md). Verified on Windows 11 with minikube v1.39.0 (docker driver, Kubernetes v1.37.0) and kubectl v1.37.3, using the scripted provider and a public sample repository; see the [session](../memory/sessions/2026-12-05-k8s-deployment.md). A private repository and a real model were not run.

## What runs

Everything lives in the namespace `iacd`.

| Object | Kind | Responsibility |
| --- | --- | --- |
| `db` | StatefulSet (1 pod) + headless Service + 2 GiB PVC `data-db-0` | PostgreSQL 17; data survives pod restarts (NFR-01) |
| `web` | Deployment (2 pods) + ClusterIP Service on port 8000 | Web/API; readiness checks the database through `/health` |
| `worker` | Deployment (1 pod, `Recreate`) | Serial fenced worker (ADR-0003), plus the `source-fetch` sidecar |
| `iacd-config-…`, `iacd-secrets-…`, `runtime-scripts-…` | Generated ConfigMaps and Secret | Settings from `k8s/config.env` and `k8s/secrets.env`; the two helper scripts |

The worker pod has two init containers: `wait-for-db`, then `source-clone`, which makes a bare clone of one branch. The `source-fetch` sidecar fetches that branch every `SOURCE_FETCH_SECONDS`. The worker reads the copy read-only (C-02); no host folder is mounted.

## Prerequisites

- Docker Desktop running (minikube's docker driver runs the cluster inside it).
- minikube, and a kubectl no more than one minor version away from the cluster (`kubectl version`). On Windows, Docker Desktop puts its own older kubectl on the PATH. If `kubectl version` shows a client older than 1.36, install a current one (`winget install Kubernetes.kubectl`) and put it first on the PATH, then open a new terminal.
- About 4 GB of free memory for the cluster.

Commands below are PowerShell, run from the repository root. Linux/macOS use the same `minikube`/`kubectl`/`docker` commands; the differences are noted.

## First deployment

1. Start the cluster:

   ~~~powershell
   minikube start --driver=docker
   ~~~

2. Build the application image and copy it into the cluster. The cluster cannot see images in Docker Desktop, and there is no registry:

   ~~~powershell
   docker build -f runtime.Dockerfile -t iacd-runtime:k8s .
   minikube image load iacd-runtime:k8s
   ~~~

   The tag `iacd-runtime:k8s` is separate from Compose's `iacd-runtime:local`, so building for the cluster does not replace the image Compose runs. The two images are built from the same `runtime.Dockerfile`.

3. Create the secrets file, which is git-ignored, with a random database password. The command does nothing if the file already exists, so it never replaces a password the database already uses:

   ~~~powershell
   if (!(Test-Path k8s/secrets.env)) { (Get-Content k8s/secrets.env.example) -replace '^POSTGRES_PASSWORD=.*', "POSTGRES_PASSWORD=$([guid]::NewGuid().ToString('N'))" | Set-Content -Encoding ascii k8s/secrets.env }
   ~~~

   Linux/macOS: if `k8s/secrets.env` does not exist, `cp k8s/secrets.env.example k8s/secrets.env`, then put the output of `openssl rand -hex 16` after `POSTGRES_PASSWORD=`. The password is fixed when the database volume is first created; changing it later needs a clean reset (below). A mismatch shows as "the database rejected the password" in the `wait-for-db` log.

4. Choose the source in `k8s/config.env` (`SOURCE_GIT_URL`, `SOURCE_BRANCH`, `SOURCE_REPO_ID`, `SOURCE_CONFIG_ID`). The tracked file points at this project's `develop` branch on GitHub, which is private, so it also needs a token (next section).

5. Apply everything and wait:

   ~~~powershell
   kubectl apply -k k8s
   kubectl get pods -n iacd -w
   ~~~

   Stop watching with Ctrl+C once `db-0`, both `web-…` pods (1/1) and the `worker-…` pod (2/2) are Running. If the namespace did not exist yet, a first `--dry-run=server` fails with "namespaces iacd not found"; a real apply creates it.

6. Open the application:

   ~~~powershell
   kubectl port-forward -n iacd svc/web 8000:8000
   ~~~

   Then browse to [http://localhost:8000](http://localhost:8000) while that command runs. If Compose already uses port 8000, forward `18000:8000` and browse to port 18000. The application accepts only the Host names `localhost` and `127.0.0.1`.

## Private repository token

The project repository is private, so the clone needs a GitHub token with read access only. Create it yourself in GitHub (Settings → Developer settings → Fine-grained tokens): limit it to this one repository, grant **Contents: Read-only** and nothing else, and set an expiry date. Put it after `SOURCE_GIT_TOKEN=` in `k8s/secrets.env`, which is git-ignored; never put it in `config.env` or a URL.

Only the `source-clone` and `source-fetch` containers receive the token. A Git credential helper reads it from the environment, so it is not written to the volume, the remote URL or the logs. A public repository needs no token; leave the value empty.

Apply again after editing either file (`kubectl apply -k k8s`). The generated names change, so the pods restart with the new values.

## Everyday operation

| Task | Command |
| --- | --- |
| Status | `kubectl get pods,pvc -n iacd` |
| Worker log | `kubectl logs -n iacd deploy/worker -c worker -f` |
| Previous worker log (after restart) | `kubectl logs -n iacd deploy/worker -c worker --previous` |
| Source sync log | `kubectl logs -n iacd deploy/worker -c source-clone` (first clone) or `-c source-fetch` (updates) |
| Web logs | `kubectl logs -n iacd -l app.kubernetes.io/name=web --tail 50` |
| Why a pod is not starting | `kubectl describe pod -n iacd <pod>` (see Events at the end) |
| Change a setting | Edit `k8s/config.env`, then `kubectl apply -k k8s` |
| Deploy a rebuilt image | `docker build …` and `minikube image load iacd-runtime:k8s` as above, then `kubectl rollout restart -n iacd deploy/web deploy/worker` |
| Stop / resume the cluster | `minikube stop` / `minikube start` (the database volume is on the node's disk; not re-checked after a stop in this session) |

Polling, tasks, retry and coverage work as in the [Compose guide](C_RUNTIME.md#inspect-the-real-workflow). The sidecar only fetches; the worker still decides when to create a task (every `POLL_INTERVAL_SECONDS`).

Before changing `SOURCE_CONFIG_ID` or any other source or model setting, wait until no task is Running. A task Running under the old configuration is not recovered by the new worker and stays Running (OF-26).

The copy follows the source branch even if it is rewritten (force-push), as a fresh clone would; the `source-fetch` log then shows a WARNING line. Rewritten commits have new identities, so the worker analyses them as new units, and their candidates appear next to the earlier ones.

The worker's liveness probe checks a heartbeat file. The worker refreshes it between tasks and before each unit, and during a model call for at most `ANALYZER_TIMEOUT` (or the scripted delay) plus 60 s. A worker stuck anywhere else, for example on an unresponsive database or Git command, is restarted about four to four and a half minutes later: the probe fails after three to three and a half minutes, and a stuck process does not act on SIGTERM, so the 60 s grace period follows. Startup recovery then marks its task Failed for a retry.

## Diagnose a failed task

`k8s/config.env` sets `LOG_FORMAT=json` and `LOG_LEVEL=INFO` for both `web` and `worker` (one JSON object per line; [ADR-0005](../decisions/ADR-0005-task-diagnostic-logs.md)). To investigate a failed task without changing code (TN-09 / SC-09):

1. **Get the task ID**: copy it from the **Tasks** page (`kubectl port-forward -n iacd svc/web 8000:8000`), or query the worker container:

   ~~~powershell
   kubectl exec -n iacd deploy/worker -c worker -- python -m task_runtime status
   ~~~

2. **Filter the worker logs for that task** (replace `<task_id>`):

   ~~~powershell
   # PowerShell
   kubectl logs -n iacd deploy/worker -c worker | Select-String "<task_id>"
   ~~~

   With `jq` (bash/Linux or Windows with `jq` installed):

   ~~~bash
   kubectl logs -n iacd deploy/worker -c worker | jq -c 'select(.task_id == "<task_id>")'
   ~~~

   To see the Web request that manually queued or retried the task (`task_queued` with `trigger=manual` or `task_retry_requested`, carrying `request_id`):

   ~~~powershell
   kubectl logs -n iacd -l app.kubernetes.io/name=web | Select-String "<task_id>"
   ~~~

3. **Read `stage`, `step` and `error_code` on the `task_failed` line** (level `ERROR`, emitted once per failed attempt):

   - `ts` gives the UTC ISO-8601 failure timestamp (with milliseconds); `attempt` and `worker_id` identify the attempt and worker pod.
   - `stage` tells you where it failed: `source` (branch polling), `plan` (head read, Git extraction or manifest freeze), `analyse` (model analysis; check `unit_id`, `unit_position` and model `step` `file`/`commit`/`group`), `store` (saving to B's tables), `finish` (completing the task) or `recover` (startup recovery).
   - `error_code` and `error_type` identify the cause (for example `provider_unavailable`, `input_too_large`, `invalid_output`, `source_error`, B's `DomainError` code, or `unexpected`).
   - `message` matches `tasks.error` in the UI; for `error_code=unexpected`, `exc` holds the traceback (not shown in the UI).
   - Earlier `model_call` lines for the same `task_id` and `unit_id` report `step`, `duration_ms`, `requested_model`, `actual_model` and `outcome`. Set `LOG_LEVEL=DEBUG` in `k8s/config.env` (then `kubectl apply -k k8s`) to also inspect idle `unchanged`/`already_active` polls.

4. **After a container restart**: if the worker container crashed or was restarted by the liveness probe, inspect the terminated container's log with `--previous`:

   ~~~powershell
   kubectl logs -n iacd deploy/worker -c worker --previous | Select-String "<task_id>"
   ~~~

   The new container's log also shows the `tasks_recovered` warning (`stage=recover`) marking the interrupted task `Failed`.

5. **Retention limit**: Kubernetes keeps only the current container's log and one `--previous` container's log on the node. Once a Pod is deleted or replaced (for example by a rollout, config change or `kubectl delete pod`), its logs disappear; there is no central log store (OF-31).

## Demonstrations

Each of these was run once in the verification session with the sample source.

| Property | How to show it |
| --- | --- |
| Crash recovery and retry (NFR-03, AC-13) | While a task is Running: `kubectl delete pod -n iacd -l app.kubernetes.io/name=worker --force --grace-period=0`. The new worker logs "Recovered 1 interrupted task(s) as Failed"; retry it from the Tasks page; the attempts keep the Interrupted error |
| Persistence (NFR-01) | `kubectl delete pod -n iacd db-0`; the StatefulSet recreates it on the same volume and the records are still there |
| Web self-healing and scaling | `kubectl delete pod -n iacd <a web pod>`; `kubectl scale -n iacd deploy/web --replicas=3` |
| Rolling update without downtime | `kubectl rollout restart -n iacd deploy/web`, then `kubectl rollout status -n iacd deploy/web` |
| Long units do not trip the liveness probe (A-OF-13) | Set `ANALYZER_SCRIPTED_DELAY=150` in `config.env` with the scripted provider, apply, then check that `kubectl get pod -n iacd` shows 0 restarts after more than 120 s. Remove the line afterwards |
| Graceful worker stop | `kubectl delete pod -n iacd -l app.kubernetes.io/name=worker` while idle returns within seconds; the 60 s grace period is only used when a unit is still running |

To slow the scripted provider enough to catch a task Running, use the same `ANALYZER_SCRIPTED_DELAY` setting. A task whose units were already analysed completes in milliseconds, because analysis keys are reused (NFR-02); use a new `SOURCE_REPO_ID` or `SOURCE_CONFIG_ID` to force new analysis.

## Clean reset

~~~powershell
kubectl delete namespace iacd
~~~

This deletes every object, the database volume and all its records. Then apply again. `minikube delete` removes the whole cluster, including the loaded image.

## Real model (not set up)

`ANALYZER_PROVIDER=scripted` is the default, so everything stored is labelled synthetic. Switching to `ollama` needs a model server the pods can reach at `ANALYZER_OLLAMA_URL`, and none exists yet:

- In the verification session, Ollama on the Windows host did not answer on `localhost:11434`, and from inside the pods `host.minikube.internal:11434` was refused. A host Ollama would at least need to listen on all interfaces (`OLLAMA_HOST=0.0.0.0`); this is untested. Ollama has no authentication, so listening on all interfaces exposes it to the local network: restrict it with the Windows firewall to the Docker/minikube network.
- An Ollama Deployment inside the cluster (the default URL `http://ollama:11434` anticipates a Service with that name) needs GPU access through minikube and enough memory for the model (A-OF-04, A-OF-12); not attempted.

Until one of these is verified, use [Compose](C_RUNTIME.md) for real-model runs.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `ErrImageNeverPull` / `ImagePullBackOff` on `iacd-runtime:k8s` | The image was not built with that tag or not loaded into minikube (`minikube image load iacd-runtime:k8s`) |
| `source-clone` keeps failing (`Init:CrashLoopBackOff`) | Wrong URL or branch, or a private repository without a valid token. Its log shows Git's error, which may name the URL but never the token |
| `kubectl apply -k` cannot find `secrets.env` | Create it first (step 3); nothing is applied without it |
| `CreateContainerConfigError` | `k8s/secrets.env` exists but lacks `POSTGRES_PASSWORD` |
| `wait-for-db` exits with "the database rejected the password" | `secrets.env` holds a different password from the one the database volume was created with; restore it or do a clean reset |
| `wait-for-db` exits with "database not reachable (OperationalError)" although `db-0` is Running | The database was still starting, or the password is wrong and PostgreSQL reports errors in a language other than English (only the English message is recognised); check the `db-0` log |
| `source-clone` or `source-fetch` fails at once with a shell error such as `set: Illegal option -` or `not found` | `source-sync.sh` has Windows line endings; `.gitattributes` keeps `k8s/**` as LF, so check it out again |
| kubectl warns about version skew | The kubectl on the PATH is too old for the cluster (see Prerequisites) |
| Superseded `iacd-config-…` ConfigMaps pile up | Expected with generated names; they are unused and disappear with the namespace |
