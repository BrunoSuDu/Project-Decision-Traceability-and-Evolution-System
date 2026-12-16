"""Member C: task lifecycle, worker, polling, recovery and Web composition.

Uses a disposable Git fixture repository (fixture commits are not project commits) and
the scripted provider, so everything stored is labelled synthetic. Runs on SQLite by
default and on PostgreSQL when B's owned runner sets IACD_TEST_POSTGRES_URL.
"""

import json
import logging
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from review_app.contracts import ReviewInput
from review_app.database import AnalysisRun, Candidate, make_engine
from review_app.integrations import RetryInput, SyncInput
from review_app.storage import Store
from task_runtime.__main__ import build_app
from task_runtime.config import RuntimeConfig
from task_runtime.pipeline_bridge import ScriptedDemoProvider
from task_runtime.schema import SourceObservation, Task, TaskAttempt, TaskUnit, initialize_runtime
from task_runtime.service import RuntimeTaskService
from task_runtime.worker import INTERRUPTED, StaleAttempt, Worker
from tests.db_support import database_url


class CountingProvider(ScriptedDemoProvider):
    """Scripted provider that counts group calls and can fail chosen commits."""

    def __init__(self, fail_messages=(), empty_messages=()):
        super().__init__()
        self.groups, self.fail_messages, self.empty_messages = 0, set(fail_messages), set(empty_messages)

    def generate(self, step, prompt, schema):
        if step == "group":
            self.groups += 1
            if any(m in prompt for m in self.fail_messages):
                return "not json", None
            if any(m in prompt for m in self.empty_messages):
                return json.dumps({"candidates": []}), None
        return super().generate(step, prompt, schema)


