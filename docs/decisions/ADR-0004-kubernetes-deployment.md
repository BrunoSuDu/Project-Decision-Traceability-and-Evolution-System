# ADR-0004: Kubernetes (minikube) deployment alongside Docker Compose

## Summary, 2026-12-16

- **Decision:** Docker Compose stays the main deployment. Kubernetes (minikube) is a second deployment of the same system.
- **Why:** Kubernetes restarts failed parts automatically, keeps the data when the database pod is replaced, and takes its settings from outside the code. This supports NFR-01, NFR-03 and NFR-06.
- **Cost:** two sets of deployment files. The real model runs in an Ollama container outside the cluster, so it must be started and stopped separately.
- **Current state:** the deployment was tested on 5 December with a scripted model and on 16 December with the real model, both on the same Windows computer. The default `k8s/` files still use the scripted model; `k8s-real-model/` connects the real one. Another member has not run it. Accepted by the three members on 2026-12-16. The sections below are the original record, with outdated points corrected.

## Record and provenance

- Record status: Accepted on 2026-12-16; Proposed before that.
- Accepted by and when: Bruno Su Du, Amine Khalfallah and David Fernandes, 2026-12-16. Evidence: Bruno Su Du reported the agreement of all three members in chat; there is no separate written confirmation from each member ([session](../memory/sessions/2026-12-17-decision-acceptance.md)).
- Implementation: `k8s/` (kustomize manifests and two helper scripts), the worker heartbeat in `task_runtime/worker.py`, `task_runtime/config.py` and `task_runtime/__main__.py`, six tests in `tests/test_c_runtime.py`, and `.gitattributes`. Recorded on branch `feat/k8s-deployment` before its commit; merged into `develop` on 2026-12-15 (PR #13).
- Verification: minikube v1.39.0 (docker driver, Kubernetes v1.37.0, containerd) on the requester's Windows 11 PC, scripted provider, public sample source. Results under [Validation](#validation).
- Revised the same day after an independent AI review; the review, the changes and their re-verification are under [Review and revision](#review-and-revision-2026-12-05), followed by a second review the same day and a [third](#third-review-2026-12-06) on 2026-12-06.
- Recorded at: 2026-12-05, Europe/London.
- Decision occurred at: 2026-12-05. The requester reported the course teacher's advice to add Kubernetes for experience and agreed the order Kubernetes, then observability, then answer-quality evaluation.
- Proposed by: the requester (identity and team role unconfirmed in chat), with an AI assistant designing and implementing.
- Builds on: [ADR-0001](ADR-0001-web-worker-separation.md) (Web/worker separation) and [ADR-0003](ADR-0003-c-task-execution.md) (database-backed tasks, one fenced worker). It adds a second deployment; it does not replace `compose.poc.yaml`.

## Context and traceability

Compose already starts the three parts on one host. This record names the needs that the Kubernetes deployment also serves, and what it costs.

- **NFR-07 / R-11 / TN-08 (SC-08)**: start Web/API, one worker and an independent database consistently on one host from documented instructions. Here one command, `kubectl apply -k k8s`, creates all of them, and the manifests state the desired state rather than a sequence of steps.
- **NFR-01 / R-05**: records survive restarts. PostgreSQL keeps its data on a PersistentVolumeClaim, and recreating the database pod keeps the data.
- **NFR-03 / R-08 / TN-06**: interrupted work becomes Failed and can be retried. Kubernetes restarts a crashed or deleted worker, and the existing startup recovery (ADR-0003) does the rest.
- **NFR-06 / R-10 / TN-07**: source, polling and AI settings live outside code. They come from a ConfigMap and a Secret generated from `k8s/config.env` and `k8s/secrets.env`.
- **C-02**: the worker mounts the source read-only. Only the two Git sync containers can write the pod-local copy, and none of them pushes.
- Views: VIEW-DEP (one host: Web/API, single worker, independent database). Minikube is a single-node cluster on one host, so the view still holds.

Established: the deployment runs and the checks under Validation passed on one machine, first with a public sample repository and the scripted provider, then with a small local sample repository and the real model ([update](#update-2026-12-16-europelondon-real-model-served-outside-the-cluster)). Unknown: behaviour with the private project repository and a token, on another member's machine, on a Linux host with the real model, and under any multi-node cluster.

## Alternatives

| Option | Benefits | Costs and risks | Evidence |
| --- | --- | --- | --- |
| Compose only (existing) | Simplest; already verified (C-OF-01a); start order already waits for a healthy database | A container restarts only when it exits: an `unhealthy` worker is not restarted; no rolling update across several Web replicas; gives the team no Kubernetes experience | [Compose run](../validation/evidence/2026-10-28-c-docker-run.txt) |
| **minikube + kustomize, source cloned by URL into the worker pod (chosen)** | What the course labs use; built into `kubectl`; no host path, so the same manifests work on any cluster; worker access to the source is read-only by construction | Needs network access to the Git host; a private repository needs a token in a Secret; the source is re-cloned whenever the worker pod is recreated | This record |
| minikube with the host repository folder mounted (`hostPath` / `minikube mount`) | Same local-branch model as Compose; no token | Ties the pod to one machine's path; the mount goes host → minikube VM → pod and is slow and fragile on Windows; brings back the hard-coded folder the team wants to remove | Not run |
| Docker Desktop's built-in Kubernetes | Already installed | Not what the labs use; tied to Docker Desktop; its kubectl was 1.30 on this machine | Not run |
| Helm chart | Templating and packaging | A further tool for four manifests; kustomize covers the two configuration files | Not run |
| Managed cloud cluster | Real multi-node operation | Cost, accounts, and exposing an application that has no authentication; beyond the one-host scope of TN-08 | Not run |

## Decision or proposal

Compose stays the primary deployment. Kubernetes is a second deployment of the same image. It can use the real model (OF-27), but the private repository and another member's reproduction have not been run there (OF-28).

1. **Layout**: namespace `iacd`. `kubectl apply -k k8s` builds a ConfigMap from `config.env`, a Secret from `secrets.env` (git-ignored) and a ConfigMap holding the two helper scripts. Their names carry a content hash, so changing a setting rolls the pods.
2. **Database**: a StatefulSet with one `postgres:17` pod, a 2 GiB PersistentVolumeClaim and a headless Service `db`. The password comes from the Secret.
3. **Web/API**: a Deployment with 2 replicas and a rolling update that never drops below 2 ready pods. More than one replica is safe because the Web holds no state between requests and schema initialisation is serialised by a PostgreSQL advisory lock. Readiness calls `/health`, which checks the database; liveness only checks that the port accepts connections, so a database outage does not restart the Web.
4. **Worker**: a Deployment with exactly one replica and the `Recreate` strategy, so two workers never overlap during an update (ADR-0003 keeps one serial worker). `WORKER_ID` is the pod name. Liveness runs `python -m task_runtime healthcheck --max-age 120` on a heartbeat file (next point).
5. **Heartbeat (fixes A-OF-13)**: the main loop rewrites the heartbeat file between tasks and before each unit. While a model call runs, a daemon thread also rewrites it every `WORKER_HEARTBEAT_SECONDS` (default 15), but only until the call has lasted `ANALYZER_TIMEOUT` (or the scripted delay) plus 60 s. A slow model call therefore stays healthy, while a worker stuck anywhere else (database, Git, a lock) lets the heartbeat age and is restarted; startup recovery then marks its task Failed. Writes are atomic (temporary file and rename). The interval is operational only and does not change the configuration digest. Compose uses the same code, although Compose only reports `unhealthy` and does not restart.
6. **Source**: no host folder. An init container makes a bare, single-branch clone of `SOURCE_GIT_URL` into a pod-local volume; a sidecar fetches that branch every `SOURCE_FETCH_SECONDS`, so the worker's polling (FR-08) sees new commits. A Git credential helper reads `SOURCE_GIT_TOKEN` from the environment and answers only Git's `get` request, so the token is never written to disk, into the remote URL or to the logs, and only the two sync containers receive it. Git runs without automatic garbage collection (so it never repacks while the worker reads) and abandons a stalled transfer after 60 s. The fetch is forced, so the copy follows a rewritten (force-pushed) branch as a fresh clone would, and the sidecar logs a warning when that happens. The sidecar handles SIGTERM, so a stopping pod does not wait for its grace period.
7. **Access**: the Web Service is ClusterIP only, reached with `kubectl port-forward`. There is no Ingress or NodePort, because the application has only the declared demo identity and accepts the Host names `localhost`/`127.0.0.1`.
8. **Hardening**: application containers run as UID 10001 with a read-only root filesystem, no privilege escalation, all capabilities dropped and the RuntimeDefault seccomp profile. No pod mounts a service-account token, because nothing calls the Kubernetes API. Every container, init containers included, has memory limits, and every `emptyDir` has a size limit. PostgreSQL keeps the official image's user handling, with the RuntimeDefault seccomp profile, and its probes use TCP (`-h 127.0.0.1`), so the temporary server during first initialisation is not reported ready.
9. **Images**: `iacd-runtime:k8s` is built locally from `runtime.Dockerfile` and copied into the cluster with `minikube image load`; there is no registry. The tag differs from Compose's `iacd-runtime:local`, so a cluster build never replaces the image Compose runs.
10. **Model**: no Ollama runs in the cluster, and `ANALYZER_PROVIDER=scripted` is the default in `k8s/`. The `k8s-real-model/` overlay uses an Ollama container outside the cluster (see Consequences).

## Consequences and revisit conditions

- Two deployments must be kept in step: a new setting or service needs adding to both `compose.poc.yaml` and `k8s/`.
- The model stays outside the cluster, because an in-cluster Ollama needs GPU passthrough through the minikube docker driver. The `k8s-real-model/` overlay reaches it at `host.minikube.internal:11435`, so analysis and questions stop when that container stops; browsing continues. With the default `k8s/` files, `ANALYZER_OLLAMA_URL` names an `ollama` Service that does not exist, which has no effect on the scripted provider.
- Changing `SOURCE_CONFIG_ID` rolls the worker; a task still Running under the old configuration is marked Failed when the new worker starts, so a person can retry it after switching back (OF-26). This is safe only while one worker uses the database.
- The data lives on the minikube node's disk; `minikube delete` or `kubectl delete namespace iacd` destroys it. There is one database pod and no backup procedure for it: `scripts/full_backup.py` works only with Compose.
- A worker stuck outside a model call is restarted about four to four and a half minutes later: the probe fails after three to three and a half minutes, and a stuck process does not act on SIGTERM, so the 60 s grace period follows. PostgreSQL and Git calls in B's and A's modules have no timeouts of their own (OF-29), so under Kubernetes this restart is their only bound; under Compose nothing restarts an unhealthy worker.
- A force-pushed source branch is followed (the sidecar logs a warning), and its rewritten commits are analysed as new units, so candidates for the old commits stay alongside new ones.
- Each worker pod re-clones the branch. The first task reads every commit and diff; later tasks read only the new commits, because the last plan is kept in PostgreSQL and survives a new pod (OF-36). The heartbeat is refreshed after each commit read, so a long first read does not trip the liveness limit (OF-30); one single commit that takes longer than the limit still would.
- `kubectl apply -k` leaves superseded generated ConfigMaps behind; they are unused and are removed with the namespace.
- Revisit if the model itself must run in the cluster, if more than one source is needed (FR-10, Not Now), if the application is exposed beyond localhost (needs authentication, Ingress and TLS), or when observability (TN-09) adds metrics endpoints.

## Validation

- Acceptance conditions: AC-13 (NFR-03), AC-17 partial (NFR-07), NFR-01 persistence, A-OF-13. C-02 holds by configuration only (read-only source mount for the worker; the sync containers only clone and fetch); no write attempt was tested, so AC-19 is not claimed.
- Environment: Windows 11, minikube v1.39.0 (docker driver, Kubernetes v1.37.0, StorageClass `standard`), kubectl v1.37.3, image built from this working tree (tagged `iacd-runtime:local` before the review, `iacd-runtime:k8s` after). A git-ignored overlay pointed the source at `https://github.com/octocat/Hello-World.git` (`master`, 7fd1a60) with the scripted provider, so every stored candidate is synthetic.
- Results, 2026-12-05, recorded in the [session](../memory/sessions/2026-12-05-k8s-deployment.md):
  - All pods Running with 0 restarts and the PVC Bound. The init container cloned `master` at 7fd1a60; the worker detected the branch, froze 3 units and completed them. Through a port-forward, `/health` reported PostgreSQL and the task list showed Completed 3/3.
  - Worker force-deleted while its task was Running 0/3: the replacement pod logged "Recovered 1 interrupted task(s) as Failed". A retry through `POST /api/v1/tasks/{id}/retry` completed 3/3; attempt 1 kept its Interrupted error. (AC-13)
  - Database pod deleted: it came back with the same row counts (candidates, tasks and runs 6, 3 and 6). (NFR-01)
  - A deleted Web pod was replaced, and the Service kept answering.
  - With `ANALYZER_SCRIPTED_DELAY=150` (each unit longer than the 120 s maximum heartbeat age), after 210 s the worker had 0 restarts, a heartbeat 1.2 s old and no Unhealthy events. (A-OF-13)
  - Full unit-test suite (Windows, Python 3.10.11): 114 run, all passed, 4 PostgreSQL-only skipped. Three of them are new: a bare single-branch clone works as the source, the heartbeat is refreshed during a slow model call, and the heartbeat interval does not change the configuration digest.
- Not run on 2026-12-05: the private project repository with a token, a real model (run later, see the [update](#update-2026-12-16-europelondon-real-model-served-outside-the-cluster)), another member's reproduction, Linux/macOS hosts, a multi-node cluster.

## Review and revision, 2026-12-05

At the requester's direction, another AI agent reviewed the uncommitted work read-only (reviewer identity unattributed). It re-ran the suite (114 passed, 4 skipped) and reported 4 major, 7 minor and 4 nit-level findings. Outcomes:

| Review finding | Outcome |
| --- | --- |
| M-1: heartbeat written non-atomically by two threads | Fixed: temporary file and rename under a lock; a write error is logged, never fatal |
| M-2: an unconditional heartbeat thread keeps a stuck worker "healthy" | Fixed: the thread is limited to model calls and their budget (point 5). The suggested PostgreSQL and Git timeouts belong to B's and A's modules and are recorded as OF-29. The review's claim that logging in the signal handler could deadlock was overstated (Python runs handlers in the main thread and logging locks are re-entrant); the handler now only sets the stop flag anyway |
| M-3: the sync sidecar runs `sh` as PID 1 and ignores SIGTERM | Confirmed and fixed with a trap and a background sleep |
| M-4: weak and timing-dependent heartbeat test | Fixed: polling for a valid timestamp, the thread is joined, three new tests |
| m-1: credential helper used `echo` and answered every action | Fixed: `printf`, answers only `get` |
| m-2: no input checks, transfer timeouts or `gc.auto=0` in the sync script | Fixed |
| m-3: forced refspec follows force-pushes | Kept and documented: an unforced fetch would only postpone the rewritten history until the next re-clone |
| m-4: `wait-for-db` without a connect timeout | Fixed; a rejected password now fails at once with a fixed hint and no connection details |
| m-5: manifest hardening gaps | Fixed: no service-account token, init container resources, `emptyDir` size limits, a separate `/tmp` for `source-clone`, PostgreSQL seccomp and TCP probes |
| m-6: `k8s/web.yaml` had CRLF line endings | Fixed |
| m-7: configuration and documentation details | Fixed: optional keys in `config.env`, runbook commands and troubleshooting, the Compose comparison, the AC-19 wording, a dated note in the Compose runbook |
| N-1 to N-3 | Fixed: `heartbeat_interval` must be positive, the bare-clone test also fetches a new commit, the secrets file is never overwritten, session responsibility IDs |
| N-4 | Firewall note for a host Ollama added; separate image tag `iacd-runtime:k8s` adopted |

Re-verification, same environment:

- Unit tests: 117 run, all passed, 4 PostgreSQL-only skipped; the heartbeat and bare-clone tests also passed five repeated runs.
- In the image (`/bin/sh` is dash): under `docker stop -t 30` the previous fetch loop stopped after 30.6 s with exit code 137 (killed); the new script stopped after 0.6 s with exit code 0. The credential helper returned a fake token containing a backslash unchanged and printed nothing for `approve`/`reject`. `SOURCE_FETCH_SECONDS=0` and `SOURCE_REPO_PATH=/source` or `/source/` exit with code 2.
- minikube with `iacd-runtime:k8s`: server-side dry run and apply succeeded; all pods Running with 0 restarts and no service-account token volume. Deleting an idle worker pod took 1.9 s, and a worker rollout while idle took 7 s.
- 150 s scripted calls under a new configuration (`k8s-review-slow`): 230 s into the task the worker had 0 restarts, a heartbeat 6.5 s old, healthcheck exit code 0 and no Unhealthy events.
- Removing the delay during a running call: the rollout took 65 s, because the unit kept running and the 60 s grace period applied as intended. The new worker recovered the task as Failed (Interrupted); a retry through the API completed 3/3, and attempt 1 kept its error.
- Not run in the cluster: a worker stuck outside a model call (covered by unit tests only).

### Second review, same day

A second read-only AI review checked the revision. It found the first-round findings resolved or partly resolved, no blocker or major issue, and 4 minor and 3 nit-level findings. It re-ran the suite (117 passed) and repeated the timing tests 15 times under load (15 passed). Outcomes:

| Finding | Outcome |
| --- | --- |
| m-1: with `set -eu`, the trap exited 1 when SIGTERM arrived during a fetch (its `kill` failed) and 2 before the first sleep (`$!` unset) | Fixed: the trap uses a `sleep_pid` variable that is empty outside the sleep and never fails |
| m-2: `00`, `//x`, `/source///`, `/source/..` passed the input checks | Fixed: numeric check plus `-lt 1`; non-normalised paths are rejected |
| m-3: "about two to four minutes" understated the restart time | Corrected to about 4 to 4.5 minutes (3 to 3.5 minutes for the probe, then the 60 s grace period, because a stuck process does not act on SIGTERM) in this record, the runbook and OF-29 |
| m-4: no heartbeat while a task freezes its plan (all commits and diffs) or during startup | Recorded as a boundary under Consequences and as OF-30; the reviewer measured this project's `develop` at 0.92 MiB as a bare clone, far from the limit |
| N-1: on Windows, the slow-call test's reads made `os.replace` fail and log a warning (handled) | The expected warning is silenced in that one test; production runs on Linux |
| N-2: the rejected-password check depended on English server messages | Also checks SQLSTATE `28P01` |
| N-3: stale "three tests" and A-OF-13a reference; `WatchedProvider` does not forward attribute writes | Text corrected; a comment states that the wrapper forwards reads only |
| Disagreement 2 (forced refspec) | The reviewer agreed conditionally and suggested making rewrites visible: the sidecar now logs a WARNING when the old head is not an ancestor of the new one |

Re-verification:

- Unit tests: 117 run, all passed, 4 skipped, with no heartbeat warning in the output. The heartbeat and bare-clone tests passed 10 further repeated runs.
- In the image (dash):
  - `00`, `000`, `0`, `-1`, `1x` and ten bad paths (`/`, `/source`, `/source/`, `//x`, `/source///`, `/source/..`, `/source/a/..`, `/source/./x`, `/source/x/`, `relative/x`) all exit 2; `08` and an empty value (default 60) are accepted.
  - SIGTERM during the sleep: stopped in 0.7 s, exit 0. SIGTERM during a 5 s fetch (a stand-in `git`): stopped in 3.3 s, when the fetch ended, exit 0.
  - A local force-push produced the WARNING line, and an ordinary new commit produced the usual "moved" line.
- minikube: rebuilt and reloaded `iacd-runtime:k8s`, applied, restarted Web and worker. All pods Running with 0 restarts; `wait-for-db`, `source-clone` and `source-fetch` logged normally; an idle worker pod was deleted in 3.4 s.

### Third review, 2026-12-06

A third read-only AI review, limited to the second-round changes, found the second-round findings resolved (N-2 only partly) and reported three nit-level findings and one process point. It re-ran the suite (117 passed) and the heartbeat and bare-clone tests 10 times (10 passed). Outcomes:

| Finding | Outcome |
| --- | --- |
| Nit-1: psycopg 3 sets no SQLSTATE when authentication fails while connecting, so the `28P01` check added for N-2 never matched | Confirmed (`orig.sqlstate` and `orig.diag.sqlstate` are `None`). The check was removed, and a comment states that only PostgreSQL's English message is recognised: with another `lc_messages`, a wrong password waits `DB_WAIT_SECONDS` and then fails with the generic message. N-2 is therefore documented, not fixed |
| Nit-2: a number too large for the shell (20 digits) made `[ -lt 1 ]` fail inside `if`, so the interval was accepted | Fixed: the check is now `! [ "$INTERVAL" -ge 1 ]`, which rejects `0`/`00` and a failing comparison alike |
| Nit-3: any `merge-base` failure (exit 128: a missing object, or a short id that became ambiguous) was reported as a force-push | Fixed: exit 1 reports a rewrite, any other failure says the check could not be made. The comparison uses full commit ids; log lines show 12 characters |
| Process: the second-round verification rebuilt the image and re-applied it to minikube without a separate approval, although AGENTS.md requires authorization covering each deployment | Accepted and recorded in the session (T4). This round changed no cluster state, so the cluster still runs the second-round scripts and image |

Re-verification, in throwaway containers only:

- Image `iacd-runtime:k8s` (dash):
  - `0`, `00`, `000`, `-1`, `1x`, `+5`, ` 5`, `99999999999999999999` and `9223372036854775808` exit 2; an empty value (default 60), `08`, `1` and `9223372036854775807` are accepted.
  - The ten bad paths of the second round still exit 2; `/source/.git`, `/source/repo.`, `/source/repo.git`, `/source/my repo.git` and `/source/.hidden/repo.git` are accepted.
  - A new commit logged "moved", a rewrite logged the WARNING and the old head was still present (`gc.auto=0`); with a stand-in `git` whose `merge-base` exits 128, the log said the check could not be made.
  - SIGTERM during the sleep: exit 0 after 2 ms; during a 5 s fetch: exit 0 after 3.5 s, when the fetch ended. As PID 1, `docker stop -t 30` took 0.7 s, exit 0.
- Throwaway `postgres:17` with fake passwords: a wrong password made `wait-for-db` exit 1 after 2.3 s with the fixed hint, the right one exit 0 after 2.4 s; neither output contained the URL or a password.
- Unit tests: 117 run, all passed, 4 skipped, no heartbeat warning (no module under test changed in this round).

## Update, 2026-12-16 (Europe/London): real model served outside the cluster

To resolve OF-27 without requiring GPU passthrough into minikube's Docker driver, a companion Kustomize overlay `k8s-real-model/` (next to `k8s/`) overrides `iacd-config` to set `ANALYZER_PROVIDER=ollama`, `ANALYZER_OLLAMA_URL=http://host.minikube.internal:11435`, `ANALYZER_NUM_CTX=16384` and `SOURCE_CONFIG_ID=k8s-real-model`. The base `k8s/` manifests keep `ANALYZER_PROVIDER=scripted` so machines without a GPU can still deploy the cluster unchanged.

- **Why outside the cluster:** the local minikube Docker driver node has no GPU device, while Docker Desktop on Windows can run `ollama/ollama:0.40.3` with `--gpus all` bound strictly to `127.0.0.1:11435` and sharing the existing `iacd-analysis_ollama_models` volume. Pods inside minikube reach that loopback port through `host.minikube.internal:11435` without listening on all network interfaces or modifying the Windows firewall.
- **Costs and limits:** operators must start and stop the external Ollama container alongside the cluster (it is not managed by `kubectl apply`); only one Ollama instance should hold the model in VRAM at a time on an 8 GiB GPU; and on Linux hosts the host-gateway address differs and has not been tested.
- **Verification (`iacd-model` profile, Windows 11, minikube v1.39.0, Kubernetes v1.37.0, `qwen3.5:4b-q4_K_M`):** all pods Running with 0 unexpected restarts; initial 5/5 real-model analysis completed (`synthetic=false`, `actual_model=qwen3.5:4b-q4_K_M`, 69.5 s cold-start call without tripping liveness); 2 approved sample candidates supported 1 cited answer and 1 `insufficient_evidence` response; AC-08 update detection read 1 of 5 commits via W1 plan reuse; AC-13 force-deleted worker recovery completed on retry with 0 duplicates and kept W1 plan reuse working after the replacement pod re-cloned the repository; stopping Ollama kept browsing up, returned 503 for questions and failed a new task cleanly with `provider_unavailable`, then Retry succeeded once Ollama restarted.

When this update was written, the ADR was still `Proposed` (OF-39); it was accepted later the same day. See [K8S_RUNTIME.md](../runbooks/K8S_RUNTIME.md) and the [session](../memory/sessions/2026-12-16-runtime-gaps.md).
