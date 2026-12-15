"""Tests for task-linked diagnostic logs (TN-09 / SC-09)."""

import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager, redirect_stderr
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest import mock

import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import text

from review_app.database import make_engine
from review_app.integrations import SyncInput
from review_app.storage import DomainError
from task_runtime import pipeline_bridge as bridge
from task_runtime.__main__ import build_app, main as runtime_main
from task_runtime.config import RuntimeConfig
from task_runtime.logging_setup import (
    JsonFormatter,
    TextFormatter,
    clear_log_context,
    configure_logging,
    current_log_context,
)
from task_runtime.pipeline_bridge import ScriptedDemoProvider
from task_runtime.schema import initialize_runtime
from task_runtime.service import RuntimeTaskService
from task_runtime.worker import Worker

# Ensure pipeline/ is importable for analyze_units exception classes.
if str(bridge.PIPELINE) not in sys.path:
    sys.path.insert(0, str(bridge.PIPELINE))
import analyze_units  # noqa: E402


class _LogCaptureMixin:
    """Capture structured logs cleanly without leaking stray lines into unittest output."""

    @contextmanager
    def capture_logs(self, log_format="json", log_level="DEBUG"):
        root = logging.getLogger()
        saved_handlers = list(root.handlers)
        saved_level = root.level
        uvicorn_names = ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")
        saved_uvicorn = {
            name: (
                list(logging.getLogger(name).handlers),
                logging.getLogger(name).level,
                logging.getLogger(name).propagate,
            )
            for name in uvicorn_names
        }
        stream = io.StringIO()
        try:
            clear_log_context()
            configure_logging(log_format=log_format, log_level=log_level, stream=stream)
            yield stream
        finally:
            clear_log_context()
            root.handlers[:] = saved_handlers
            root.setLevel(saved_level)
            for name, (handlers, level, propagate) in saved_uvicorn.items():
                lg = logging.getLogger(name)
                lg.handlers[:] = handlers
                lg.setLevel(level)
                lg.propagate = propagate

    @staticmethod
    def parse_json_lines(stream):
        lines = [line for line in stream.getvalue().splitlines() if line.strip()]
        return [json.loads(line) for line in lines]


class LoggingConfigTests(_LogCaptureMixin, unittest.TestCase):
    def test_log_settings_defaults_validation_and_digest_invariance(self):
        base = {"DATABASE_URL": "sqlite://", "SOURCE_REPO_PATH": "/repo"}
        with mock.patch.dict(os.environ, base, clear=True):
            default = RuntimeConfig.from_env()
        self.assertEqual((default.log_format, default.log_level), ("text", "INFO"))

        with mock.patch.dict(os.environ, {**base, "LOG_FORMAT": "JSON", "LOG_LEVEL": "debug"}, clear=True):
            tuned = RuntimeConfig.from_env()
        self.assertEqual((tuned.log_format, tuned.log_level), ("json", "DEBUG"))
        # Operational only: changing log settings must not alter analysis keys.
        self.assertEqual(default.config_digest, tuned.config_digest)
        self.assertEqual(tuned.describe()["log_format"], "json")
        self.assertEqual(tuned.describe()["log_level"], "DEBUG")

        with mock.patch.dict(os.environ, {**base, "LOG_FORMAT": "xml"}, clear=True):
            with self.assertRaises(RuntimeError) as caught:
                RuntimeConfig.from_env()
            self.assertIn("LOG_FORMAT", str(caught.exception))

        with mock.patch.dict(os.environ, {**base, "LOG_LEVEL": "VERBOSE"}, clear=True):
            with self.assertRaises(RuntimeError) as caught:
                RuntimeConfig.from_env()
            self.assertIn("LOG_LEVEL", str(caught.exception))

    def test_cli_rejects_invalid_log_settings_at_startup(self):
        base = {"DATABASE_URL": "sqlite://", "SOURCE_REPO_PATH": "/repo"}
        for bad_env, expected in (
            ({**base, "LOG_FORMAT": "yaml"}, "LOG_FORMAT"),
            ({**base, "LOG_LEVEL": "TRACE"}, "LOG_LEVEL"),
        ):
            stderr = io.StringIO()
            with mock.patch.dict(os.environ, bad_env, clear=True), redirect_stderr(stderr):
                code = runtime_main(["worker", "--once"])
            self.assertEqual(code, 2)
            self.assertIn(expected, stderr.getvalue())

    def test_uvicorn_loggers_route_through_configured_formatter(self):
        with self.capture_logs("json", "INFO") as stream:
            uvicorn.Config(app=lambda *a, **kw: None, log_config=None, log_level="info").configure_logging()
            logging.getLogger("uvicorn.error").info("Application startup complete.")
            logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:1234", "GET", "/health", "1.1", 200)
        entries = self.parse_json_lines(stream)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["logger"], "uvicorn.error")
        self.assertEqual(entries[0]["event"], "log")
        self.assertEqual(entries[1]["logger"], "uvicorn.access")
        self.assertEqual(entries[1]["event"], "http_access")
        self.assertIn("/health", entries[1]["message"])

    def test_sqlalchemy_statement_error_parameters_hidden_in_formatter(self):
        engine = make_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        # Confirm B's engine currently leaves hide_parameters=False (OF-33).
        self.assertFalse(engine.hide_parameters)
        marker = "SENSITIVE_SQL_PARAM_MARKER_4409"
        for fmt in ("json", "text"):
            with self.capture_logs(fmt, "ERROR") as stream:
                try:
                    with engine.begin() as conn:
                        conn.execute(text("INSERT INTO missing_table VALUES (:body)"), {"body": marker})
                except Exception:
                    logging.getLogger("task_runtime.worker").error(
                        "Unexpected worker error (OperationalError).",
                        exc_info=True,
                        extra={"event": "task_failed", "error_code": "unexpected", "error_type": "OperationalError"},
                    )
            output = stream.getvalue()
            self.assertNotIn(marker, output)
            self.assertIn("hide_parameters=True", output)


