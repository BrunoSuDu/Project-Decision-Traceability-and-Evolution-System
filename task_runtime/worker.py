"""Single serial worker (R-07, R-08; FR-08, NFR-02, NFR-03).

Lifecycle of one task:  Queued -> Running -> Completed | Failed

* claim():   one transaction moves the oldest Queued task to Running, increments its
             version and fence, and opens a new attempt record.
* plan:      the branch head is frozen as target_revision and A's units are frozen as
             the manifest (task_units) before any unit is analysed.
* per unit:  AI/Git work happens OUTSIDE any transaction. The result is then written
             in ONE transaction that re-checks the fence, calls B's
             Store.store_analysis(result, session=...) and marks the unit done.
             Any error rolls the whole unit transaction back.
* complete:  only when every manifest unit is satisfied.
* recovery:  at startup, tasks left Running by a dead worker become Failed
             ("interrupted") and wait for a manual retry.
"""

import logging
import time
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from review_app.contracts import AnalysisInput
from review_app.database import AnalysisRun, now, sessions
from review_app.identity import canonical_digest
from review_app.storage import DomainError, Store

from . import pipeline_bridge as bridge
from .schema import SourceObservation, Task, TaskAttempt, TaskUnit
from .service import active_task, create_task, latest_task

log = logging.getLogger("task_runtime.worker")
INTERRUPTED = "Interrupted: the worker stopped while this task was running. Use Retry to continue."
MAX_ERROR = 1000


class StaleAttempt(Exception):
    """This attempt no longer owns the task (retried, recovered or finished elsewhere)."""


