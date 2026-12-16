"""Tests for W3 model-call resilience: timeout retry, keep_alive, output cap, and key invariance (OF-35)."""

import io
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from sqlalchemy import func, select

from review_app.database import AnalysisRun, Candidate, make_engine
from review_app.integrations import RetryInput, SyncInput
from task_runtime import pipeline_bridge as bridge
from task_runtime.__main__ import make_answerer
from task_runtime.config import RuntimeConfig
from task_runtime.logging_setup import clear_log_context, configure_logging
from task_runtime.pipeline_bridge import ScriptedDemoProvider
from task_runtime.schema import TaskUnit, initialize_runtime
from task_runtime.service import RuntimeTaskService
from task_runtime.worker import Worker
from tests.db_support import database_url

if str(bridge.PIPELINE) not in sys.path:
    sys.path.insert(0, str(bridge.PIPELINE))
import analyze_units  # noqa: E402
import answer_questions  # noqa: E402
import build_units  # noqa: E402


class _SocketTimeoutTests(unittest.TestCase):
    """Test both urllib timeout shapes against real loopback sockets."""

    def test_header_stall_and_body_stall_both_raise_provider_timeout(self):
        # 1. Server accepts and never sends headers -> urlopen timeout.
        # 2. Server sends headers with Content-Length: 50 and stalls before body -> response.read() timeout.
        for mode in ("headers", "body"):
            with self.subTest(mode=mode):
                stop = threading.Event()
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.bind(("127.0.0.1", 0))
                srv.listen(1)
                port = srv.getsockname()[1]

                def serve():
                    try:
                        conn, _ = srv.accept()
                        with conn:
                            conn.settimeout(2.0)
                            try:
                                conn.recv(4096)
                            except OSError:
                                pass
                            if mode == "body":
                                conn.sendall(
                                    b"HTTP/1.1 200 OK\r\n"
                                    b"Content-Type: application/json\r\n"
                                    b"Content-Length: 50\r\n\r\n"
                                )
                            stop.wait(2.0)
                    except OSError:
                        pass

                thread = threading.Thread(target=serve, daemon=True)
                thread.start()
                try:
                    with self.assertRaises(analyze_units.ProviderTimeout):
                        analyze_units.http_post_json(f"http://127.0.0.1:{port}/api/chat", {"ping": True}, timeout=0.15)
                finally:
                    stop.set()
                    srv.close()
                    thread.join(timeout=2)

    def test_urlerror_wrapped_timeout_vs_connection_refused(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=urllib.error.URLError(TimeoutError("timed out"))):
            with self.assertRaises(analyze_units.ProviderTimeout):
                analyze_units.http_post_json("http://127.0.0.1:1/api/chat", {}, timeout=1)

        with mock.patch("urllib.request.urlopen",
                        side_effect=urllib.error.URLError(ConnectionRefusedError("refused"))):
            with self.assertRaises(analyze_units.ProviderUnavailable) as caught:
                analyze_units.http_post_json("http://127.0.0.1:1/api/chat", {}, timeout=1)
            self.assertNotIsInstance(caught.exception, analyze_units.ProviderTimeout)


