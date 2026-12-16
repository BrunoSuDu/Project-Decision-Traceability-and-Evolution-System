"""Repeated measurements of NFR-02 and NFR-03 on a running Compose stack.

Uses only the standard library and the docker CLI. Every `docker compose` call uses the current
environment or .env (COMPOSE_PROJECT_NAME, COMPOSE_FILE, ...), so point it at a stack made for this:
it adds review decisions, tasks and (nfr03) commits to a disposable source repository.

  python scripts/measure_nfr.py nfr02 --repeats 20 --out result.json
  python scripts/measure_nfr.py nfr03 --trials 20 --source <disposable repo> --out result.json

Acceptance criteria are the ones already in the engineering package:
  NFR-02  repeating the same source/configuration preserves unique record counts and approved edits
  NFR-03  interrupted tasks become Failed with an interruption message and can be retried without
          duplicate saved decisions
Times are reported without a pass mark, because the package defines no time limit.
"""

import argparse
import json
import random
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from uuid import uuid4

DEFAULT_API = "http://localhost:8000/api/v1/"
API = DEFAULT_API
INTERRUPTED = "Interrupted"


def get(path):
    with urllib.request.urlopen(API + path, timeout=30) as response:
        return json.load(response)["data"]


def post(path, **body):
    request = urllib.request.Request(API + path, json.dumps({"mutation_id": "nfr-" + uuid4().hex, **body}).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)["data"]


