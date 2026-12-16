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
* heartbeat: the main loop rewrites the heartbeat file between tasks and before each
             unit. While a model call runs, a background thread keeps it fresh too, but
             only until the call outlives its budget (ANALYZER_TIMEOUT or the scripted
             delay, plus CALL_MARGIN). A slow call therefore does not look like a dead
             worker (A-OF-13), while a worker stuck anywhere else (database, Git, a lock)
             lets the heartbeat age, so a liveness probe restarts it and recovery applies.
"""

import logging
import os
import threading
import time
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from review_app.contracts import AnalysisInput
from review_app.database import AnalysisRun, now, sessions
from review_app.identity import canonical_digest
from review_app.storage import DomainError, Store

from . import pipeline_bridge as bridge
from .logging_setup import (HEARTBEAT_CONTEXT_FIELDS, attach_context_filter,
                            current_log_context, log_context)
from .schema import SourceObservation, Task, TaskAttempt, TaskUnit
from .service import active_task, blocks_new_work, create_task, latest_task

log = logging.getLogger("task_runtime.worker")
attach_context_filter(log)
INTERRUPTED = "Interrupted: the worker stopped while this task was running. Use Retry to continue."
MAX_ERROR = 1000
CALL_MARGIN = 60  # seconds a model call may run past its own timeout before the heartbeat stops


def _elapsed_ms(started):
    return max(0, round((time.monotonic() - started) * 1000))


class WatchedProvider:
    """Wraps the analysis provider to track active model calls, timing and step diagnostics.

    The heartbeat thread may keep the heartbeat fresh only inside such a call and only
    until `budget` seconds have passed; everything else is delegated unchanged.
    """

    def __init__(self, provider, budget, max_timeout_retries=1, is_stopping=None):
        self._provider, self.budget = provider, budget
        self.max_timeout_retries = max_timeout_retries
        self._is_stopping = is_stopping
        self._state_lock = threading.Lock()
        self._deadline = 0.0
        self._call_context = None
        self.last_step = None
        self.last_error_type = None

    def __getattr__(self, name):  # describe(), name, ... of the wrapped provider
        # Reads only: setting an attribute on this wrapper does not reach the wrapped provider.
        return getattr(self._provider, name)

    def reset_unit(self):
        with self._state_lock:
            self.last_step = None
            self.last_error_type = None

    def _requested_model(self):
        try:
            described = self._provider.describe()
        except Exception:
            return None
        return described.get("requested_model") if isinstance(described, dict) else None

    def generate(self, *args, **kwargs):
        step = args[0] if args else kwargs.get("step")
        requested_model = self._requested_model()
        for attempt in range(self.max_timeout_retries + 1):
            started = time.monotonic()
            with log_context(step=step):
                snapshot = {k: v for k, v in current_log_context().items() if k in HEARTBEAT_CONTEXT_FIELDS}
                with self._state_lock:
                    self.last_step = step
                    self.last_error_type = None
                    self._deadline = started + self.budget
                    self._call_context = snapshot
                try:
                    result = self._provider.generate(*args, **kwargs)
                except Exception as exc:
                    duration_ms = _elapsed_ms(started)
                    error_type = type(exc).__name__
                    with self._state_lock:
                        self.last_error_type = error_type
                    retrying = (
                        isinstance(exc, bridge.ProviderTimeout)
                        and attempt < self.max_timeout_retries
                        and not (self._is_stopping and self._is_stopping())
                    )
                    log.warning("Model call %s failed (%s)%s", step or "unknown", error_type,
                                "; retrying once" if retrying else "",
                                extra={"event": "model_call", "duration_ms": duration_ms,
                                       "outcome": error_type, "requested_model": requested_model,
                                       "error_type": error_type})
                    if retrying:
                        continue
                    raise
                finally:
                    with self._state_lock:
                        self._deadline = 0.0
                        self._call_context = None
                duration_ms = _elapsed_ms(started)
                actual_model = result[1] if isinstance(result, tuple) and len(result) >= 2 else None
                log.info("Model call %s completed", step or "unknown",
                         extra={"event": "model_call", "duration_ms": duration_ms, "outcome": "ok",
                                "requested_model": requested_model, "actual_model": actual_model})
                return result

    def in_call(self):
        with self._state_lock:
            return time.monotonic() < self._deadline

    def active_context(self):
        """Return a snapshot of the active call's log context while inside a budgeted call."""
        with self._state_lock:
            if time.monotonic() < self._deadline:
                return dict(self._call_context) if self._call_context else {}
            return None