class OllamaOptionsAndDigestInvarianceTests(unittest.TestCase):
    def test_keep_alive_and_max_output_tokens_sent_without_changing_describe_or_digests(self):
        sent = []

        def fake_transport(url, body, timeout):
            sent.append((url, body, timeout))
            return {
                "model": "qwen3.5:4b-q4_K_M",
                "done_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps({"summary": "ok"})},
            }

        baseline_cfg = RuntimeConfig(
            database_url="sqlite://",
            config_reference="demo",
            repo_path="/repo",
            repo_id="parcel-tracker",
            branch="main",
            provider="ollama",
            model="qwen3.5:4b-q4_K_M",
            num_ctx=16384,
            timeout=300,
            keep_alive="5m",
        )
        tuned_cfg = replace(baseline_cfg, timeout=120, keep_alive="30m")
        self.assertEqual(baseline_cfg.requested(), tuned_cfg.requested())
        self.assertEqual(baseline_cfg.config_digest, tuned_cfg.config_digest)
        self.assertNotIn("timeout", tuned_cfg.requested())
        self.assertNotIn("keep_alive", tuned_cfg.requested())

        # Default timeout and keep_alive from env.
        with mock.patch.dict(os.environ, {"DATABASE_URL": "sqlite://", "SOURCE_REPO_PATH": "/repo"}, clear=True):
            env_cfg = RuntimeConfig.from_env()
        self.assertEqual(env_cfg.timeout, 120)
        self.assertEqual(env_cfg.keep_alive, "30m")

        # Worker provider sends keep_alive and num_predict=4096, but describe() stays unchanged.
        old_provider = analyze_units.OllamaProvider("qwen3.5:4b-q4_K_M", "http://ollama:11434", 300, 16384)
        new_provider = bridge.make_provider(tuned_cfg)
        new_provider.transport = fake_transport
        self.assertEqual(new_provider.describe(), old_provider.describe())
        self.assertNotIn("num_predict", new_provider.describe()["options"])
        self.assertNotIn("keep_alive", new_provider.describe())

        text, model = new_provider.generate("commit", "Summarise", analyze_units.COMMIT_SCHEMA)
        self.assertEqual((text, model), ('{"summary": "ok"}', "qwen3.5:4b-q4_K_M"))
        url, body, timeout = sent[0]
        self.assertEqual((url, timeout), ("http://ollama:11434/api/chat", 120))
        self.assertEqual(body["keep_alive"], "30m")
        self.assertEqual(body["options"]["num_predict"], bridge.ANALYSIS_MAX_OUTPUT_TOKENS)

        # Analysis config_digest matches the pre-W3 baseline from e2e-final-version.json (878a3a0).
        sha = "1" * 40
        extraction = {
            "branch": "main",
            "head_revision": sha,
            "settings": {
                "max_diff_lines": 200,
                "skip_diff_patterns": ["*.lock", "package-lock.json", "poetry.lock", "uv.lock",
                                       "*.min.js", "*.min.css", "*.map"],
                "diff_base": "first_parent",
                "source_time": "author_date",
            },
            "commits": [{
                "index": 1, "sha": sha, "short_sha": sha[:7], "parents": [],
                "author": "Fixture", "date": "2026-11-01T10:00:00+00:00",
                "message": "feat: baseline", "is_root": True, "is_merge": False, "files": [],
            }],
        }
        units_doc = build_units.build_units(extraction, "parcel-tracker", synthetic=False)
        old_keys = bridge.unit_keys(old_provider, units_doc, units_doc["units"][0])
        new_keys = bridge.unit_keys(new_provider, units_doc, units_doc["units"][0])
        self.assertEqual(new_keys, old_keys)
        # Exact config_digest recorded on 878a3a0 in docs/validation/evidence/2026-12-15-final/e2e-final-version.json:
        self.assertEqual(new_keys["config_digest"],
                         "de620c7f3806e39d25f664d36d45eb7ffdb74f18dd469fe3f2a1c7ba5229ce0a")

    def test_answerer_uses_keep_alive_and_does_not_retry_on_timeout(self):
        cfg = RuntimeConfig(
            database_url="sqlite://",
            config_reference="demo",
            repo_path="/repo",
            repo_id="parcel-tracker",
            branch="main",
            provider="ollama",
            model="qwen3.5:4b-q4_K_M",
            num_ctx=16384,
            timeout=30,
            keep_alive="30m",
        )
        answerer = make_answerer(cfg)
        calls = []

        def timeout_transport(url, body, timeout):
            calls.append((url, body, timeout))
            raise analyze_units.ProviderTimeout("timed out")

        answerer.provider.transport = timeout_transport
        ctx = {
            "entries": [{
                "id": "c-1", "version": 2, "latest_review_id": "rev-1",
                "title": "Use PostgreSQL", "description": "Use PostgreSQL.",
                "current_content": {"title": "Use PostgreSQL", "description": "Use PostgreSQL.",
                                    "reason": {"status": "unknown", "text": None, "evidence_ids": []},
                                    "evidence_ids": ["ev-1"]},
                "reason_status": "unknown", "source_time": "2026-11-01T10:00:00+00:00",
                "reviewed_at": "2026-11-02T10:00:00+00:00",
                "evidence": [{"id": "ev-1", "kind": "commit_message", "revision": "a" * 40,
                              "locator": {"path": "db.py"}, "content": "use postgres",
                              "availability": "available", "content_digest": "d-1"}],
            }],
            "coverage": {"notices": []},
            "approved_total": 1,
            "truncated": False,
        }
        with self.assertRaises(analyze_units.ProviderTimeout):
            answerer.answer("Which database?", ctx)
        # Questions never auto-retry: exactly 1 call, with keep_alive and ANSWER_MAX_TOKENS.
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1]["keep_alive"], "30m")
        self.assertEqual(calls[0][1]["options"]["num_predict"], answer_questions.ANSWER_MAX_TOKENS)

    def test_done_reason_length_raises_output_limit_reached(self):
        provider = analyze_units.OllamaProvider(
            max_output_tokens=4096,
            transport=lambda url, body, timeout: {
                "model": "qwen3.5:4b-q4_K_M",
                "done_reason": "length",
                "message": {"role": "assistant", "content": '{"summary": "cut off'},
            },
        )
        with self.assertRaises(analyze_units.OutputLimitReached):
            provider.generate("commit", "Summarise", analyze_units.COMMIT_SCHEMA)


