"""Read-only runtime metrics for Prometheus (TC-09 Observability; ADR-0006).

Run as its own process: python -m task_runtime.metrics --port 9100

Every scrape reads the records the Web/API and worker already keep in the database, so the
numbers survive restarts and neither process needs to be changed or to be alive. Two
HTTP probes add whether the Web/API and the model service answer right now. Only counts, times
and states are exported: no titles, commit messages, diffs, questions or error texts.
"""

import argparse
import json
import logging
import math
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from review_app.database import Candidate, make_engine

from .schema import TASK_STATES, SourceObservation, Task, TaskAttempt, TaskUnit
from .worker import INTERRUPTED

log = logging.getLogger(__name__)
UNIT_QUANTILES = (0.5, 0.95, 1)
REVIEW_STATES = ("pending", "approved", "rejected")
PROBE_TIMEOUT = 3


def seconds(stamp):
    """Unix time of a stored ISO timestamp, or None."""
    if not stamp:
        return None
    parsed = datetime.fromisoformat(stamp)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


class Page:
    """Collects samples and renders the Prometheus text exposition format."""

    def __init__(self):
        self.families = {}

    def add(self, name, kind, text, value, suffix="", /, **labels):
        if value is None:
            return
        _, _, samples = self.families.setdefault(name, (kind, text, []))
        pairs = ",".join('{}="{}"'.format(key, str(val).replace("\\", "\\\\").replace('"', '\\"')
                                          .replace("\n", "\\n")) for key, val in labels.items())
        samples.append(f"{name}{suffix}{{{pairs}}} {value}" if pairs else f"{name}{suffix} {value}")

    def render(self):
        lines = []
        for name, (kind, text, samples) in self.families.items():
            lines += [f"# HELP {name} {text}", f"# TYPE {name} {kind}", *samples]
        return "\n".join(lines) + "\n"


def unit_durations(units, attempts):
    """Seconds from the previous unit (or the start of the attempt) to each newly analysed unit.

    The database stores completion times only, so the first unit of an attempt also includes
    reading the Git history. Reused results need no AI call and are left out.
    """
    starts, by_task = {}, {}
    for task_id, started_at in attempts:
        starts.setdefault(task_id, []).append(seconds(started_at))
    for task_id, completed_at, reused in units:
        by_task.setdefault(task_id, []).append((seconds(completed_at), reused))
    durations = []
    for task_id, rows in by_task.items():
        previous = None
        for finished, reused in sorted(rows, key=lambda row: row[0]):
            begun = [s for s in starts.get(task_id, []) if s <= finished]
            if previous is not None:
                begun.append(previous)
            if begun and not reused:
                durations.append(finished - max(begun))
            previous = finished
    return durations


def add_records(page, session, config_reference):
    """Metrics derived from stored records, for every source configuration (see OF-26)."""
    counts = {(ref, state): n for ref, state, n in session.execute(
        select(Task.config_reference, Task.state, func.count()).group_by(Task.config_reference, Task.state))}
    for ref in sorted({ref for ref, _ in counts} | {config_reference}):
        for state in TASK_STATES:
            page.add("iacd_tasks", "gauge", "Analysis tasks by current state.",
                     counts.get((ref, state), 0), config_reference=ref, state=state)

    results = {"completed": 0, "failed": 0, "interrupted": 0}
    for state, error, n in session.execute(select(TaskAttempt.state, TaskAttempt.error, func.count())
                                           .where(TaskAttempt.state != "Running")
                                           .group_by(TaskAttempt.state, TaskAttempt.error)):
        results["interrupted" if error == INTERRUPTED else state.lower()] += n
    for result, n in results.items():
        page.add("iacd_task_attempts_finished_total", "counter",
                 "Finished task attempts; interrupted means the worker stopped while the task ran.", n, result=result)

    latest = session.execute(select(Task.state, Task.required_units, Task.completed_units)
                             .where(Task.config_reference == config_reference)
                             .order_by(Task.queued_at.desc(), Task.id.desc()).limit(1)).first()
    if latest:
        for kind, value in (("required", latest.required_units), ("completed", latest.completed_units)):
            page.add("iacd_latest_task_units", "gauge", "Units of the newest task; required is absent until planned.",
                     value, kind=kind)
        page.add("iacd_latest_task_failed", "gauge", "1 when the newest task failed and waits for a manual retry.",
                 int(latest.state == "Failed"))

    units = session.execute(select(TaskUnit.task_id, TaskUnit.completed_at, TaskUnit.reused)
                            .where(TaskUnit.state == "completed", TaskUnit.completed_at.is_not(None))).all()
    attempts = session.execute(select(TaskAttempt.task_id, TaskAttempt.started_at)).all()
    for source, reused in (("analysed", False), ("reused", True)):
        page.add("iacd_units_completed_total", "counter", "Completed units; reused ones needed no AI call.",
                 sum(bool(unit.reused) is reused for unit in units), source=source)
    durations = sorted(unit_durations(units, attempts))
    name, text = "iacd_unit_duration_seconds", "Time to analyse and store one unit, from stored completion times."
    for quantile in UNIT_QUANTILES if durations else ():  # exact (nearest rank) over all stored units
        page.add(name, "summary", text, round(durations[math.ceil(quantile * len(durations)) - 1], 3), quantile=quantile)
    page.add(name, "summary", text, round(sum(durations), 3), "_sum")
    page.add(name, "summary", text, len(durations), "_count")

    reviews = dict(session.execute(select(Candidate.review_state, func.count()).group_by(Candidate.review_state)).all())
    for state in REVIEW_STATES:
        page.add("iacd_candidates", "gauge", "Decision candidates by review state.", reviews.get(state, 0), state=state)

    seen = session.execute(select(SourceObservation.observed_at, SourceObservation.head_revision)
                           .where(SourceObservation.config_reference == config_reference)
                           .order_by(SourceObservation.id.desc()).limit(1)).first()
    analysed = session.scalar(select(Task.target_revision).where(Task.config_reference == config_reference,
                                                                 Task.state == "Completed")
                              .order_by(Task.queued_at.desc(), Task.id.desc()).limit(1))
    if seen:
        page.add("iacd_source_readable", "gauge", "1 when the last check could read the source branch.",
                 int(seen.head_revision is not None))
        page.add("iacd_source_up_to_date", "gauge", "1 when the newest detected revision has been analysed.",
                 int(seen.head_revision is not None and seen.head_revision == analysed))
    activity = [seen.observed_at if seen else None,
                session.scalar(select(func.max(TaskUnit.completed_at))),
                session.scalar(select(func.max(TaskAttempt.started_at))),
                session.scalar(select(func.max(TaskAttempt.finished_at)))]
    page.add("iacd_worker_last_activity_timestamp_seconds", "gauge",
             "Last time the worker recorded anything. During one long unit nothing is recorded until it ends.",
             max((seconds(stamp) for stamp in activity if stamp), default=None))