def compose(*args):
    return subprocess.run(["docker", "compose", *args], check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout


def sql(query):
    rows = compose("exec", "-T", "db", "psql", "-U", "decision_review", "-d", "decision_review", "-tAc", query)
    return rows.strip()


def wait(task_id, states, timeout, every=0.2):
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        task = get("tasks/" + task_id)
        if task["state"] in states:
            return task, time.monotonic() - started
        time.sleep(every)
    raise TimeoutError(f"{task_id} did not reach {states} within {timeout} s")


COUNTED = ("evidence", "change_sets", "analysis_runs", "candidates", "candidate_citations", "reviews")


def records():
    """Row counts plus a digest of every stored decision, its review state and its version."""
    counts = {table: int(sql(f"SELECT count(*) FROM {table}")) for table in COUNTED}
    digest = sql("SELECT md5(string_agg(id || review_state || version || current_content::text || original_proposal::text, "
                 "'|' ORDER BY id)) FROM candidates")
    approved = sql("SELECT md5(string_agg(id || version || current_content::text, '|' ORDER BY id)) "
                   "FROM candidates WHERE review_state = 'approved'")
    return {"counts": counts, "all_candidates_md5": digest, "approved_md5": approved}


def duplicates():
    return {
        "runs_sharing_an_analysis_key": int(sql("SELECT count(*) - count(DISTINCT analysis_key) FROM analysis_runs")),
        "change_sets_analysed_twice": int(sql("SELECT count(*) FROM (SELECT change_set_id, config_digest FROM analysis_runs "
                                              "GROUP BY 1, 2 HAVING count(*) > 1) d")),
        "repeated_candidates": int(sql("SELECT count(*) FROM (SELECT r.change_set_id, c.original_proposal->>'title' "
                                       "FROM candidates c JOIN analysis_runs r ON r.id = c.analysis_run_id "
                                       "GROUP BY 1, 2 HAVING count(*) > 1) d")),
    }


def reference():
    return get("workspace"), sql("SELECT config_reference FROM tasks ORDER BY queued_at DESC LIMIT 1")


def summarise(values):
    ordered = sorted(values)
    return {"n": len(ordered), "min": round(ordered[0], 2), "median": round(statistics.median(ordered), 2),
            "max": round(ordered[-1], 2)} if ordered else {"n": 0}


def nfr02(args):
    # Only a decision whose text a reviewer changed can show that edits are preserved.
    edits = int(sql("SELECT count(*) FROM candidates WHERE review_state = 'approved' "
                    "AND current_content->>'title' <> original_proposal->>'title'"))
    if not edits:
        print("No approved edit is stored: this run checks record counts and reuse only", flush=True)
    _, config = reference()
    before, rows = records(), []
    for number in range(1, args.repeats + 1):
        queued = post("tasks/sync", configuration_reference=config)
        if queued["outcome"] != "queued":
            raise SystemExit(f"Sync {number} was not queued: {queued}")
        task, took = wait(queued["task_id"], ("Completed", "Failed"), 600)
        reused = int(sql(f"SELECT count(*) FROM task_units WHERE task_id = '{task['id']}' AND reused"))
        after = records()
        rows.append({"repeat": number, "state": task["state"], "units": task["required_units"], "units_reused": reused,
                     "seconds": round(took, 2), "records_unchanged": after == before})
        print(rows[-1], flush=True)
    return {"criterion": "unique record counts and approved edits are preserved", "before": before, "after": records(),
            "approved_edits_at_start": edits, "duplicates": duplicates(), "repeats": rows,
            "summary": {"repeats": len(rows), "completed": sum(r["state"] == "Completed" for r in rows),
                        "approved_edits_at_start": edits, "units_checked": sum(r["units"] for r in rows), "units_reused": sum(r["units_reused"] for r in rows),
                        "repeats_with_any_change": sum(not r["records_unchanged"] for r in rows),
                        "seconds": summarise([r["seconds"] for r in rows])}}


def commit(source, name, number):
    git = ["git", "-C", source, "-c", "user.name=IACD Test Fixture", "-c", "user.email=fixture@example.invalid",
           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
    with open(f"{source}/{name}.txt", "w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"fixture {name} {number}\n")
    subprocess.run([*git, "add", "--all"], check=True, capture_output=True)
    subprocess.run([*git, "commit", "-m", f"feat: add fixture {name}"], check=True, capture_output=True)


def nfr03(args):
    chooser, rows, (_, config) = random.Random(args.seed), [], reference()
    run = uuid4().hex[:6]  # file names must be new, or a second run has nothing to commit
    for number in range(1, args.trials + 1):
        for part in range(args.commits):
            commit(args.source, f"{run}-t{number:02d}-{part}", number)
        queued = post("tasks/sync", configuration_reference=config)
        wait(queued["task_id"], ("Running",), 60, 0.05)
        if args.phase == "analysis":  # planning grows with history, so time the kill from the frozen plan
            limit = time.monotonic() + 180
            while (seen := get("tasks/" + queued["task_id"]))["required_units"] is None:
                if seen["state"] != "Running" or time.monotonic() > limit:
                    raise SystemExit(f"Trial {number} never froze its plan: {seen}")
                time.sleep(0.05)
        delay = chooser.uniform(0, args.max_delay)
        time.sleep(delay)
        compose("kill", "worker")
        killed = get("tasks/" + queued["task_id"])
        row = {"trial": number, "phase": "planning" if killed["required_units"] is None else "analysis",
               "kill_after_s": round(delay, 2), "state_when_killed": killed["state"],
               "units_done_when_killed": killed["completed_units"], "units": killed["required_units"]}
        try:  # NFR-04 side observation: stored records stay readable without a worker
            get("candidates?limit=1")
            row["browsing_available"] = True
        except OSError:
            row["browsing_available"] = False
        started = time.monotonic()
        compose("start", "worker")
        if killed["state"] != "Running":
            rows.append({**row, "counted": False})
            print(rows[-1], flush=True)
            continue
        failed, _ = wait(queued["task_id"], ("Failed",), 60, 0.1)
        row["recovery_s"] = round(time.monotonic() - started, 2)
        row["clear_message"] = (failed["error"] or "").startswith(INTERRUPTED)
        post(f"tasks/{queued['task_id']}/retry", expected_version=failed["version"])
        final, took = wait(queued["task_id"], ("Completed", "Failed"), 180)
        row.update(retry_state=final["state"], retry_s=round(took, 2), units=final["required_units"],
                   units_done=final["completed_units"], duplicates=sum(duplicates().values()), counted=True)
        # The scripted analyser proposes exactly one candidate per commit, so any loss or repeat shows here.
        commits = int(subprocess.run(["git", "-C", args.source, "rev-list", "--count", "HEAD"], check=True,
                                     capture_output=True, text=True).stdout)
        row["candidates_minus_commits"] = int(sql("SELECT count(*) FROM candidates")) - commits
        row["recovered"] = (row["clear_message"] and final["state"] == "Completed" and row["duplicates"] == 0
                            and row["candidates_minus_commits"] == 0)
        rows.append(row)
        print(row, flush=True)
    counted = [r for r in rows if r["counted"]]
    return {"criterion": "interrupted tasks become Failed with a clear message and retry without duplicate decisions",
            "seed": args.seed, "trials": rows, "duplicates": duplicates(),
            "summary": {"interruptions": len(counted),
                        "killed_while_planning": sum(r["phase"] == "planning" for r in counted),
                        "killed_while_analysing": sum(r["phase"] == "analysis" for r in counted),
                        "killed_with_new_units_already_saved": sum(
                            (r["units_done_when_killed"] or 0) > r["units"] - args.commits for r in counted),
                        "recovered": sum(r["recovered"] for r in counted),
                        "finished_before_the_kill": len(rows) - len(counted),
                        "browsing_available": sum(r["browsing_available"] for r in rows),
                        "recovery_s": summarise([r["recovery_s"] for r in counted])}}


def main():
    global API
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("measurement", choices=("nfr02", "nfr03"))
    parser.add_argument("--api", default=DEFAULT_API, help=f"Base API URL (default: {DEFAULT_API})")
    parser.add_argument("--out", required=True)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--trials", type=int, default=20)
    parser.add_argument("--source", help="nfr03: disposable Git repository that the stack analyses")
    parser.add_argument("--commits", type=int, default=3, help="nfr03: new commits per trial")
    parser.add_argument("--max-delay", type=float, default=8.0, help="nfr03: latest kill, in seconds after the phase starts")
    parser.add_argument("--phase", choices=("planning", "analysis"), default="analysis",
                        help="nfr03: count the delay from the task start or from its frozen plan")
    parser.add_argument("--seed", type=int, default=20261215)
    args = parser.parse_args()
    API = args.api.rstrip("/") + "/"
    if args.measurement == "nfr03" and not args.source:
        parser.error("nfr03 needs --source")
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result = {"nfr02": nfr02, "nfr03": nfr03}[args.measurement](args)
    result = {"measurement": args.measurement, "started_at": started,
              "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **result}
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, indent=1)
        handle.write("\n")
    print(json.dumps(result["summary"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