@unittest.skipUnless(shutil.which("git"), "git is required")
class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="iacd-c-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "source"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        self.commit("README.md", "# Fixture\n", "docs: start the fixture project")
        self.commit("app.py", "print('hello')\n", "feat: add the app entry point")
        self.commit("ci.yml", "steps: [test]\n", "ci: run tests so that regressions are caught")
        self.url = database_url(self, self.tmp)
        self.config = RuntimeConfig(database_url=self.url, config_reference="fixture-source",
                                    repo_path=str(self.repo), repo_id="fixture", branch="main",
                                    provider="scripted", idle_sleep=0)
        self.engine = make_engine(self.url)
        self.addCleanup(self.engine.dispose)
        self.assertEqual(initialize_runtime(self.engine), "created")
        self.service = RuntimeTaskService(self.engine, self.config)
        self.provider = CountingProvider()
        self.worker = Worker(self.engine, self.config, self.provider)

    # ---- helpers -----------------------------------------------------------------------
    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=IACD Test Fixture",
                               "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name, content, message):
        (self.repo / name).write_text(content, encoding="utf-8")
        self.git("add", "--all")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def sync(self, mutation="m-1"):
        return self.service.sync(SyncInput(mutation_id=mutation, configuration_reference="fixture-source"))

    def count(self, model, *where):
        with self.service.sessions() as session:
            return session.scalar(select(func.count()).select_from(model).where(*where))

    def task(self, task_id):
        return self.service.detail(task_id)

    # ---- C-02: lifecycle ---------------------------------------------------------------
    def test_manual_sync_runs_to_completed_and_stores_synthetic_candidates(self):
        action = self.sync()
        self.assertEqual(action["outcome"], "queued")
        self.assertEqual(self.task(action["task_id"])["state"], "Queued")
        self.assertEqual(self.worker.run_once(), "Completed")
        detail = self.task(action["task_id"])
        self.assertEqual(detail["state"], "Completed")
        self.assertEqual((detail["completed_units"], detail["required_units"]), (3, 3))
        self.assertEqual(detail["target_revision"], self.git("rev-parse", "HEAD"))
        self.assertTrue(detail["manifest_id"].startswith("manifest-"))
        self.assertEqual([a["state"] for a in detail["attempts"]["items"]], ["Completed"])
        self.assertTrue(detail["synthetic"])
        self.assertEqual(self.count(AnalysisRun), 3)
        self.assertEqual(self.count(Candidate, Candidate.synthetic.is_(True)), 3)
        self.assertIsNone(self.worker.run_once())  # nothing else queued

    def test_sync_is_idempotent_and_single_active_task_is_enforced(self):
        first = self.sync("m-1")
        self.assertEqual(self.sync("m-1"), first)  # same request ID -> same receipt
        second = self.sync("m-2")
        self.assertEqual(second["outcome"], "already_active")
        self.assertEqual(second["task_id"], first["task_id"])
        with self.assertRaises(Exception) as caught:
            self.service.retry(first["task_id"], RetryInput(mutation_id="m-1", expected_version=1))
        self.assertEqual(caught.exception.status, 409)  # mutation ID reused for another action
        self.assertEqual(self.count(Task), 1)

    def test_zero_candidate_unit_is_still_a_success(self):
        self.provider.empty_messages = {"docs: start the fixture project"}
        action = self.sync()
        self.assertEqual(self.worker.run_once(), "Completed")
        self.assertEqual(self.count(AnalysisRun, AnalysisRun.candidate_count == 0), 1)
        self.assertEqual(self.task(action["task_id"])["state"], "Completed")

    # ---- C-03 / NFR-02: deduplication --------------------------------------------------
    def test_unchanged_source_creates_no_work_and_repeat_reuses_results(self):
        self.sync()
        self.worker.run_once()
        calls = self.provider.groups
        self.assertEqual(self.worker.poll_once(), "unchanged")
        self.assertEqual(self.count(Task), 1)
        again = self.sync("m-2")
        self.assertEqual(again["outcome"], "queued")
        self.assertEqual(self.worker.run_once(), "Completed")
        self.assertEqual(self.provider.groups, calls)  # no AI call for already analysed units
        self.assertEqual(self.count(AnalysisRun), 3)
        self.assertEqual(self.count(TaskUnit, TaskUnit.task_id == again["task_id"], TaskUnit.reused.is_(True)), 3)

    def test_new_commit_is_detected_and_approved_edit_survives(self):
        self.sync()
        self.worker.run_once()
        store = Store(self.engine)
        candidate = store.list_candidates()["items"][0]
        content = dict(store.candidate(candidate["id"])["current_content"])
        content["reason"] = {k: v for k, v in content["reason"].items() if k != "status"}
        content["title"] = "Reviewer title"
        store.review(candidate["id"], ReviewInput(expected_version=1, mutation_id="r-1", action="approve",
                                                  content=content), "fixture-reviewer", "Fixture reviewer")
        calls = self.provider.groups
        new_head = self.commit("NOTES.md", "notes\n", "docs: add notes")
        self.assertEqual(self.worker.poll_once(), "queued")
        self.assertEqual(self.worker.poll_once(), "already_active")
        self.assertEqual(self.worker.run_once(), "Completed")
        self.assertEqual(self.provider.groups, calls + 1)  # only the new unit was analysed
        saved = store.candidate(candidate["id"])
        self.assertEqual((saved["review_state"], saved["current_content"]["title"]), ("approved", "Reviewer title"))
        self.assertEqual(self.count(AnalysisRun), 4)
        with store.read_snapshot() as session:
            coverage = self.service.coverage(session)
        self.assertEqual(coverage["status"], "known")
        self.assertEqual(coverage["detected_revision"], new_head)
        self.assertEqual(coverage["analysis_coverage_revision"], new_head)
        self.assertEqual(coverage["pending_analysis_count"], 0)

    # ---- C-04 / NFR-03: failures, retry, interruption ----------------------------------
    def test_failed_unit_waits_for_manual_retry_and_resumes_without_duplicates(self):
        self.provider.fail_messages = {"feat: add the app entry point"}
        action = self.sync()
        with self.assertLogs("task_runtime.worker", level="WARNING"):
            self.assertEqual(self.worker.run_once(), "Failed")
        failed = self.task(action["task_id"])
        self.assertEqual(failed["state"], "Failed")
        self.assertIn("invalid_output", failed["error"])
        self.assertEqual(failed["completed_units"], 1)
        self.assertEqual(self.sync("m-2")["outcome"], "retry_required")
        self.assertEqual(self.worker.poll_once(), "retry_required")  # polling never recreates failed work
        self.assertEqual(self.count(Task), 1)
        with self.assertRaises(Exception) as caught:
            self.service.retry(action["task_id"], RetryInput(mutation_id="r-x", expected_version=1))
        self.assertEqual(caught.exception.status, 409)  # stale version
        self.provider.fail_messages = set()
        retried = self.service.retry(action["task_id"], RetryInput(mutation_id="r-1", expected_version=failed["version"]))
        self.assertEqual(retried["outcome"], "queued")
        self.assertEqual(self.service.retry(action["task_id"], RetryInput(mutation_id="r-1",
                                            expected_version=failed["version"])), retried)
        calls = self.provider.groups
        self.assertEqual(self.worker.run_once(), "Completed")
        self.assertEqual(self.provider.groups, calls + 2)  # only the two unfinished units
        done = self.task(action["task_id"])
        self.assertEqual([a["state"] for a in done["attempts"]["items"]], ["Completed", "Failed"])
        self.assertIn("invalid_output", done["attempts"]["items"][1]["error"])  # old error kept
        self.assertEqual(self.count(AnalysisRun), 3)

    def test_failed_task_still_blocks_new_commit_when_settings_are_unchanged(self):
        self.provider.fail_messages = {"feat: add the app entry point"}
        action = self.sync("m-unchanged-1")
        with self.assertLogs("task_runtime.worker", level="WARNING"):
            self.assertEqual(self.worker.run_once(), "Failed")
        self.commit("extra.py", "X = 1\n", "feat: commit after failure")
        self.assertEqual(self.worker.poll_once(), "retry_required")
        sync_again = self.sync("m-unchanged-2")
        self.assertEqual(sync_again["outcome"], "retry_required")
        self.assertEqual(sync_again["task_id"], action["task_id"])
        self.assertEqual(self.count(Task), 1)

    def test_changed_settings_allow_poll_to_queue_new_task_and_block_old_retry(self):
        self.provider.fail_messages = {"feat: add the app entry point"}
        first = self.sync("m-chg-poll-1")
        with self.assertLogs("task_runtime.worker", level="WARNING"):
            self.assertEqual(self.worker.run_once(), "Failed")
        failed_before = self.task(first["task_id"])

        # Change a digest-bearing setting under the same SOURCE_CONFIG_ID.
        changed_config = replace(self.config, max_diff_lines=150)
        changed_service = RuntimeTaskService(self.engine, changed_config)
        changed_worker = Worker(self.engine, changed_config, CountingProvider())

        # Retrying the old failed task under changed settings must be refused (409) without mutating it.
        with self.assertRaises(Exception) as caught:
            changed_service.retry(first["task_id"], RetryInput(mutation_id="r-stale-cfg",
                                                               expected_version=failed_before["version"]))
        self.assertEqual((caught.exception.status, caught.exception.code), (409, "task_configuration_changed"))
        self.assertIn("Sync", caught.exception.message)
        failed_after_retry_refusal = changed_service.detail(first["task_id"])
        self.assertEqual((failed_after_retry_refusal["state"], failed_after_retry_refusal["version"]),
                         ("Failed", failed_before["version"]))

        # Polling under the new settings queues a new task and completes; old Failed task is untouched.
        self.assertEqual(changed_worker.poll_once(), "queued")
        self.assertEqual(changed_worker.run_once(), "Completed")
        self.assertEqual(self.count(Task), 2)
        old_task = changed_service.detail(first["task_id"])
        self.assertEqual(old_task["state"], "Failed")
        self.assertEqual(old_task["error"], failed_before["error"])
        self.assertEqual(old_task["attempts"], failed_before["attempts"])

    def test_changed_settings_allow_manual_sync_and_new_failure_stops_looping(self):
        self.provider.fail_messages = {"feat: add the app entry point"}
        first = self.sync("m-chg-sync-1")
        with self.assertLogs("task_runtime.worker", level="WARNING"):
            self.assertEqual(self.worker.run_once(), "Failed")

        # Manual sync under changed settings queues a new task; if it also fails, polling stops looping.
        changed_config = replace(self.config, max_diff_lines=150)
        changed_service = RuntimeTaskService(self.engine, changed_config)
        failing_worker = Worker(self.engine, changed_config,
                                CountingProvider(fail_messages={"feat: add the app entry point"}))
        second = changed_service.sync(SyncInput(mutation_id="m-chg-sync-2",
                                                configuration_reference="fixture-source"))
        self.assertEqual(second["outcome"], "queued")
        self.assertNotEqual(second["task_id"], first["task_id"])
        with self.assertLogs("task_runtime.worker", level="WARNING"):
            self.assertEqual(failing_worker.run_once(), "Failed")
        self.assertEqual(failing_worker.poll_once(), "retry_required")
        self.assertEqual(changed_service.sync(SyncInput(mutation_id="m-chg-sync-3",
                                                        configuration_reference="fixture-source"))["outcome"],
                         "retry_required")
        self.assertEqual(self.count(Task), 2)

        # Changing settings again and using manual sync succeeds.
        third_config = replace(self.config, max_diff_lines=100)
        third_service = RuntimeTaskService(self.engine, third_config)
        ok_worker = Worker(self.engine, third_config, CountingProvider())
        third = third_service.sync(SyncInput(mutation_id="m-chg-sync-4",
                                             configuration_reference="fixture-source"))
        self.assertEqual(third["outcome"], "queued")
        self.assertEqual(ok_worker.run_once(), "Completed")
        self.assertEqual(self.count(Task), 3)

    def test_retry_idempotency_receipt_survives_later_settings_change(self):
        self.provider.fail_messages = {"feat: add the app entry point"}
        action = self.sync("m-idem-1")
        with self.assertLogs("task_runtime.worker", level="WARNING"):
            self.assertEqual(self.worker.run_once(), "Failed")
        failed = self.task(action["task_id"])

        # Retry succeeds BEFORE settings change.
        retry_cmd = RetryInput(mutation_id="r-idem-before-change", expected_version=failed["version"])
        original_receipt = self.service.retry(action["task_id"], retry_cmd)
        self.assertEqual(original_receipt["outcome"], "queued")

        # After settings change, replaying the exact same mutation_id still returns the saved receipt.
        changed_service = RuntimeTaskService(self.engine, replace(self.config, max_diff_lines=150))
        self.assertEqual(changed_service.retry(action["task_id"], retry_cmd), original_receipt)

    def test_interrupted_task_is_recovered_and_stale_attempt_cannot_write(self):
        action = self.sync()
        task_id, fence, number = self.worker.claim()
        self.assertEqual(self.task(task_id)["state"], "Running")
        # The worker "crashes" here. A new worker process starts:
        restarted = Worker(self.engine, self.config, CountingProvider())
        self.assertEqual(restarted.recover(), [task_id])
        detail = self.task(task_id)
        self.assertEqual((detail["state"], detail["error"]), ("Failed", INTERRUPTED))
        self.assertEqual(detail["attempts"]["items"][0]["state"], "Failed")
        with self.assertRaises(StaleAttempt):  # the old attempt's late write is refused by the fence
            with self.worker.sessions.begin() as session:
                self.worker._owned(session, task_id, fence)
        self.assertEqual(self.worker.execute(task_id, fence, number), "Stale")
        self.assertEqual(self.count(AnalysisRun), 0)
        self.service.retry(task_id, RetryInput(mutation_id="r-1", expected_version=detail["version"]))
        self.assertEqual(restarted.run_once(), "Completed")
        self.assertEqual(self.task(action["task_id"])["attempts"]["items"][0]["number"], 2)

    def test_missing_source_fails_with_a_safe_message(self):
        broken = replace(self.config, repo_path=str(self.tmp / "missing"))
        worker = Worker(self.engine, broken, CountingProvider())
        self.assertEqual(worker.poll_once(), "source_unavailable")
        self.assertEqual(self.count(SourceObservation, SourceObservation.error.is_not(None)), 1)
        self.sync()
        with self.assertLogs("task_runtime.worker", level="ERROR"):
            self.assertEqual(worker.run_once(), "Failed")
        error = self.service.list(5, None)["items"][0]["error"]
        self.assertIn("does not exist", error)
        self.assertNotIn(str(self.tmp), error)  # no host path leaked

    # ---- C-02 boundary: sources are read-only ------------------------------------------
    def test_source_repository_is_unchanged_by_a_run(self):
        before = (self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.git("count-objects", "-v"))
        self.sync()
        self.worker.run_once()
        self.worker.poll_once()
        after = (self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.git("count-objects", "-v"))
        self.assertEqual(before, after)

    # ---- R-09 composition: B's Web/API with C's real task service ---------------------
    def test_web_api_uses_the_real_task_service(self):
        with TestClient(build_app(self.config)) as client:
            workspace = client.get("/api/v1/workspace").json()["data"]["services"]
            self.assertTrue(workspace["tasks_connected"])
            self.assertEqual(workspace["configuration_reference"], "fixture-source")
            bad = client.post("/api/v1/tasks/sync", json={"mutation_id": "w-0", "configuration_reference": "other"})
            self.assertEqual(bad.status_code, 400)
            queued = client.post("/api/v1/tasks/sync", json={"mutation_id": "w-1",
                                                              "configuration_reference": "fixture-source"})
            self.assertEqual(queued.status_code, 202)
            task_id = queued.json()["data"]["task_id"]
            self.assertEqual(client.get("/api/v1/tasks").json()["data"][0]["state"], "Queued")
            self.assertEqual(self.worker.run_once(), "Completed")
            detail = client.get(f"/api/v1/tasks/{task_id}").json()["data"]
            self.assertEqual(detail["state"], "Completed")
            self.assertEqual(client.get(f"/api/v1/tasks/{task_id}/attempts").json()["data"]["items"][0]["number"], 1)
            self.assertEqual(client.get("/api/v1/tasks/task-unknown").status_code, 404)
            retry = client.post(f"/api/v1/tasks/{task_id}/retry", json={"mutation_id": "w-2", "expected_version": 1})
            self.assertEqual(retry.status_code, 409)
            self.worker.poll_once()
            coverage = client.get("/api/v1/coverage").json()["data"]
            self.assertEqual(coverage["status"], "known")
            self.assertEqual(coverage["pending_review_count"], 3)
            self.assertEqual(len(client.get("/api/v1/candidates").json()["data"]), 3)

    def test_runtime_schema_is_additive_and_reinitializes(self):
        self.assertEqual(initialize_runtime(self.engine), "verified")

    # ---- Kubernetes source mode: a bare single-branch clone, as k8s/source-sync.sh makes ----
    def test_bare_single_branch_clone_is_a_valid_source(self):
        bare = self.tmp / "repo.git"
        subprocess.run(["git", "clone", "--quiet", "--bare", "--single-branch", "--branch", "main",
                        str(self.repo), str(bare)], check=True, capture_output=True)
        worker = Worker(self.engine, replace(self.config, repo_path=str(bare)), CountingProvider())
        self.assertEqual(worker.poll_once(), "queued")
        self.assertEqual(worker.run_once(), "Completed")
        detail = self.service.list(5, None)["items"][0]
        self.assertEqual(detail["target_revision"], self.git("rev-parse", "HEAD"))
        self.assertEqual(self.count(AnalysisRun), 3)
        # The source-fetch sidecar's update: the same fetch into the bare copy; polling sees the new head.
        head = self.commit("lib.py", "VALUE = 1\n", "feat: add a library module")
        subprocess.run(["git", "-C", str(bare), "fetch", "--quiet", "origin", "+refs/heads/main:refs/heads/main"],
                       check=True, capture_output=True)
        self.assertEqual(worker.poll_once(), "queued")
        self.assertEqual(worker.run_once(), "Completed")
        self.assertEqual(self.service.list(5, None)["items"][0]["target_revision"], head)
        self.assertEqual(self.count(AnalysisRun), 4)  # only the new unit was analysed

    # ---- A-OF-13: a slow model call must not look like a dead worker; a stuck worker must ----
    def heartbeat_worker(self, provider):
        beat = self.tmp / "heartbeat"
        config = replace(self.config, heartbeat_path=str(beat), heartbeat_interval=0.02)
        return Worker(self.engine, config, provider), beat

    @staticmethod
    def fresh(beat, max_age=5):
        """True when the file holds a valid, recent heartbeat, as the healthcheck reads it."""
        try:
            stamp = datetime.fromisoformat(beat.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return (datetime.now(timezone.utc) - stamp).total_seconds() <= max_age

    @staticmethod
    def eventually(condition, seconds=3.0):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition():
                return True
            time.sleep(0.01)
        return condition()

    def test_heartbeat_is_refreshed_during_a_slow_model_call(self):
        seen = []
        test = self

        class SlowProvider(CountingProvider):
            def generate(self, step, prompt, schema):
                if step == "group" and not seen:
                    beat.write_text("stale", encoding="utf-8")  # the main loop writes nothing during the call
                    seen.append(test.eventually(lambda: test.fresh(beat)))
                return super().generate(step, prompt, schema)

        worker, beat = self.heartbeat_worker(SlowProvider())
        # On Windows, os.replace fails while this test has the file open for reading; the worker
        # logs a warning and succeeds on the next beat. Keep that expected warning out of the output.
        logger = logging.getLogger("task_runtime.worker")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.ERROR)
        stop = worker.start_heartbeat()
        try:
            self.sync()
            self.assertEqual(worker.run_once(), "Completed")
        finally:
            stop()
        self.assertEqual(seen, [True])  # the thread replaced "stale" with a valid timestamp

    def test_heartbeat_ages_when_no_model_call_is_running(self):
        worker, beat = self.heartbeat_worker(CountingProvider())
        stop = worker.start_heartbeat()
        try:
            beat.write_text("stale", encoding="utf-8")
            time.sleep(0.3)  # about 15 intervals with a main loop that is stuck outside a model call
            self.assertEqual(beat.read_text(encoding="utf-8"), "stale")
        finally:
            stop()

    def test_heartbeat_stops_when_a_model_call_outlives_its_budget(self):
        seen = []

        class HangingProvider(CountingProvider):
            def generate(self, step, prompt, schema):
                if step == "group" and not seen:
                    time.sleep(0.4)  # longer than the 0.2 s budget below
                    beat.write_text("stale", encoding="utf-8")
                    time.sleep(0.3)
                    seen.append(beat.read_text(encoding="utf-8"))
                return super().generate(step, prompt, schema)

        worker, beat = self.heartbeat_worker(HangingProvider())
        worker.provider.budget = 0.2
        stop = worker.start_heartbeat()
        try:
            self.sync()
            self.assertEqual(worker.run_once(), "Completed")
        finally:
            stop()
        self.assertEqual(seen, ["stale"])

    def test_run_forever_writes_a_heartbeat_and_stops_its_thread(self):
        worker, beat = self.heartbeat_worker(CountingProvider())
        worker.stopping = True  # as after SIGTERM: the loop ends at once
        worker.run_forever()
        self.assertTrue(self.fresh(beat))
        self.assertFalse(any(t.name == "worker-heartbeat" and t.is_alive() for t in threading.enumerate()))

    # ---- OF-26: startup recovery across every SOURCE_CONFIG_ID -------------------------
    def test_recover_across_configurations_fences_stale_writes_and_preserves_other_states(self):
        import io
        from task_runtime.logging_setup import clear_log_context, configure_logging
        from task_runtime.metrics import Exporter
        from tests.test_metrics import parse as parse_metrics

        cfg_a = replace(self.config, config_reference="config-a")
        cfg_b = replace(self.config, config_reference="config-b")
        cfg_q = replace(self.config, config_reference="config-queued")
        svc_a = RuntimeTaskService(self.engine, cfg_a)
        svc_b = RuntimeTaskService(self.engine, cfg_b)
        svc_q = RuntimeTaskService(self.engine, cfg_q)

        # Create a Completed task and a Failed task under config-a so we prove they stay untouched.
        done_id = svc_a.sync(SyncInput(mutation_id="a-done", configuration_reference="config-a"))["task_id"]
        wrk_a_done = Worker(self.engine, cfg_a, CountingProvider())
        self.assertEqual(wrk_a_done.run_once(), "Completed")
        done_before = svc_a.detail(done_id)

        fail_id = svc_a.sync(SyncInput(mutation_id="a-fail", configuration_reference="config-a"))["task_id"]
        wrk_a_fail = Worker(self.engine, replace(cfg_a, max_diff_lines=150),
                            CountingProvider(fail_messages={"feat: add the app entry point"}))
        with self.assertLogs("task_runtime.worker", level="WARNING"):
            self.assertEqual(wrk_a_fail.run_once(), "Failed")
        fail_before = svc_a.detail(fail_id)

        # Now start a Running task under config-a (using a changed setting so sync queues it).
        cfg_a_run = replace(cfg_a, max_diff_lines=120)
        svc_a_run = RuntimeTaskService(self.engine, cfg_a_run)
        wrk_a_run = Worker(self.engine, cfg_a_run, CountingProvider())
        run_id = svc_a_run.sync(SyncInput(mutation_id="a-run", configuration_reference="config-a"))["task_id"]
        claimed_id, old_fence, old_attempt = wrk_a_run.claim()
        self.assertEqual(claimed_id, run_id)
        with self.service.sessions() as session:
            before_row = session.get(Task, run_id)
            version_before, fence_before = before_row.version, before_row.fence

        # Also leave a Queued task under another configuration (config-queued); it must stay Queued.
        queued_id = svc_q.sync(SyncInput(mutation_id="q-1", configuration_reference="config-queued"))["task_id"]

        # Start a worker with config-b and capture JSON logs during recovery.
        wrk_b = Worker(self.engine, cfg_b, CountingProvider())
        root = logging.getLogger()
        saved_handlers, saved_level = list(root.handlers), root.level
        stream = io.StringIO()
        try:
            clear_log_context()
            configure_logging("json", "INFO", stream=stream)
            recovered = wrk_b.recover()
        finally:
            clear_log_context()
            root.handlers[:] = saved_handlers
            root.setLevel(saved_level)

        # 1. Config-a's Running task is now Failed with INTERRUPTED, attempt Failed, version & fence +1.
        self.assertEqual(recovered, [run_id])
        with self.service.sessions() as session:
            after_row = session.get(Task, run_id)
            self.assertEqual(after_row.state, "Failed")
            self.assertEqual(after_row.error, INTERRUPTED)
            self.assertEqual(after_row.version, version_before + 1)
            self.assertEqual(after_row.fence, fence_before + 1)
            attempt_row = session.get(TaskAttempt, (run_id, old_attempt))
            self.assertEqual((attempt_row.state, attempt_row.error), ("Failed", INTERRUPTED))

        # Structured log records tasks_recovered under config-a (the task's own config_reference).
        entries = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        rec_logs = [e for e in entries if e["event"] == "tasks_recovered"]
        self.assertEqual(len(rec_logs), 1)
        self.assertEqual(rec_logs[0]["config_reference"], "config-a")
        self.assertEqual(rec_logs[0]["task_id"], run_id)
        self.assertEqual(rec_logs[0]["recovered_count"], 1)

        # 2. Old worker's late write is rejected by the fence and creates no extra AnalysisRun.
        runs_before_stale = self.count(AnalysisRun)
        with self.assertRaises(StaleAttempt):
            with wrk_a_run.sessions.begin() as session:
                wrk_a_run._owned(session, run_id, old_fence)
        self.assertEqual(wrk_a_run.execute(run_id, old_fence, old_attempt), "Stale")
        self.assertEqual(self.count(AnalysisRun), runs_before_stale)

        # 3. Config-b's own new task runs to Completed normally.
        b_id = svc_b.sync(SyncInput(mutation_id="b-1", configuration_reference="config-b"))["task_id"]
        self.assertEqual(wrk_b.run_once(), "Completed")
        self.assertEqual(svc_b.detail(b_id)["state"], "Completed")

        # 5 & 6. Queued, Completed and prior Failed tasks of other configs were untouched.
        self.assertEqual(svc_q.detail(queued_id)["state"], "Queued")
        self.assertEqual(svc_a.detail(done_id), done_before)
        self.assertEqual(svc_a.detail(fail_id), fail_before)

        # 7. Metrics count the recovered attempt as interrupted and show 0 Running for config-a.
        exporter = Exporter(self.url, "config-b")
        self.addCleanup(exporter.engine.dispose)
        samples = parse_metrics(exporter.render())
        self.assertEqual(samples[("iacd_tasks", (("config_reference", "config-a"), ("state", "Running")))], 0)
        self.assertEqual(samples[("iacd_tasks", (("config_reference", "config-a"), ("state", "Failed")))], 2)
        self.assertEqual(samples[("iacd_task_attempts_finished_total", (("result", "interrupted"),))], 1)

        # 4. Switching back to config-a shows the failed task and Retry completes without duplicates.
        failed_detail = svc_a_run.detail(run_id)
        self.assertEqual((failed_detail["state"], failed_detail["error"]), ("Failed", INTERRUPTED))
        retried = svc_a_run.retry(run_id, RetryInput(mutation_id="a-retry", expected_version=failed_detail["version"]))
        self.assertEqual(retried["outcome"], "queued")
        runs_before_retry = self.count(AnalysisRun)
        self.assertEqual(wrk_a_run.run_once(), "Completed")
        self.assertEqual(svc_a_run.detail(run_id)["state"], "Completed")
        # Same commits under max_diff_lines=120 produce 3 new runs (no duplicates for run_id).
        self.assertEqual(self.count(AnalysisRun), runs_before_retry + 3)
        self.assertEqual(self.count(TaskUnit, TaskUnit.task_id == run_id, TaskUnit.state == "completed"), 3)

    def test_recover_groups_logs_by_each_tasks_own_config_reference(self):
        import io
        from task_runtime.logging_setup import clear_log_context, configure_logging

        cfg_one = replace(self.config, config_reference="cfg-one")
        cfg_two = replace(self.config, config_reference="cfg-two")
        cfg_three = replace(self.config, config_reference="cfg-three")
        svc_one = RuntimeTaskService(self.engine, cfg_one)
        svc_two = RuntimeTaskService(self.engine, cfg_two)

        id_one = svc_one.sync(SyncInput(mutation_id="g-1", configuration_reference="cfg-one"))["task_id"]
        id_two = svc_two.sync(SyncInput(mutation_id="g-2", configuration_reference="cfg-two"))["task_id"]
        self.assertEqual(Worker(self.engine, cfg_one, CountingProvider()).claim()[0], id_one)
        self.assertEqual(Worker(self.engine, cfg_two, CountingProvider()).claim()[0], id_two)

        wrk_three = Worker(self.engine, cfg_three, CountingProvider())
        wrk_three.stopping = True
        root = logging.getLogger()
        saved_handlers, saved_level = list(root.handlers), root.level
        stream = io.StringIO()
        try:
            clear_log_context()
            configure_logging("json", "INFO", stream=stream)
            wrk_three.run_forever()
        finally:
            clear_log_context()
            root.handlers[:] = saved_handlers
            root.setLevel(saved_level)

        entries = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        rec_logs = {e["config_reference"]: e for e in entries if e["event"] == "tasks_recovered"}
        self.assertEqual(set(rec_logs), {"cfg-one", "cfg-two"})
        self.assertEqual(rec_logs["cfg-one"]["task_id"], id_one)
        self.assertEqual(rec_logs["cfg-two"]["task_id"], id_two)
        # Worker startup log still reports cfg-three (outer log context restored cleanly).
        started = next(e for e in entries if e["event"] == "worker_started")
        self.assertEqual(started["config_reference"], "cfg-three")