class StaleAttempt(Exception):
    """This attempt no longer owns the task (retried, recovered or finished elsewhere)."""


class UnitFailed(Exception):
    def __init__(self, message, code="analysis_failed", error_type="UnitFailed", step=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.error_type = error_type
        self.step = step


def safe(message):
    message = " ".join(str(message).split())
    return message[:MAX_ERROR]


class Worker:
    def __init__(self, engine, config, provider=None):
        self.engine, self.config = engine, config
        self.sessions = sessions(engine)
        self.store = Store(engine)
        self.stopping = False
        self.provider = WatchedProvider(
            provider or bridge.make_provider(config),
            max(config.timeout, config.scripted_delay) + CALL_MARGIN,
            max_timeout_retries=1,
            is_stopping=lambda: self.stopping,
        )
        self._last_poll = None
        self._heartbeat_lock = threading.Lock()

    # ---- startup recovery (C-04) -------------------------------------------------------
    def recover(self):
        """Mark Running tasks of every configuration Failed so they wait for manual retry.

        Assumes one serial worker per database (ADR-0003; Kubernetes enforces replicas=1
        with Recreate), so any Running task at startup belongs to a stopped worker, even
        if SOURCE_CONFIG_ID changed before restart (OF-26). If a second worker were ever
        started by mistake, the incremented fence still rejects stale writes from the
        earlier attempt, so the worst outcome is a Failed task rather than corrupt data.
        Queued tasks of other configurations are left untouched.
        """
        with log_context(worker_id=self.config.worker_id, stage="recover"):
            stamp = now()
            grouped = {}
            ids = []
            with self.sessions.begin() as session:
                stuck = session.scalars(
                    select(Task).where(Task.state == "Running")
                    .order_by(Task.config_reference, Task.queued_at, Task.id)
                    .with_for_update()
                ).all()
                for task in stuck:
                    session.execute(update(TaskAttempt).where(TaskAttempt.task_id == task.id,
                                                              TaskAttempt.state == "Running")
                                    .values(state="Failed", finished_at=stamp, error=INTERRUPTED))
                    task.state, task.version, task.finished_at, task.error = "Failed", task.version + 1, stamp, INTERRUPTED
                    # The fence is bumped too, so a late write from the dead attempt is refused.
                    task.fence += 1
                    grouped.setdefault(task.config_reference, []).append(task.id)
                    ids.append(task.id)
            for ref, ref_ids in grouped.items():
                with log_context(config_reference=ref):
                    extra = {"event": "tasks_recovered", "config_reference": ref, "recovered_count": len(ref_ids)}
                    if len(ref_ids) == 1:
                        extra["task_id"] = ref_ids[0]
                    log.warning("Recovered %d interrupted task(s) as Failed: %s", len(ref_ids), ref_ids, extra=extra)
            return ids

    # ---- detection (C-05) --------------------------------------------------------------
    def _observe(self):
        head, error = None, None
        try:
            head = bridge.read_head(self.config)
        except bridge.SourceError as exc:
            error = safe(exc)
        with self.sessions.begin() as session:
            session.add(SourceObservation(config_reference=self.config.config_reference, repo_id=self.config.repo_id,
                                          branch=self.config.branch, observed_at=now(), head_revision=head, error=error))
        return head, error

    def observe(self):
        return self._observe()[0]

    def poll_once(self):
        """Create one task when the branch or configuration changed. Never re-creates Failed work."""
        self._last_poll = time.monotonic()
        with log_context(worker_id=self.config.worker_id, config_reference=self.config.config_reference,
                         stage="source"):
            head, source_error = self._observe()
            if head is None:
                log.info("Poll result: source_unavailable (%s)", source_error or "source unavailable",
                         extra={"event": "poll_result", "outcome": "source_unavailable",
                                "error_code": "source_error", "error_type": "SourceError"})
                return "source_unavailable"
            outcome, task_id = None, None
            try:
                with self.sessions.begin() as session:
                    ref = self.config.config_reference
                    if active_task(session, ref):
                        outcome = "already_active"
                    else:
                        last = latest_task(session, ref)
                        if blocks_new_work(last, self.config):
                            outcome, task_id = "retry_required", last.id
                        else:
                            done = latest_task(session, ref, "Completed")
                            if done and done.target_revision == head and done.config_digest == self.config.config_digest:
                                outcome = "unchanged"
                            else:
                                task = create_task(session, self.config, "poll")
                                outcome, task_id = "queued", task.id
            except IntegrityError:
                outcome = "already_active"  # a manual sync took the active slot first
            if outcome == "queued":
                log.info("Detected %s at %s; queued %s", self.config.branch, head[:12], task_id,
                         extra={"event": "task_queued", "task_id": task_id,
                                "trigger": "poll", "head_revision": head})
                log.info("Poll result: queued %s at %s", task_id, head[:12],
                         extra={"event": "poll_result", "outcome": "queued",
                                "task_id": task_id, "head_revision": head})
            elif outcome == "retry_required":
                log.info("Poll result: retry_required for %s at %s", task_id, head[:12],
                         extra={"event": "poll_result", "outcome": "retry_required",
                                "task_id": task_id, "head_revision": head})
            else:
                log.debug("Poll result: %s at %s", outcome, head[:12],
                          extra={"event": "poll_result", "outcome": outcome, "head_revision": head})
            return outcome

    def poll_due(self):
        if self.config.poll_interval <= 0:
            return False
        return self._last_poll is None or time.monotonic() - self._last_poll >= self.config.poll_interval

    # ---- execution (C-02, C-03) --------------------------------------------------------
    def claim(self):
        with log_context(worker_id=self.config.worker_id, config_reference=self.config.config_reference):
            claimed = None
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
                claimed = (task.id, fence, number)
            log.info("Claimed %s (attempt %d)", claimed[0], claimed[2],
                     extra={"event": "task_claimed", "task_id": claimed[0], "attempt": claimed[2]})
            return claimed

    def _owned(self, session, task_id, fence):
        task = session.scalar(select(Task).where(Task.id == task_id).with_for_update())
        if task is None or task.state != "Running" or task.fence != fence:
            raise StaleAttempt(task_id)
        return task

    def _reusable_plan(self, session, exclude_task_id):
        """Find the most recent frozen plan whose commit evidence can be reused."""
        expected_settings = bridge.current_extraction_settings(self.config)
        candidates = session.execute(
            select(Task.id, Task.configuration)
            .where(
                Task.repo_id == self.config.repo_id,
                Task.branch == self.config.branch,
                Task.synthetic.is_(self.config.synthetic),
                Task.target_revision.is_not(None),
                Task.id != exclude_task_id,
            )
            .order_by(Task.queued_at.desc(), Task.id.desc())
        ).all()
        for prev_id, prev_config in candidates:
            if (isinstance(prev_config, dict)
                    and "max_diff_lines" in prev_config
                    and prev_config["max_diff_lines"] != self.config.max_diff_lines):
                continue
            plan = session.scalar(select(Task.plan).where(Task.id == prev_id))
            if not isinstance(plan, dict):
                log.warning("Previous frozen plan from %s is unreadable; reading full history", prev_id,
                            extra={"event": "plan_reuse_skipped"})
                return None
            if "reuse_version" not in plan:
                if plan.get("format") != "a-analysis-units":
                    log.warning("Previous frozen plan from %s is malformed; reading full history", prev_id,
                                extra={"event": "plan_reuse_skipped"})
                    return None
                continue  # pre-reuse plan: read full history once and write reuse_version
            if plan.get("reuse_version") != bridge.PLAN_REUSE_VERSION:
                continue
            if plan.get("extraction_settings") != expected_settings:
                continue
            if (plan.get("repo_id") != self.config.repo_id
                    or plan.get("branch") != self.config.branch
                    or plan.get("synthetic") is not self.config.synthetic
                    or not isinstance(plan.get("evidence"), list)):
                log.warning("Previous frozen plan from %s is inconsistent; reading full history", prev_id,
                            extra={"event": "plan_reuse_skipped"})
                return None
            return plan
        return None

    def _freeze_plan(self, task_id, fence):
        with self.sessions() as session:
            task = session.get(Task, task_id)
            if task.plan is not None:
                return task.plan  # retry: reuse the frozen manifest, never re-read a moved branch
            previous_plan = self._reusable_plan(session, task_id)
        started = time.monotonic()
        head = bridge.read_head(self.config)
        if self.config.expected_head and not head.startswith(self.config.expected_head):
            raise UnitFailed(f"Branch '{self.config.branch}' is at {head[:12]}, not the pinned "
                             f"SOURCE_EXPECTED_HEAD {self.config.expected_head[:12]}.",
                             code="expected_head_mismatch")
        stats = {}
        plan = bridge.build_plan(self.config, head, previous_plan=previous_plan,
                                 on_progress=self.heartbeat, stats=stats)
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
        evidence_by_id = {e["id"]: e for e in plan["evidence"]}
        for unit in plan["units"]:
            if (unit.get("grouping") or {}).get("name") == "selected-document":
                eids = unit["change_set"]["evidence_ids"]
                first = evidence_by_id[eids[0]]
                doc_path = first["locator"]["path"]
                doc_rev = first["revision"]
                log.info("Imported document %s at %s (%d chunk(s))", doc_path, doc_rev[:12], len(eids),
                         extra={"event": "document_imported", "document_path": doc_path,
                                "document_revision": doc_rev, "chunk_count": len(eids)})
        for item in (plan.get("documents") or {}).get("not_imported") or []:
            log.warning("Selected document %s was not imported (%s)", item["path"], item["reason"],
                        extra={"event": "document_not_imported", "document_path": item["path"],
                               "reason": item["reason"]})
        log.info("Froze %s: %d unit(s) at %s (%d commit(s): %d read, %d reused)",
                 task_id, len(rows), head[:12],
                 stats.get("commits", 0), stats.get("commits_read", 0), stats.get("commits_reused", 0),
                 extra={"event": "plan_frozen", "units": len(rows), "target_revision": head,
                        "commits": stats.get("commits", 0),
                        "commits_read": stats.get("commits_read", 0),
                        "commits_reused": stats.get("commits_reused", 0),
                        "duration_ms": _elapsed_ms(started)})
        return plan

    def _complete_unit(self, task_id, fence, unit_id, result=None, reused_run=None):
        with self.sessions.begin() as session:
            task = self._owned(session, task_id, fence)
            unit = session.get(TaskUnit, (task_id, unit_id))
            if unit.state == "completed":
                return bool(unit.reused), unit.candidate_count or 0
            if reused_run is not None:
                run_id, count, reused = reused_run.id, reused_run.candidate_count, True
            else:
                saved = self.store.store_analysis(result, session=session)
                run_id, count, reused = saved["run_id"], saved["candidate_count"], saved["reused"]
            unit.state, unit.run_id, unit.candidate_count, unit.reused = "completed", run_id, count, reused
            unit.error, unit.completed_at = None, now()
            task.completed_units += 1
        return reused, count

    def _fail(self, task_id, fence, number, message, unit_id=None, stage=None):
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
            log.warning("Attempt %d of %s was superseded; its failure was not recorded", number, task_id,
                        extra={"event": "attempt_stale", "stage": stage})

    def _finish(self, task_id, fence, number):
        stamp = now()
        with self.sessions.begin() as session:
            task = self._owned(session, task_id, fence)
            remaining = session.scalar(select(TaskUnit.unit_id).where(TaskUnit.task_id == task_id,
                                                                      TaskUnit.state != "completed").limit(1))
            if remaining is not None or task.completed_units != task.required_units:
                raise UnitFailed("Not every manifest unit was satisfied.", code="incomplete_manifest")
            task.state, task.version, task.finished_at = "Completed", task.version + 1, stamp
            session.execute(update(TaskAttempt).where(TaskAttempt.task_id == task_id, TaskAttempt.number == number)
                            .values(state="Completed", finished_at=stamp))

    def execute(self, task_id, fence, number):
        started = time.monotonic()
        current_stage = "plan"
        current_unit_id = None
        current_unit_position = None
        unit_started = None
        with log_context(worker_id=self.config.worker_id, config_reference=self.config.config_reference,
                         task_id=task_id, attempt=number):
            try:
                with log_context(stage="plan"):
                    plan = self._freeze_plan(task_id, fence)
                units = {u["change_set"]["id"]: u for u in plan["units"]}
                total_units = len(plan["units"])
                with self.sessions() as session:
                    pending = session.scalars(select(TaskUnit).where(TaskUnit.task_id == task_id,
                                                                     TaskUnit.state != "completed")
                                              .order_by(TaskUnit.position)).all()
                for row in pending:
                    current_unit_id = row.unit_id
                    current_unit_position = f"{row.position + 1}/{total_units}"
                    current_stage = "analyse"
                    unit_started = time.monotonic()
                    if self.stopping:
                        raise UnitFailed(
                            "The worker was asked to stop before this task finished. Use Retry to continue.",
                            code="worker_stopping",
                        )
                    with log_context(unit_id=current_unit_id, unit_position=current_unit_position, stage="analyse"):
                        self.heartbeat()  # progress: one beat per unit, so a long task stays healthy
                        log.info("Started unit %s (%s)", current_unit_id, current_unit_position,
                                 extra={"event": "unit_started"})
                        with self.sessions() as session:
                            existing = session.scalar(select(AnalysisRun).where(AnalysisRun.analysis_key == row.analysis_key))
                        if existing is not None:
                            # Same source unit + same configuration already analysed: reuse, no AI call (NFR-02).
                            current_stage = "store"
                            with log_context(stage="store"):
                                reused, count = self._complete_unit(task_id, fence, current_unit_id, reused_run=existing)
                                log.info("Completed unit %s (%s): %d candidate(s) (reused)",
                                         current_unit_id, current_unit_position, count,
                                         extra={"event": "unit_completed", "reused": reused,
                                                "candidate_count": count, "duration_ms": _elapsed_ms(unit_started)})
                            continue
                        self.provider.reset_unit()
                        outcome = bridge.analyse(self.provider, plan, units[current_unit_id])
                        if outcome["status"] != "completed":
                            error = outcome.get("error") or {}
                            code = error.get("code", "analysis_failed")
                            msg = f"Unit {current_unit_id}: {code}: {error.get('message', 'analysis failed')}"
                            failed_step = self.provider.last_step or (
                                outcome["steps"][-1]["step"] if outcome.get("steps") else None
                            )
                            error_type = self.provider.last_error_type or "AnalysisFailure"
                            log.warning("Unit %s (%s) failed (%s)", current_unit_id, current_unit_position, code,
                                        extra={"event": "unit_failed", "step": failed_step,
                                               "error_code": code, "error_type": error_type,
                                               "duration_ms": _elapsed_ms(unit_started)})
                            raise UnitFailed(msg, code=code, error_type=error_type, step=failed_step)
                        current_stage = "store"
                        with log_context(stage="store"):
                            reused, count = self._complete_unit(
                                task_id, fence, current_unit_id,
                                result=AnalysisInput.model_validate(outcome["analysis"]),
                            )
                            log.info("Completed unit %s (%s): %d candidate(s)",
                                     current_unit_id, current_unit_position, count,
                                     extra={"event": "unit_completed", "reused": reused,
                                            "candidate_count": count, "duration_ms": _elapsed_ms(unit_started)})
                current_unit_id = None
                current_unit_position = None
                unit_started = None
                current_stage = "finish"
                with log_context(stage="finish"):
                    self._finish(task_id, fence, number)
                    log.info("Completed %s", task_id,
                             extra={"event": "task_completed", "duration_ms": _elapsed_ms(started),
                                    "units": total_units})
                return "Completed"
            except StaleAttempt:
                log.warning("Attempt %d of %s lost ownership; its late result was discarded", number, task_id,
                            extra={"event": "attempt_stale", "stage": current_stage,
                                   "unit_id": current_unit_id, "unit_position": current_unit_position})
                return "Stale"
            except UnitFailed as exc:
                msg = safe(exc.message)
                step = exc.step if exc.step is not None else (
                    self.provider.last_step if current_stage == "analyse" else None
                )
                log.error("%s", msg,
                          extra={"event": "task_failed", "stage": current_stage,
                                 "unit_id": current_unit_id, "unit_position": current_unit_position,
                                 "step": step, "error_code": exc.code, "error_type": exc.error_type,
                                 "duration_ms": _elapsed_ms(started)})
                self._fail(task_id, fence, number, msg, current_unit_id, stage=current_stage)
            except bridge.SourceError as exc:
                msg = safe(exc)
                log.error("%s", msg,
                          extra={"event": "task_failed", "stage": current_stage,
                                 "unit_id": current_unit_id, "unit_position": current_unit_position,
                                 "error_code": "source_error", "error_type": type(exc).__name__,
                                 "duration_ms": _elapsed_ms(started)})
                self._fail(task_id, fence, number, msg, current_unit_id, stage=current_stage)
            except DomainError as exc:
                msg = safe(f"Storage rejected the result ({exc.code}): {exc.message}")
                if current_unit_id is not None:
                    log.warning("Unit %s (%s) failed (%s)", current_unit_id, current_unit_position, exc.code,
                                extra={"event": "unit_failed", "stage": current_stage,
                                       "unit_id": current_unit_id, "unit_position": current_unit_position,
                                       "error_code": exc.code, "error_type": type(exc).__name__,
                                       "duration_ms": _elapsed_ms(unit_started) if unit_started is not None else None})
                log.error("%s", msg,
                          extra={"event": "task_failed", "stage": current_stage,
                                 "unit_id": current_unit_id, "unit_position": current_unit_position,
                                 "error_code": exc.code, "error_type": type(exc).__name__,
                                 "duration_ms": _elapsed_ms(started)})
                self._fail(task_id, fence, number, msg, current_unit_id, stage=current_stage)
            except Exception as exc:  # never leave a task Running after an unexpected error
                msg = safe(f"Unexpected worker error ({type(exc).__name__}).")
                step = self.provider.last_step if current_stage == "analyse" else None
                log.error("%s", msg, exc_info=True,
                          extra={"event": "task_failed", "stage": current_stage,
                                 "unit_id": current_unit_id, "unit_position": current_unit_position,
                                 "step": step, "error_code": "unexpected", "error_type": type(exc).__name__,
                                 "duration_ms": _elapsed_ms(started)})
                self._fail(task_id, fence, number, msg, current_unit_id, stage=current_stage)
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
        """Replace the heartbeat file atomically, so the healthcheck never reads a partial one."""
        if not self.config.heartbeat_path:
            return
        path = Path(self.config.heartbeat_path)
        temporary = path.with_name(path.name + ".tmp")
        with self._heartbeat_lock:  # the main loop and the heartbeat thread both write
            try:
                temporary.write_text(now(), encoding="utf-8")
                os.replace(temporary, path)
            except OSError:  # never let a heartbeat problem stop the worker
                log.warning("Could not write the heartbeat file", exc_info=True,
                            extra={"event": "heartbeat_failed"})

    def start_heartbeat(self):
        """Start the heartbeat thread (see the module docstring); returns a function that stops it."""
        stop = threading.Event()
        thread = None
        if self.config.heartbeat_path:
            def beat():
                while not stop.wait(self.config.heartbeat_interval):
                    call_ctx = self.provider.active_context()
                    if call_ctx is not None:
                        ctx = {"worker_id": self.config.worker_id,
                               "config_reference": self.config.config_reference, **call_ctx}
                        with log_context(**ctx):
                            self.heartbeat()

            thread = threading.Thread(target=beat, name="worker-heartbeat", daemon=True)
            thread.start()

        def stop_heartbeat():
            stop.set()
            if thread is not None:
                thread.join(timeout=5)
        return stop_heartbeat

    def run_forever(self):
        with log_context(worker_id=self.config.worker_id, config_reference=self.config.config_reference):
            self.recover()
            log.info("Worker %s started: %s", self.config.worker_id, self.config.describe(),
                     extra={"event": "worker_started"})
            self.heartbeat()
            stop_heartbeat = self.start_heartbeat()
            try:
                while not self.stopping:
                    self.heartbeat()
                    try:
                        if self.run_once() is None:
                            time.sleep(self.config.idle_sleep)
                    except Exception:  # database outage etc.: keep the process alive, retry later
                        log.exception("Worker loop error; retrying in %ss", self.config.idle_sleep,
                                      extra={"event": "worker_loop_error"})
                        time.sleep(self.config.idle_sleep)
            finally:
                stop_heartbeat()
            log.info("Worker %s stopped (stop requested: %s)", self.config.worker_id, self.stopping,
                     extra={"event": "worker_stopped"})