@unittest.skipUnless(shutil.which("git"), "git is required")
class WorkerTimeoutRetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="iacd-w3-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "source"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        self.commit("app.py", "print('hello')\n", "feat: add entry point")

        self.url = database_url(self, self.tmp)
        self.engine = make_engine(self.url)
        self.addCleanup(self.engine.dispose)
        self.assertEqual(initialize_runtime(self.engine), "created")
        self.config = RuntimeConfig(
            database_url=self.url,
            config_reference="w3-source",
            repo_path=str(self.repo),
            repo_id="w3-repo",
            branch="main",
            provider="scripted",
            idle_sleep=0,
        )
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

    @contextmanager
    def capture_logs(self, log_format="json", log_level="INFO"):
        root = logging.getLogger()
        saved_handlers = list(root.handlers)
        saved_level = root.level
        stream = io.StringIO()
        try:
            clear_log_context()
            configure_logging(log_format=log_format, log_level=log_level, stream=stream)
            yield stream
        finally:
            clear_log_context()
            root.handlers[:] = saved_handlers
            root.setLevel(saved_level)

    def count(self, model, *where):
        with self.service.sessions() as session:
            return session.scalar(select(func.count()).select_from(model).where(*where))

    # ---- 1: first call times out, second succeeds --------------------------------------
    def test_single_timeout_retries_once_and_completes_without_duplicates(self):
        calls = []

        class TimeoutOnceProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                calls.append(step)
                if step == "group" and calls.count("group") == 1:
                    raise analyze_units.ProviderTimeout("Timed out on first attempt")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, TimeoutOnceProvider())
        task_id = self.service.sync(SyncInput(mutation_id="w3-1", configuration_reference="w3-source"))["task_id"]

        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.run_once(), "Completed")

        detail = self.service.detail(task_id)
        self.assertEqual(detail["state"], "Completed")
        self.assertEqual(len(detail["attempts"]["items"]), 1)
        self.assertEqual(self.count(AnalysisRun), 1)
        self.assertEqual(self.count(Candidate), 1)
        self.assertEqual(calls.count("group"), 2)

        entries = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        group_calls = [e for e in entries if e["event"] == "model_call" and e.get("step") == "group"]
        self.assertEqual(len(group_calls), 2)
        self.assertEqual(group_calls[0]["outcome"], "ProviderTimeout")
        self.assertEqual(group_calls[1]["outcome"], "ok")

    # ---- 2: two consecutive timeouts fail the task; manual Retry succeeds --------------
    def test_two_timeouts_fail_with_provider_unavailable_and_manual_retry_succeeds(self):
        fail_timeouts = {"remaining": 2}
        calls = []

        class TimeoutTwiceProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                calls.append(step)
                if step == "commit" and fail_timeouts["remaining"] > 0:
                    fail_timeouts["remaining"] -= 1
                    raise analyze_units.ProviderTimeout("Timed out")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, TimeoutTwiceProvider())
        task_id = self.service.sync(SyncInput(mutation_id="w3-2", configuration_reference="w3-source"))["task_id"]

        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.run_once(), "Failed")

        self.assertEqual(calls.count("commit"), 2)
        detail = self.service.detail(task_id)
        self.assertEqual(detail["state"], "Failed")
        self.assertIn("provider_unavailable", detail["error"])
        entries = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        failed = next(e for e in entries if e["event"] == "task_failed")
        self.assertEqual(failed["error_code"], "provider_unavailable")

        self.service.retry(task_id, RetryInput(mutation_id="w3-2-retry", expected_version=detail["version"]))
        self.assertEqual(worker.run_once(), "Completed")
        self.assertEqual(self.service.detail(task_id)["state"], "Completed")
        self.assertEqual(self.count(AnalysisRun), 1)

    # ---- 3: connection refused is never retried ----------------------------------------
    def test_connection_refused_is_called_only_once(self):
        calls = []

        class RefusedProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                calls.append(step)
                if step == "file":
                    raise analyze_units.ProviderUnavailable("connection refused")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, RefusedProvider())
        self.service.sync(SyncInput(mutation_id="w3-3", configuration_reference="w3-source"))
        with self.capture_logs("json", "INFO"):
            self.assertEqual(worker.run_once(), "Failed")
        self.assertEqual(calls, ["file"])

    # ---- 4: done_reason == "length" -> output_limit, called once, nothing saved --------
    def test_output_limit_fails_once_and_saves_nothing(self):
        calls = []

        class TruncatedOllamaProvider(analyze_units.OllamaProvider):
            def __init__(self):
                super().__init__(max_output_tokens=4096, transport=self._transport)

            def _transport(self, url, body, timeout):
                calls.append(body)
                return {
                    "model": "qwen3.5:4b-q4_K_M",
                    "done_reason": "length",
                    "message": {"role": "assistant", "content": '{"summary": "cut'},
                }

        worker = Worker(self.engine, self.config, TruncatedOllamaProvider())
        task_id = self.service.sync(SyncInput(mutation_id="w3-4", configuration_reference="w3-source"))["task_id"]
        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.run_once(), "Failed")

        self.assertEqual(len(calls), 1)
        self.assertEqual(self.count(AnalysisRun), 0)
        self.assertEqual(self.count(Candidate), 0)
        detail = self.service.detail(task_id)
        self.assertEqual(detail["state"], "Failed")
        self.assertIn("output_limit", detail["error"])
        entries = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        failed = next(e for e in entries if e["event"] == "task_failed")
        self.assertEqual(failed["error_code"], "output_limit")

    # ---- 5: heartbeat refreshes during retry and ages if retry outlives budget ---------
    def test_heartbeat_refreshes_on_retry_and_ages_after_retry_budget(self):
        beat = self.tmp / "heartbeat"
        cfg = replace(self.config, heartbeat_path=str(beat), heartbeat_interval=0.02)
        observations = {}

        def fresh():
            try:
                stamp = datetime.fromisoformat(beat.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            return (datetime.now(timezone.utc) - stamp).total_seconds() <= 5

        def eventually(cond, seconds=2.0):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if cond():
                    return True
                time.sleep(0.01)
            return cond()

        class SlowRetryProvider(ScriptedDemoProvider):
            def __init__(self):
                super().__init__()
                self.group_attempts = 0

            def generate(self, step, prompt, schema):
                if step == "group":
                    self.group_attempts += 1
                    if self.group_attempts == 1:
                        time.sleep(0.25)  # exceed first call's 0.2s budget, then time out
                        raise analyze_units.ProviderTimeout("first call timed out")
                    # Second call gets a fresh 0.25s budget: heartbeat must refresh first...
                    beat.write_text("stale", encoding="utf-8")
                    observations["refreshed_on_retry"] = eventually(fresh, seconds=0.2)
                    # ...and once the second call outlives its own budget, heartbeat must stop refreshing.
                    time.sleep(0.35)
                    beat.write_text("stale", encoding="utf-8")
                    time.sleep(0.15)
                    observations["after_budget"] = beat.read_text(encoding="utf-8")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, cfg, SlowRetryProvider())
        worker.provider.budget = 0.25
        logger = logging.getLogger("task_runtime.worker")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.ERROR)
        stop = worker.start_heartbeat()
        try:
            self.service.sync(SyncInput(mutation_id="w3-5", configuration_reference="w3-source"))
            self.assertEqual(worker.run_once(), "Completed")
        finally:
            stop()

        self.assertEqual(observations.get("refreshed_on_retry"), True)
        self.assertEqual(observations.get("after_budget"), "stale")

    # ---- 6: stopping worker does not make a second call after timeout ------------------
    def test_stopping_worker_skips_timeout_retry(self):
        calls = []
        worker_box = []

        class TimeoutWhileStoppingProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                calls.append(step)
                if step == "file":
                    worker_box[0].stopping = True
                    raise analyze_units.ProviderTimeout("timed out during shutdown")
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, TimeoutWhileStoppingProvider())
        worker_box.append(worker)
        self.service.sync(SyncInput(mutation_id="w3-6", configuration_reference="w3-source"))
        with self.capture_logs("json", "INFO"):
            self.assertEqual(worker.run_once(), "Failed")
        self.assertEqual(calls, ["file"])


if __name__ == "__main__":
    unittest.main()