class UnitFailed(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def safe(message):
    message = " ".join(str(message).split())
    return message[:MAX_ERROR]


class Worker:
    def __init__(self, engine, config, provider=None):
        self.engine, self.config = engine, config
        self.sessions = sessions(engine)
        self.store = Store(engine)
        self.provider = provider or bridge.make_provider(config)
        self.stopping = False
        self._last_poll = None

    # ---- startup recovery (C-04) -------------------------------------------------------
    def recover(self):
        stamp = now()
        with self.sessions.begin() as session:
            stuck = session.scalars(select(Task).where(Task.config_reference == self.config.config_reference,
                                                       Task.state == "Running")).all()
            for task in stuck:
                session.execute(update(TaskAttempt).where(TaskAttempt.task_id == task.id,
                                                          TaskAttempt.state == "Running")
                                .values(state="Failed", finished_at=stamp, error=INTERRUPTED))
                task.state, task.version, task.finished_at, task.error = "Failed", task.version + 1, stamp, INTERRUPTED
                # The fence is bumped too, so a late write from the dead attempt is refused.
                task.fence += 1
            ids = [t.id for t in stuck]
        if ids:
            log.warning("Recovered %d interrupted task(s) as Failed: %s", len(ids), ids)
        return ids

    # ---- detection (C-05) --------------------------------------------------------------
    def observe(self):
        head, error = None, None
        try:
            head = bridge.read_head(self.config)
        except bridge.SourceError as exc:
            error = safe(exc)
        with self.sessions.begin() as session:
            session.add(SourceObservation(config_reference=self.config.config_reference, repo_id=self.config.repo_id,
                                          branch=self.config.branch, observed_at=now(), head_revision=head, error=error))
        return head

    def poll_once(self):
        """Create one task when the branch or configuration changed. Never re-creates Failed work."""
        self._last_poll = time.monotonic()
        head = self.observe()
        if head is None:
            return "source_unavailable"
        try:
            with self.sessions.begin() as session:
                ref = self.config.config_reference
                if active_task(session, ref):
                    return "already_active"
                last = latest_task(session, ref)
                if last is not None and last.state == "Failed":
                    return "retry_required"
                done = latest_task(session, ref, "Completed")
                if done and done.target_revision == head and done.config_digest == self.config.config_digest:
                    return "unchanged"
                task = create_task(session, self.config, "poll")
                log.info("Detected %s at %s; queued %s", self.config.branch, head[:12], task.id)
                return "queued"
        except IntegrityError:
            return "already_active"  # a manual sync took the active slot first

    def poll_due(self):
        if self.config.poll_interval <= 0:
            return False
        return self._last_poll is None or time.monotonic() - self._last_poll >= self.config.poll_interval

    # ---- execution (C-02, C-03) --------------------------------------------------------
    def claim(self):
        with self.sessions.begin() as session:
            task = session.scalar(select(Task).where(Task.config_reference == self.config.config_reference,
                                                     Task.state == "Queued")
                                  .order_by(Task.queued_at, Task.id).limit(1).with_for_update())
            if task is None:
                return None
            fence, stamp = task.fence + 1, now()
            changed = session.execute(update(Task).where(Task.id == task.id, Task.state == "Queued",
                                                         Task.version == task.version)
                                      .values(state="Running", version=task.version + 1, fence=fence,
                                              started_at=stamp, finished_at=None, error=None))
            if changed.rowcount != 1:
                return None
            number = (session.scalar(select(TaskAttempt.number).where(TaskAttempt.task_id == task.id)
                                     .order_by(TaskAttempt.number.desc()).limit(1)) or 0) + 1
            session.add(TaskAttempt(task_id=task.id, number=number, fence=fence, worker_id=self.config.worker_id,
                                    state="Running", started_at=stamp))
            log.info("Claimed %s (attempt %d)", task.id, number)
            return task.id, fence, number

    def _owned(self, session, task_id, fence):
        task = session.scalar(select(Task).where(Task.id == task_id).with_for_update())
        if task is None or task.state != "Running" or task.fence != fence:
            raise StaleAttempt(task_id)
        return task

    def _freeze_plan(self, task_id, fence):
        with self.sessions() as session:
            task = session.get(Task, task_id)
            if task.plan is not None:
                return task.plan  # retry: reuse the frozen manifest, never re-read a moved branch
        head = bridge.read_head(self.config)
        if self.config.expected_head and not head.startswith(self.config.expected_head):
            raise UnitFailed(f"Branch '{self.config.branch}' is at {head[:12]}, not the pinned "
                             f"SOURCE_EXPECTED_HEAD {self.config.expected_head[:12]}.")
        plan = bridge.build_plan(self.config, head)
        rows = []
        for position, unit in enumerate(plan["units"]):
            keys = bridge.unit_keys(self.provider, plan, unit)
            rows.append((position, unit["change_set"]["id"], keys["analysis_key"]))
        manifest_id = "manifest-" + canonical_digest({"target": head, "config": self.config.config_digest,
                                                      "units": [r[1] for r in rows]})[:32]
        with self.sessions.begin() as session:
            task = self._owned(session, task_id, fence)
            task.plan, task.target_revision, task.manifest_id = plan, head, manifest_id
            task.required_units, task.completed_units = len(rows), 0
            for position, unit_id, key in rows:
                session.add(TaskUnit(task_id=task_id, unit_id=unit_id, position=position, analysis_key=key,
                                     state="pending"))
        log.info("Froze %s: %d unit(s) at %s", task_id, len(rows), head[:12])
        return plan

    def _complete_unit(self, task_id, fence, unit_id, result=None, reused_run=None):
        with self.sessions.begin() as session:
            task = self._owned(session, task_id, fence)
            unit = session.get(TaskUnit, (task_id, unit_id))
            if unit.state == "completed":
                return
            if reused_run is not None:
                run_id, count, reused = reused_run.id, reused_run.candidate_count, True
            else:
                saved = self.store.store_analysis(result, session=session)
                run_id, count, reused = saved["run_id"], saved["candidate_count"], saved["reused"]
            unit.state, unit.run_id, unit.candidate_count, unit.reused = "completed", run_id, count, reused
            unit.error, unit.completed_at = None, now()
            task.completed_units += 1

    def _fail(self, task_id, fence, number, message, unit_id=None):
        stamp, message = now(), safe(message)
        try:
            with self.sessions.begin() as session:
                task = self._owned(session, task_id, fence)
                if unit_id:
                    session.execute(update(TaskUnit).where(TaskUnit.task_id == task_id, TaskUnit.unit_id == unit_id)
                                    .values(state="failed", error=message))
                task.state, task.version, task.finished_at, task.error = "Failed", task.version + 1, stamp, message
                session.execute(update(TaskAttempt).where(TaskAttempt.task_id == task_id, TaskAttempt.number == number)
                                .values(state="Failed", finished_at=stamp, error=message))
        except StaleAttempt:
            log.warning("Attempt %d of %s was superseded; its failure was not recorded", number, task_id)

    def _finish(self, task_id, fence, number):
        stamp = now()
        with self.sessions.begin() as session:
            task = self._owned(session, task_id, fence)
            remaining = session.scalar(select(TaskUnit.unit_id).where(TaskUnit.task_id == task_id,
                                                                      TaskUnit.state != "completed").limit(1))
            if remaining is not None or task.completed_units != task.required_units:
                raise UnitFailed("Not every manifest unit was satisfied.")
            task.state, task.version, task.finished_at = "Completed", task.version + 1, stamp
            session.execute(update(TaskAttempt).where(TaskAttempt.task_id == task_id, TaskAttempt.number == number)
                            .values(state="Completed", finished_at=stamp))

    def execute(self, task_id, fence, number):
        unit_id = None
        try:
            plan = self._freeze_plan(task_id, fence)
            units = {u["change_set"]["id"]: u for u in plan["units"]}
            with self.sessions() as session:
                pending = session.scalars(select(TaskUnit).where(TaskUnit.task_id == task_id,
                                                                 TaskUnit.state != "completed")
                                          .order_by(TaskUnit.position)).all()
            for row in pending:
                if self.stopping:
                    raise UnitFailed("The worker was asked to stop before this task finished. Use Retry to continue.")
                unit_id = row.unit_id
                with self.sessions() as session:
                    existing = session.scalar(select(AnalysisRun).where(AnalysisRun.analysis_key == row.analysis_key))
                if existing is not None:
                    # Same source unit + same configuration already analysed: reuse, no AI call (NFR-02).
                    self._complete_unit(task_id, fence, unit_id, reused_run=existing)
                    continue
                outcome = bridge.analyse(self.provider, plan, units[unit_id])
                if outcome["status"] != "completed":
                    error = outcome.get("error") or {}
                    raise UnitFailed(f"Unit {unit_id}: {error.get('code', 'analysis_failed')}: "
                                     f"{error.get('message', 'analysis failed')}")
                self._complete_unit(task_id, fence, unit_id, result=AnalysisInput.model_validate(outcome["analysis"]))
            unit_id = None
            self._finish(task_id, fence, number)
            log.info("Completed %s", task_id)
            return "Completed"
        except StaleAttempt:
            log.warning("Attempt %d of %s lost ownership; its late result was discarded", number, task_id)
            return "Stale"
        except (UnitFailed, bridge.SourceError) as exc:
            self._fail(task_id, fence, number, getattr(exc, "message", str(exc)), unit_id)
        except DomainError as exc:
            self._fail(task_id, fence, number, f"Storage rejected the result ({exc.code}): {exc.message}", unit_id)
        except Exception as exc:  # never leave a task Running after an unexpected error
            log.exception("Unexpected failure in %s", task_id)
            self._fail(task_id, fence, number, f"Unexpected worker error ({type(exc).__name__}).", unit_id)
        return "Failed"

    # ---- main loop ---------------------------------------------------------------------
    def run_once(self):
        if self.poll_due():
            self.poll_once()
        claimed = self.claim()
        if claimed is None:
            return None
        return self.execute(*claimed)

    def heartbeat(self):
        if self.config.heartbeat_path:
            Path(self.config.heartbeat_path).write_text(now(), encoding="utf-8")

    def run_forever(self):
        self.recover()
        log.info("Worker %s started: %s", self.config.worker_id, self.config.describe())
        while not self.stopping:
            self.heartbeat()
            try:
                if self.run_once() is None:
                    time.sleep(self.config.idle_sleep)
            except Exception:  # database outage etc.: keep the process alive, retry later
                log.exception("Worker loop error; retrying in %ss", self.config.idle_sleep)
                time.sleep(self.config.idle_sleep)
        log.info("Worker %s stopped", self.config.worker_id)