def probe(url, host=None):
    """(answered, seconds, body) of one GET request."""
    request = urllib.request.Request(url, headers={"Host": host} if host else {})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT) as response:
            return response.status == 200, time.monotonic() - started, response.read()
    except (OSError, ValueError):
        return False, None, b""


class Exporter:
    def __init__(self, database_url, config_reference, web_url=None, model_url=None):
        url = make_url(database_url)
        if url.get_backend_name() == "postgresql":  # a hung database must not hang the metrics page
            url = url.update_query_dict({"connect_timeout": "3", "options": "-c statement_timeout=5000"})
        self.engine = make_engine(url.render_as_string(hide_password=False))
        self.config_reference, self.web_url, self.model_url = config_reference, web_url, model_url
        self._lock = threading.Lock()

    def add_database(self, page):
        records, up = Page(), 0
        try:
            with self.engine.connect() as connection:
                if self.engine.dialect.name == "postgresql":
                    connection = connection.execution_options(isolation_level="REPEATABLE READ",
                                                              postgresql_readonly=True)
                connection.execute(select(1))
                up = 1
                add_records(records, connection, self.config_reference)
        except SQLAlchemyError as exc:
            log.warning("Stored records could not be read (%s)", type(exc).__name__)
            records = Page()  # report nothing rather than a half-read or stale picture
        page.add("iacd_database_up", "gauge", "1 when the database accepts a query.", up)
        page.families.update(records.families)

    def add_probes(self, page):
        if self.web_url:
            # The Web/API accepts only local Host names.
            up, took, _ = probe(self.web_url.rstrip("/") + "/health", host="localhost")
            page.add("iacd_web_up", "gauge", "1 when the Web/API health check passes.", int(up))
            page.add("iacd_web_health_seconds", "gauge", "Response time of the Web/API health check.", took)
        if self.model_url:
            up, _, body = probe(self.model_url.rstrip("/") + "/api/ps")
            page.add("iacd_model_service_up", "gauge", "1 when the model service answers.", int(up))
            if up:
                try:
                    loaded = json.loads(body).get("models") or []
                except ValueError:
                    return
                page.add("iacd_models_loaded", "gauge", "Models currently in memory.", len(loaded))
                page.add("iacd_model_gpu_memory_bytes", "gauge", "GPU memory used by loaded models.",
                         sum(model.get("size_vram") or 0 for model in loaded))

    def render(self):
        with self._lock:
            started, page = time.monotonic(), Page()
            self.add_database(page)
            self.add_probes(page)
            page.add("iacd_metrics_collection_seconds", "gauge", "Time taken to collect this page.",
                     round(time.monotonic() - started, 4))
            return page.render()


def make_server(exporter, host, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/metrics":
                try:
                    status, body = 200, exporter.render()
                except Exception:
                    log.exception("Metrics collection failed")
                    status, body = 500, "metrics collection failed\n"
            elif self.path == "/healthz":
                status, body = 200, "ok\n"
            else:
                status, body = 404, "not found\n"
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):  # one line per scrape would only be noise
            pass

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only runtime metrics for Prometheus")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9100)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        print("Configuration error: Set DATABASE_URL (see .env.example)", file=sys.stderr)
        return 2
    model_url = os.environ.get("ANALYZER_OLLAMA_URL") if os.environ.get("ANALYZER_PROVIDER") == "ollama" else None
    exporter = Exporter(database_url, os.environ.get("SOURCE_CONFIG_ID") or "demo-source",
                        os.environ.get("METRICS_WEB_URL") or None, model_url)
    server = make_server(exporter, args.host, args.port)
    log.info("Serving metrics on %s:%d", args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