@unittest.skipUnless(shutil.which("git"), "git is required")
class TaskDiagnosticLogTests(_LogCaptureMixin, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="iacd-logs-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "source"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        self.commit("README.md", "# Fixture\n", "docs: initialise fixture")
        self.commit("app.py", "print('hello')\n", "feat: add app entry point")
        self.db_path = self.tmp / "runtime.sqlite3"
        self.url = f"sqlite:///{self.db_path.as_posix()}"
        self.config = RuntimeConfig(
            database_url=self.url,
            config_reference="log-fixture",
            repo_path=str(self.repo),
            repo_id="log-fixture-repo",
            branch="main",
            provider="scripted",
            worker_id="worker-test",
            idle_sleep=0,
        )
        self.engine = make_engine(self.url)
        self.addCleanup(self.engine.dispose)
        initialize_runtime(self.engine)
        self.service = RuntimeTaskService(self.engine, self.config)

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=IACD Test Fixture",
             "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
            check=True, capture_output=True, text=True,
        ).stdout.strip()

    def commit(self, name, content, message):
        (self.repo / name).write_text(content, encoding="utf-8")
        self.git("add", "--all")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def sync(self, mutation="m-1"):
        return self.service.sync(SyncInput(mutation_id=mutation, configuration_reference="log-fixture"))

    def test_json_and_text_formats_and_lifecycle_events(self):
        worker = Worker(self.engine, self.config, ScriptedDemoProvider())
        with self.capture_logs("json", "DEBUG") as stream:
            self.assertEqual(worker.poll_once(), "queued")
            self.assertEqual(worker.poll_once(), "already_active")
            self.assertEqual(worker.run_once(), "Completed")
            self.assertEqual(worker.poll_once(), "unchanged")

        entries = self.parse_json_lines(stream)
        self.assertTrue(entries)
        required = {"ts", "level", "logger", "event", "message"}
        for entry in entries:
            self.assertTrue(required.issubset(entry.keys()))
            # Valid UTC ISO-8601 timestamp with milliseconds.
            parsed_ts = datetime.fromisoformat(entry["ts"])
            self.assertIsNotNone(parsed_ts.tzinfo)
            self.assertIn(".", entry["ts"])
            # Absent fields must be omitted, never null.
            for key, value in entry.items():
                self.assertIsNotNone(value, f"Field {key} was null in {entry}")

        events = [e["event"] for e in entries]
        for expected in (
            "task_queued", "poll_result", "task_claimed", "plan_frozen",
            "unit_started", "model_call", "unit_completed", "task_completed",
        ):
            self.assertIn(expected, events)

        queued = next(e for e in entries if e["event"] == "task_queued")
        self.assertEqual(queued["trigger"], "poll")
        self.assertEqual(queued["head_revision"], self.git("rev-parse", "HEAD"))
        self.assertIn("Detected", queued["message"])

        # Idle poll outcomes log at DEBUG so they do not flood INFO logs.
        idle_polls = [e for e in entries if e["event"] == "poll_result" and e["outcome"] in {"unchanged", "already_active"}]
        self.assertEqual({e["outcome"] for e in idle_polls}, {"unchanged", "already_active"})
        self.assertTrue(all(e["level"] == "DEBUG" for e in idle_polls))

        frozen = next(e for e in entries if e["event"] == "plan_frozen")
        self.assertIn("Froze", frozen["message"])
        self.assertEqual(frozen["stage"], "plan")
        self.assertEqual(frozen["units"], 2)

        model_calls = [e for e in entries if e["event"] == "model_call"]
        self.assertTrue(model_calls)
        self.assertEqual({e["step"] for e in model_calls}, {"file", "commit", "group"})
        self.assertTrue(all(e["outcome"] == "ok" and "duration_ms" in e and e["requested_model"] == "none" for e in model_calls))

        completed = next(e for e in entries if e["event"] == "task_completed")
        self.assertEqual(completed["stage"], "finish")
        self.assertEqual(completed["units"], 2)
        self.assertIn("duration_ms", completed)

        # Text format carries key=value context suffix for grep <task_id>.
        task_id = self.sync("m-text")["task_id"]
        with self.capture_logs("text", "INFO") as text_stream:
            self.assertEqual(worker.run_once(), "Completed")
        text_lines = [line for line in text_stream.getvalue().splitlines() if line.strip()]
        matching = [line for line in text_lines if task_id in line]
        self.assertEqual(len(matching), len(text_lines))
        self.assertTrue(any("event=unit_completed" in line and "reused=true" in line for line in matching))
        self.assertTrue(any("event=task_completed" in line and f"task_id={task_id}" in line for line in matching))

    def test_controlled_analysis_failure_on_commit_step(self):
        class FailCommitProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                if step == "commit":
                    raise analyze_units.ProviderUnavailable("No response from http://127.0.0.1:9/api/chat: connection refused")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, FailCommitProvider())
        task_id = self.sync("m-commit-fail")["task_id"]

        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.run_once(), "Failed")

        entries = self.parse_json_lines(stream)
        failed_events = [e for e in entries if e["event"] == "task_failed"]
        self.assertEqual(len(failed_events), 1)
        rec = failed_events[0]
        detail = self.service.detail(task_id)

        self.assertEqual(rec["level"], "ERROR")
        self.assertEqual(rec["task_id"], task_id)
        self.assertEqual(rec["attempt"], 1)
        self.assertEqual(rec["stage"], "analyse")
        self.assertEqual(rec["step"], "commit")
        self.assertTrue(rec["unit_id"].startswith("cs-"))
        self.assertEqual(rec["unit_position"], "1/2")
        self.assertEqual(rec["error_code"], "provider_unavailable")
        self.assertEqual(rec["error_type"], "ProviderUnavailable")
        self.assertEqual(rec["message"], detail["error"])
        self.assertNotIn("exc", rec)

        model_failures = [e for e in entries if e["event"] == "model_call" and e["outcome"] != "ok"]
        self.assertEqual(len(model_failures), 1)
        self.assertEqual(model_failures[0]["step"], "commit")
        self.assertEqual(model_failures[0]["outcome"], "ProviderUnavailable")

    def test_source_failure_logs_plan_stage(self):
        broken = replace(self.config, repo_path=str(self.tmp / "does-not-exist"))
        worker = Worker(self.engine, broken, ScriptedDemoProvider())
        task_id = self.sync("m-src-fail")["task_id"]

        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.poll_once(), "source_unavailable")
            self.assertEqual(worker.run_once(), "Failed")

        entries = self.parse_json_lines(stream)
        poll_fail = next(e for e in entries if e["event"] == "poll_result")
        self.assertEqual(poll_fail["stage"], "source")
        self.assertEqual(poll_fail["outcome"], "source_unavailable")
        self.assertEqual(poll_fail["error_code"], "source_error")

        failed_events = [e for e in entries if e["event"] == "task_failed"]
        self.assertEqual(len(failed_events), 1)
        rec = failed_events[0]
        self.assertEqual(rec["task_id"], task_id)
        self.assertEqual(rec["stage"], "plan")
        self.assertEqual(rec["error_code"], "source_error")
        self.assertEqual(rec["error_type"], "SourceError")
        self.assertEqual(rec["message"], self.service.detail(task_id)["error"])
        self.assertNotIn("unit_id", rec)
        self.assertNotIn("step", rec)

    def test_storage_domain_error_logs_store_stage_and_b_code(self):
        worker = Worker(self.engine, self.config, ScriptedDemoProvider())
        task_id = self.sync("m-store-fail")["task_id"]

        def reject_store(*args, **kwargs):
            raise DomainError("analysis_key_conflict", "The completed key belongs to different input", 409)

        with self.capture_logs("json", "INFO") as stream:
            with mock.patch.object(worker.store, "store_analysis", side_effect=reject_store):
                self.assertEqual(worker.run_once(), "Failed")

        entries = self.parse_json_lines(stream)
        failed_events = [e for e in entries if e["event"] == "task_failed"]
        self.assertEqual(len(failed_events), 1)
        rec = failed_events[0]
        self.assertEqual(rec["task_id"], task_id)
        self.assertEqual(rec["stage"], "store")
        self.assertEqual(rec["error_code"], "analysis_key_conflict")
        self.assertEqual(rec["error_type"], "DomainError")
        self.assertTrue(rec["unit_id"].startswith("cs-"))
        self.assertEqual(rec["unit_position"], "1/2")
        self.assertNotIn("step", rec)
        self.assertEqual(rec["message"], self.service.detail(task_id)["error"])

    def test_unexpected_exception_logs_traceback_while_task_keeps_generic_message(self):
        class CrashProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                if step == "group":
                    raise RuntimeError("unexpected internal crash detail")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, CrashProvider())
        task_id = self.sync("m-crash")["task_id"]

        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.run_once(), "Failed")

        entries = self.parse_json_lines(stream)
        failed_events = [e for e in entries if e["event"] == "task_failed"]
        self.assertEqual(len(failed_events), 1)
        rec = failed_events[0]
        detail = self.service.detail(task_id)

        self.assertEqual(detail["error"], "Unexpected worker error (RuntimeError).")
        self.assertEqual(rec["message"], detail["error"])
        self.assertEqual(rec["stage"], "analyse")
        self.assertEqual(rec["step"], "group")
        self.assertEqual(rec["error_code"], "unexpected")
        self.assertEqual(rec["error_type"], "RuntimeError")
        self.assertIn("exc", rec)
        self.assertIn("RuntimeError: unexpected internal crash detail", rec["exc"])
        self.assertNotIn("unexpected internal crash detail", detail["error"])

    def test_context_propagation_to_external_logger_and_cleanup_after_task(self):
        external_logger = logging.getLogger("review_app.storage")

        class LoggingProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                if step == "file":
                    external_logger.info("Simulated B/A internal diagnostic line")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, LoggingProvider())
        task_id = self.sync("m-ctx")["task_id"]

        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.run_once(), "Completed")
            logging.getLogger("task_runtime.worker").info("Post-task idle log line", extra={"event": "idle_check"})

        entries = self.parse_json_lines(stream)
        external = [e for e in entries if e["logger"] == "review_app.storage"]
        self.assertTrue(external)
        self.assertTrue(all(e.get("task_id") == task_id and e.get("attempt") == 1 for e in external))

        idle = next(e for e in entries if e["event"] == "idle_check")
        self.assertNotIn("task_id", idle)
        self.assertNotIn("attempt", idle)
        self.assertEqual(current_log_context(), {})

    def test_heartbeat_thread_carries_active_task_context(self):
        # Point heartbeat_path inside a non-existent directory so os.replace raises OSError
        # from the background heartbeat thread during a slow model call.
        bad_beat = self.tmp / "missing-dir" / "heartbeat"
        cfg = replace(self.config, heartbeat_path=str(bad_beat), heartbeat_interval=0.02)

        class SlowProvider(ScriptedDemoProvider):
            def __init__(self):
                super().__init__()
                self.slept = False

            def generate(self, step, prompt, schema):
                if step == "group" and not self.slept:
                    self.slept = True
                    time.sleep(0.15)
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, cfg, SlowProvider())
        task_id = self.sync("m-hb")["task_id"]

        with self.capture_logs("json", "WARNING") as stream:
            stop = worker.start_heartbeat()
            try:
                self.assertEqual(worker.run_once(), "Completed")
            finally:
                stop()

        entries = self.parse_json_lines(stream)
        hb_warnings = [e for e in entries if e["event"] == "heartbeat_failed" and e.get("step") == "group"]
        self.assertTrue(hb_warnings, f"Expected heartbeat_failed during group step, got {entries}")
        self.assertEqual(hb_warnings[0]["task_id"], task_id)
        self.assertEqual(hb_warnings[0]["attempt"], 1)
        self.assertEqual(hb_warnings[0]["stage"], "analyse")
        self.assertEqual(hb_warnings[0]["worker_id"], "worker-test")

    def test_no_credentials_or_source_or_model_content_leaked_in_either_format(self):
        secret_password = "UNIQUE_FAKE_DB_PASS_90210"
        diff_marker = "UNIQUE_DIFF_SECRET_MARKER_1111"
        commit_marker = "UNIQUE_COMMIT_MSG_MARKER_2222"
        raw_ok_marker = "UNIQUE_RAW_MODEL_OK_MARKER_3333"
        raw_bad_marker = "UNIQUE_RAW_MODEL_BAD_MARKER_4444"

        self.commit("secret_case.py", f"TOKEN = '{diff_marker}'\n", f"feat: {commit_marker}")
        cfg_with_secret_url = replace(
            self.config,
            database_url=f"postgresql+psycopg://decision_review:{secret_password}@db:5432/decision_review",
        )

        class MarkerProvider(ScriptedDemoProvider):
            def __init__(self, fail=False):
                super().__init__()
                self.fail = fail

            def generate(self, step, prompt, schema):
                if step == "file":
                    return json.dumps({"summary": f"Summary with {raw_ok_marker}", "stated_reasons": []}), "mock-model"
                if step == "group" and self.fail:
                    return f"not-json {raw_bad_marker}", "mock-model"
                return super().generate(step, prompt, schema)

        for fmt in ("json", "text"):
            # Use a fresh DB per format so every unit is actually analysed (not reused).
            db_file = self.tmp / f"leak-{fmt}.sqlite3"
            engine = make_engine(f"sqlite:///{db_file.as_posix()}")
            self.addCleanup(engine.dispose)
            initialize_runtime(engine)
            service = RuntimeTaskService(engine, cfg_with_secret_url)

            with self.capture_logs(fmt, "DEBUG") as stream:
                # 1. Completed task + startup banner (run_forever with stopping=True).
                ok_worker = Worker(engine, cfg_with_secret_url, MarkerProvider(fail=False))
                ok_worker.stopping = True
                ok_worker.run_forever()
                ok_worker.stopping = False
                service.sync(SyncInput(mutation_id=f"ok-{fmt}", configuration_reference="log-fixture"))
                self.assertEqual(ok_worker.run_once(), "Completed")

                # 2. Failed task with raw bad model output (distinct repo_id avoids key reuse).
                fail_cfg = replace(
                    cfg_with_secret_url,
                    config_reference=f"log-fixture-fail-{fmt}",
                    repo_id=f"log-fixture-fail-{fmt}",
                )
                fail_service = RuntimeTaskService(engine, fail_cfg)
                fail_worker = Worker(engine, fail_cfg, MarkerProvider(fail=True))
                fail_service.sync(SyncInput(mutation_id=f"fail-{fmt}", configuration_reference=fail_cfg.config_reference))
                self.assertEqual(fail_worker.run_once(), "Failed")

            captured = stream.getvalue()
            self.assertTrue(captured.strip())
            for forbidden in (secret_password, diff_marker, commit_marker, raw_ok_marker, raw_bad_marker):
                self.assertNotIn(forbidden, captured, f"Leaked {forbidden} in {fmt} logs")

    def test_manual_sync_and_retry_log_request_id_from_web(self):
        with self.capture_logs("json", "INFO") as stream:
            with TestClient(build_app(self.config)) as client:
                resp = client.post(
                    "/api/v1/tasks/sync",
                    json={"mutation_id": "web-sync-1", "configuration_reference": "log-fixture"},
                )
                self.assertEqual(resp.status_code, 202)
                body = resp.json()
                task_id = body["data"]["task_id"]
                sync_request_id = body["meta"]["request_id"]

                # Replaying the exact same mutation_id must not emit a duplicate task_queued.
                replay = client.post(
                    "/api/v1/tasks/sync",
                    json={"mutation_id": "web-sync-1", "configuration_reference": "log-fixture"},
                )
                self.assertEqual(replay.status_code, 202)

                # Fail the task so we can also verify task_retry_requested carries request_id.
                class FailOnce(ScriptedDemoProvider):
                    def generate(self, step, prompt, schema):
                        if step == "file":
                            raise analyze_units.ProviderUnavailable("offline")
                        return super().generate(step, prompt, schema)

                worker = Worker(self.engine, self.config, FailOnce())
                self.assertEqual(worker.run_once(), "Failed")
                version = client.get(f"/api/v1/tasks/{task_id}").json()["data"]["version"]

                retry_resp = client.post(
                    f"/api/v1/tasks/{task_id}/retry",
                    json={"mutation_id": "web-retry-1", "expected_version": version},
                )
                self.assertEqual(retry_resp.status_code, 202)
                retry_request_id = retry_resp.json()["meta"]["request_id"]

            logging.getLogger("task_runtime.service").info("After web request", extra={"event": "after_web"})

        entries = self.parse_json_lines(stream)
        queued = [e for e in entries if e["event"] == "task_queued"]
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued[0]["trigger"], "manual")
        self.assertEqual(queued[0]["task_id"], task_id)
        self.assertEqual(queued[0]["request_id"], sync_request_id)
        self.assertEqual(queued[0]["config_reference"], "log-fixture")

        retried = [e for e in entries if e["event"] == "task_retry_requested"]
        self.assertEqual(len(retried), 1)
        self.assertEqual(retried[0]["task_id"], task_id)
        self.assertEqual(retried[0]["request_id"], retry_request_id)

        after_web = next(e for e in entries if e["event"] == "after_web")
        self.assertNotIn("request_id", after_web)

    def test_worker_lifecycle_recovery_and_stale_attempt_events(self):
        worker = Worker(self.engine, self.config, ScriptedDemoProvider())
        task_id = self.sync("m-rec")["task_id"]
        claimed_id, fence, number = worker.claim()
        self.assertEqual(claimed_id, task_id)

        restarted = Worker(self.engine, self.config, ScriptedDemoProvider())
        restarted.stopping = True
        with self.capture_logs("json", "INFO") as stream:
            restarted.run_forever()
            self.assertEqual(worker.execute(task_id, fence, number), "Stale")

        entries = self.parse_json_lines(stream)
        recovered = next(e for e in entries if e["event"] == "tasks_recovered")
        self.assertEqual(recovered["level"], "WARNING")
        self.assertEqual(recovered["stage"], "recover")
        self.assertEqual(recovered["task_id"], task_id)
        self.assertIn("Recovered 1 interrupted task(s) as Failed", recovered["message"])

        started = next(e for e in entries if e["event"] == "worker_started")
        self.assertIn("Worker worker-test started", started["message"])
        stopped = next(e for e in entries if e["event"] == "worker_stopped")
        self.assertIn("Worker worker-test stopped", stopped["message"])

        stale = next(e for e in entries if e["event"] == "attempt_stale")
        self.assertEqual(stale["level"], "WARNING")
        self.assertEqual(stale["task_id"], task_id)
        self.assertEqual(stale["attempt"], number)
        self.assertEqual(stale["stage"], "plan")


if __name__ == "__main__":
    unittest.main()