class ConfigurationTests(unittest.TestCase):
    """NFR-06: the same code runs with two supported configurations, set outside the code."""

    def test_two_configurations_from_environment(self):
        import os
        from unittest import mock
        local = {"DATABASE_URL": "sqlite:///local.sqlite3", "SOURCE_REPO_PATH": "./demo", "ANALYZER_PROVIDER": "scripted"}
        docker = {"DATABASE_URL": "postgresql+psycopg://u:secret-password@db:5432/x", "SOURCE_REPO_PATH": "/repo",
                  "SOURCE_REPO_ID": "git-CI-tutorial-LAIA", "ANALYZER_PROVIDER": "ollama",
                  "POLL_INTERVAL_SECONDS": "60", "SOURCE_CONFIG_ID": "laia-main"}
        with mock.patch.dict(os.environ, local, clear=True):
            a = RuntimeConfig.from_env()
        with mock.patch.dict(os.environ, docker, clear=True):
            b = RuntimeConfig.from_env()
        self.assertTrue(a.synthetic)
        self.assertFalse(b.synthetic)
        self.assertEqual((b.poll_interval, b.config_reference, b.model), (60, "laia-main", "qwen3.5:4b-q4_K_M"))
        self.assertNotEqual(a.config_digest, b.config_digest)
        self.assertNotIn("secret-password", json.dumps(b.describe()) + json.dumps(b.requested()))
        with mock.patch.dict(os.environ, {**docker, "ANALYZER_PROVIDER": "gpt"}, clear=True):
            with self.assertRaises(RuntimeError):
                RuntimeConfig.from_env()

    def test_heartbeat_interval_is_operational_only(self):
        import os
        from unittest import mock
        base = {"DATABASE_URL": "sqlite://", "SOURCE_REPO_PATH": "/repo"}
        with mock.patch.dict(os.environ, base, clear=True):
            default = RuntimeConfig.from_env()
        with mock.patch.dict(os.environ, {**base, "WORKER_HEARTBEAT_SECONDS": "5"}, clear=True):
            tuned = RuntimeConfig.from_env()
        self.assertEqual((default.heartbeat_interval, tuned.heartbeat_interval), (15, 5))
        self.assertEqual(default.config_digest, tuned.config_digest)  # no new analysis keys
        with mock.patch.dict(os.environ, {**base, "WORKER_HEARTBEAT_SECONDS": "0"}, clear=True):
            with self.assertRaises(RuntimeError):
                RuntimeConfig.from_env()
        with self.assertRaises(RuntimeError):
            replace(default, heartbeat_interval=0)


if __name__ == "__main__":
    unittest.main()
