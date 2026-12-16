"""Read-only metrics exporter (TC-09): real worker records on a disposable Git fixture."""

import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from sqlalchemy import select

from review_app.database import Candidate
from task_runtime.metrics import Exporter, make_server, unit_durations
from task_runtime.schema import Task
from tests import test_c_runtime as runtime

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = re.compile(r'^([a-z_]+)(?:\{(.*)\})? (-?[0-9.e+]+)$')


def parse(text):
    samples = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, labels, value = SAMPLE.match(line).groups()
            samples[(name, tuple(re.findall(r'(\w+)="([^"]*)"', labels or "")))] = float(value)
    return samples


class MetricsTests(unittest.TestCase):
    """Borrows the runtime fixture (Git repository, database, worker) without rerunning its tests."""
    setUp = runtime.RuntimeTests.setUp
    git = runtime.RuntimeTests.git
    commit = runtime.RuntimeTests.commit
    sync = runtime.RuntimeTests.sync

    def scrape(self, **kwargs):
        exporter = Exporter(self.url, "fixture-source", **kwargs)
        self.addCleanup(exporter.engine.dispose)
        self.text = exporter.render()
        return parse(self.text)

    def value(self, samples, name, **labels):
        return samples.get((name, tuple(labels.items())))

    def tasks(self, samples, state):
        return self.value(samples, "iacd_tasks", config_reference="fixture-source", state=state)

    def test_empty_database_reports_zero_tasks_and_no_invented_activity(self):
        samples = self.scrape()
        self.assertEqual(self.value(samples, "iacd_database_up"), 1)
        self.assertEqual([self.tasks(samples, s) for s in ("Queued", "Running", "Completed", "Failed")], [0, 0, 0, 0])
        self.assertIsNone(self.value(samples, "iacd_worker_last_activity_timestamp_seconds"))
        self.assertIsNone(self.value(samples, "iacd_web_up"))
        self.assertIsNone(self.value(samples, "iacd_model_service_up"))

    def test_task_progress_completion_and_new_commit(self):
        self.worker.poll_once()
        self.assertEqual(self.tasks(self.scrape(), "Queued"), 1)
        self.assertEqual(self.worker.run_once(), "Completed")
        samples = self.scrape()
        self.assertEqual((self.tasks(samples, "Queued"), self.tasks(samples, "Completed")), (0, 1))
        self.assertEqual(self.value(samples, "iacd_latest_task_units", kind="completed"), 3)
        self.assertEqual(self.value(samples, "iacd_latest_task_units", kind="required"), 3)
        self.assertEqual(self.value(samples, "iacd_units_completed_total", source="analysed"), 3)
        self.assertEqual(self.value(samples, "iacd_unit_duration_seconds_count"), 3)
        median, slowest = (self.value(samples, "iacd_unit_duration_seconds", quantile=q) for q in ("0.5", "1"))
        self.assertLessEqual(0, median)
        self.assertLessEqual(median, slowest)
        self.assertEqual(self.value(samples, "iacd_source_up_to_date"), 1)
        with self.service.sessions() as session:
            stored = len(session.scalars(select(Candidate.id)).all())
        self.assertEqual(self.value(samples, "iacd_candidates", state="pending"), stored)
        self.commit("new.py", "x = 1\n", "feat: one more")
        self.worker.observe()
        self.assertEqual(self.value(self.scrape(), "iacd_source_up_to_date"), 0)

    def test_failure_and_interruption_are_counted_apart(self):
        self.provider.fail_messages = {"run tests"}
        self.sync()
        self.assertEqual(self.worker.run_once(), "Failed")
        samples = self.scrape()
        self.assertEqual(self.value(samples, "iacd_latest_task_failed"), 1)
        self.assertEqual(self.value(samples, "iacd_task_attempts_finished_total", result="failed"), 1)
        with self.service.sessions() as session:
            task = session.scalars(select(Task)).one()
            task_id, version = task.id, task.version
        self.service.retry(task_id, runtime.RetryInput(mutation_id="r-1", expected_version=version))
        self.worker.claim()
        self.worker.recover()
        samples = self.scrape()
        self.assertEqual(self.value(samples, "iacd_task_attempts_finished_total", result="interrupted"), 1)
        self.assertEqual(self.value(samples, "iacd_task_attempts_finished_total", result="failed"), 1)

    def test_page_contains_no_project_content(self):
        self.worker.poll_once()
        self.worker.run_once()
        self.scrape()
        for content in ("entry point", "regressions", "hello", "README", str(self.repo), self.url):
            self.assertNotIn(content, self.text)

    def test_unreadable_database_is_reported_without_stale_records(self):
        exporter = Exporter("sqlite:///" + (self.tmp / "missing" / "none.sqlite3").as_posix(), "fixture-source")
        self.addCleanup(exporter.engine.dispose)
        samples = parse(exporter.render())
        self.assertEqual(self.value(samples, "iacd_database_up"), 0)
        self.assertFalse([name for name, _ in samples if name == "iacd_tasks"])

    def test_probes_use_a_local_host_name_and_report_outages(self):
        hosts = []

        class Fake(BaseHTTPRequestHandler):
            def do_GET(self):
                hosts.append((self.path, self.headers["Host"]))
                body = json.dumps({"models": [{"size_vram": 1000}]}).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        samples = self.scrape(web_url=url, model_url=url)
        server.shutdown()
        server.server_close()
        self.assertIn(("/health", "localhost"), hosts)
        self.assertEqual(self.value(samples, "iacd_web_up"), 1)
        self.assertEqual(self.value(samples, "iacd_model_gpu_memory_bytes"), 1000)
        samples = self.scrape(web_url=url, model_url=url)
        self.assertEqual((self.value(samples, "iacd_web_up"), self.value(samples, "iacd_model_service_up")), (0, 0))
        self.assertIsNone(self.value(samples, "iacd_web_health_seconds"))

    def test_http_endpoints(self):
        exporter = Exporter(self.url, "fixture-source")
        self.addCleanup(exporter.engine.dispose)
        server = make_server(exporter, "127.0.0.1", 0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        with urllib.request.urlopen(base + "/metrics") as response:
            self.assertIn("version=0.0.4", response.headers["Content-Type"])
            self.assertIn(b"# TYPE iacd_unit_duration_seconds summary", response.read())
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(base + "/other")
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()

    def test_unit_durations_skip_reused_units_and_waiting_before_a_retry(self):
        day = "2026-01-01T00:0{}:00+00:00"
        units = [("t", day.format(1), False), ("t", day.format(2), True), ("t", day.format(9), False)]
        attempts = [("t", day.format(0)), ("t", day.format(8))]
        self.assertEqual(unit_durations(units, attempts), [60, 60])

    def test_dashboard_uses_only_exported_metrics(self):
        source = (ROOT / "task_runtime" / "metrics.py").read_text(encoding="utf-8")
        exported = set(re.findall(r'"(iacd_[a-z_]+)"', source))
        dashboard = json.loads((ROOT / "monitoring/grafana/dashboards/system-status.json").read_text(encoding="utf-8"))
        for panel in (p for p in dashboard["panels"] if p["type"] != "row"):
            for target in panel["targets"]:
                for name in re.findall(r"iacd_[a-z_]+", target["expr"]):
                    self.assertIn(re.sub(r"_(sum|count)$", "", name), exported, panel["title"])


if __name__ == "__main__":
    unittest.main()
