#!/usr/bin/env bash
# End-to-end evidence run: PostgreSQL + Web/API + worker as separate processes.
set -u
S=${E2E_DIR:?set E2E_DIR to a scratch folder containing demo-source}
APP=$(cd "$(dirname "$0")/.." && pwd)
PY=${PYTHON:-python}
export DATABASE_URL=${DATABASE_URL:?set DATABASE_URL to an empty disposable database}
export SOURCE_CONFIG_ID=demo-source SOURCE_REPO_PATH=$S/demo-source SOURCE_REPO_ID=synthetic-demo SOURCE_BRANCH=main
export ANALYZER_PROVIDER=scripted ANALYZER_SCRIPTED_DELAY=0.4 POLL_INTERVAL_SECONDS=3 WORKER_IDLE_SECONDS=1
export WORKER_HEARTBEAT_PATH=$S/heartbeat REVIEWER_ID=demo-reviewer REVIEWER_NAME="Demo reviewer"
cd $APP
H="Content-Type: application/json"; U=http://127.0.0.1:8000
step(){ echo; echo "===== $* ====="; }
j(){ $PY -c "import json,sys; d=json.load(sys.stdin); print(json.dumps(d.get('data', d), indent=1)[:${2:-1500}])"; }
tasks(){ curl -s $U/api/v1/tasks | $PY -c "import json,sys; [print(t['id'][:14], t['state'].ljust(9), t['kind'].ljust(30), 'units', t['completed_units'], '/', t['required_units'], 'target', (t['target_revision'] or '-')[:7], '|', t['error'] or '') for t in json.load(sys.stdin)['data']]"; }
start_web(){ $PY -m task_runtime web --port 8000 >>$S/web.log 2>&1 & echo $! >$S/web.pid; sleep 3; }
start_worker(){ $PY -m task_runtime worker >>$S/worker.log 2>&1 & echo $! >$S/worker.pid; sleep 1; }
wait_state(){ for i in $(seq 1 60); do s=$(curl -s $U/api/v1/tasks/$1 | $PY -c "import json,sys; print(json.load(sys.stdin)['data']['state'])"); [ "$s" = "$2" ] && return 0; sleep 0.5; done; echo "timeout waiting $2 (now $s)"; }

step "1. init-db (B schema v2 + C runtime schema v1)"; $PY -m task_runtime init-db
step "2. start web + worker as separate processes"; start_web; start_worker
curl -s $U/health | j; curl -s $U/api/v1/workspace | j 600
step "3. manual sync via the Web API"; R=$(curl -s -X POST $U/api/v1/tasks/sync -H "$H" -d '{"mutation_id":"demo-sync-1","configuration_reference":"demo-source"}'); echo "$R" | j; T1=$(echo "$R" | $PY -c "import json,sys; print(json.load(sys.stdin)['data']['task_id'])")
step "   same request ID again (idempotent receipt)"; curl -s -X POST $U/api/v1/tasks/sync -H "$H" -d '{"mutation_id":"demo-sync-1","configuration_reference":"demo-source"}' | j
wait_state $T1 Completed; tasks
step "4. task detail"; curl -s $U/api/v1/tasks/$T1 | j 900
step "5. unchanged source: poll creates no work (wait 2 poll intervals)"; sleep 7; tasks
step "6. new commit on the source -> automatic detection"
(cd $SOURCE_REPO_PATH && echo "notes" > NOTES.md && git add -A && git -c user.name="Synthetic Demo" -c user.email=demo@example.invalid commit -qm "docs: add design notes")
sleep 6; tasks; grep -E "Detected|Froze" $S/worker.log | tail -2
step "7. crash: kill -9 the worker in the middle of a task"
(cd $SOURCE_REPO_PATH && echo "x" > extra.txt && git add -A && git -c user.name="Synthetic Demo" -c user.email=demo@example.invalid commit -qm "chore: add extra file")
export ANALYZER_SCRIPTED_DELAY=3; kill $(cat $S/worker.pid); sleep 1; start_worker; sleep 5
T3=$(curl -s $U/api/v1/tasks | $PY -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])"); wait_state $T3 Running; sleep 1
kill -9 $(cat $S/worker.pid); echo "worker killed (SIGKILL) while running $T3"; tasks
step "8. restart worker -> startup recovery marks the task Failed (interrupted)"; export ANALYZER_SCRIPTED_DELAY=0.4; start_worker; sleep 2; tasks
step "   a sync now says retry_required (failed work is not silently replaced)"; curl -s -X POST $U/api/v1/tasks/sync -H "$H" -d '{"mutation_id":"demo-sync-2","configuration_reference":"demo-source"}' | j
step "9. manual retry via the Web API"; V=$(curl -s $U/api/v1/tasks/$T3 | $PY -c "import json,sys; print(json.load(sys.stdin)['data']['version'])")
curl -s -X POST $U/api/v1/tasks/$T3/retry -H "$H" -d "{\"mutation_id\":\"demo-retry-1\",\"expected_version\":$V}" | j
wait_state $T3 Completed; tasks; curl -s $U/api/v1/tasks/$T3/attempts | j 700
step "10. restart web and worker: records persist in PostgreSQL"; kill $(cat $S/worker.pid) $(cat $S/web.pid); sleep 2; start_web; start_worker; tasks
curl -s "$U/api/v1/candidates?limit=100" | $PY -c "import json,sys; d=json.load(sys.stdin)['data']; print(len(d),'candidates, synthetic =', {c['synthetic'] for c in d})"
step "11. coverage"; curl -s $U/api/v1/coverage | j 1400
step "12. source repository still untouched"; (cd $SOURCE_REPO_PATH && git status --porcelain && git log --oneline | head -3)
