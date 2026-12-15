"""Real TaskService for B's Web/API port (R-08, FR-09). Database-backed, no in-memory state."""

import base64
import json
import logging
import re
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from review_app.database import Candidate, now, sessions
from review_app.identity import canonical_digest
from review_app.storage import DomainError

from .logging_setup import attach_context_filter
from .schema import ACTIVE_STATES, SourceObservation, Task, TaskAttempt, TaskMutation, TaskUnit

log = logging.getLogger("task_runtime.service")
attach_context_filter(log)
TASK_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
ATTEMPT_PAGE = 25


def new_task_id():
    return "task-" + uuid4().hex


def summary(task):
    return {"id": task.id, "kind": task.kind, "state": task.state, "version": task.version,
            "repo_id": task.repo_id, "branch": task.branch, "target_revision": task.target_revision,
            "queued_at": task.queued_at, "started_at": task.started_at, "finished_at": task.finished_at,
            "completed_units": task.completed_units if task.required_units is not None else None,
            "required_units": task.required_units, "error": task.error, "synthetic": task.synthetic}


def create_task(session, config, trigger):
    """Insert a Queued task. The partial unique index rejects a second active task for the source."""
    task = Task(id=new_task_id(), kind="Source sync" if trigger == "manual" else "Source sync (detected change)",
                trigger=trigger, config_reference=config.config_reference, config_digest=config.config_digest,
                configuration=config.requested(), repo_id=config.repo_id, branch=config.branch,
                state="Queued", version=1, fence=0, completed_units=0, queued_at=now(),
                synthetic=config.synthetic)
    session.add(task)
    session.flush()
    return task


def active_task(session, config_reference):
    return session.scalar(select(Task).where(Task.config_reference == config_reference,
                                             Task.state.in_(ACTIVE_STATES)))


def latest_task(session, config_reference, state=None):
    query = select(Task).where(Task.config_reference == config_reference)
    if state:
        query = query.where(Task.state == state)
    return session.scalar(query.order_by(Task.queued_at.desc(), Task.id.desc()).limit(1))


def blocks_new_work(last, config):
    """Failed work waits for an explicit retry, unless the settings have changed since it was queued."""
    return last is not None and last.state == "Failed" and last.config_digest == config.config_digest


class RuntimeTaskService:
    def __init__(self, engine, config):
        self.engine, self.config = engine, config
        self.sessions = sessions(engine)

    # ---- reads -------------------------------------------------------------------------
    def list(self, limit, cursor):
        after = None
        if cursor:
            try:
                after = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
                if (set(after) != {"queued_at", "id", "source"} or after["source"] != self.config.config_reference
                        or not TASK_ID.fullmatch(after["id"])):
                    raise ValueError("cursor scope")
            except (ValueError, TypeError, UnicodeError) as exc:
                raise DomainError("invalid_cursor", "The page cursor does not match this view") from exc
        with self.sessions() as session:
            query = select(Task).where(Task.config_reference == self.config.config_reference)
            if after:
                query = query.where((Task.queued_at < after["queued_at"])
                                    | ((Task.queued_at == after["queued_at"]) & (Task.id < after["id"])))
            rows = session.scalars(query.order_by(Task.queued_at.desc(), Task.id.desc()).limit(limit + 1)).all()
            items = [summary(t) for t in rows[:limit]]
            next_cursor = None
            if len(rows) > limit:
                last = rows[limit - 1]
                next_cursor = base64.urlsafe_b64encode(json.dumps(
                    {"queued_at": last.queued_at, "id": last.id, "source": self.config.config_reference}).encode()).decode()
            return {"items": items, "next_cursor": next_cursor}

    def _task(self, session, task_id):
        task = session.get(Task, task_id) if TASK_ID.fullmatch(task_id or "") else None
        if task is None or task.config_reference != self.config.config_reference:
            raise DomainError("task_not_found", "This task could not be found", 404)
        return task

    @staticmethod
    def _attempts(session, task_id, before):
        query = select(TaskAttempt).where(TaskAttempt.task_id == task_id)
        if before is not None:
            query = query.where(TaskAttempt.number < before)
        rows = session.scalars(query.order_by(TaskAttempt.number.desc()).limit(ATTEMPT_PAGE + 1)).all()
        items = [{"number": a.number, "state": a.state, "started_at": a.started_at,
                  "finished_at": a.finished_at, "error": a.error} for a in rows[:ATTEMPT_PAGE]]
        return {"items": items, "next_before_number": rows[ATTEMPT_PAGE - 1].number if len(rows) > ATTEMPT_PAGE else None}

    def detail(self, task_id):
        with self.sessions() as session:
            task = self._task(session, task_id)
            return {**summary(task), "manifest_id": task.manifest_id, "config_digest": task.config_digest,
                    "attempts": self._attempts(session, task_id, None)}

    def attempts(self, task_id, before):
        with self.sessions() as session:
            self._task(session, task_id)
            return self._attempts(session, task_id, before)

    # ---- idempotent writes -------------------------------------------------------------
    def _receipt(self, session, mutation_id, operation, fingerprint):
        previous = session.get(TaskMutation, mutation_id)
        if previous is None:
            return None
        if previous.operation != operation or previous.fingerprint != fingerprint:
            raise DomainError("mutation_conflict", "This request ID was already used for another task action", 409)
        return previous.result

    def _remember(self, session, mutation_id, operation, fingerprint, result):
        session.add(TaskMutation(mutation_id=mutation_id, operation=operation, fingerprint=fingerprint,
                                 result=result, recorded_at=now()))
        return result

    def sync(self, command):
        fingerprint = canonical_digest({"op": "sync", **command.model_dump()})
        for attempt in range(2):
            queued_task_id = None
            try:
                with self.sessions.begin() as session:
                    previous = self._receipt(session, command.mutation_id, "sync", fingerprint)
                    if previous is not None:
                        return previous
                    active = active_task(session, self.config.config_reference)
                    if active:
                        result = {"outcome": "already_active", "task_id": active.id, "task_version": active.version}
                    else:
                        last = latest_task(session, self.config.config_reference)
                        if blocks_new_work(last, self.config):
                            # Failed work waits for an explicit retry; a sync does not silently replace it.
                            result = {"outcome": "retry_required", "task_id": last.id, "task_version": last.version}
                        else:
                            task = create_task(session, self.config, "manual")
                            queued_task_id = task.id
                            result = {"outcome": "queued", "task_id": task.id, "task_version": task.version}
                    saved = self._remember(session, command.mutation_id, "sync", fingerprint, result)
                if queued_task_id is not None:
                    log.info("Queued %s (manual sync)", queued_task_id,
                             extra={"event": "task_queued", "task_id": queued_task_id,
                                    "config_reference": self.config.config_reference, "trigger": "manual"})
                return saved
            except IntegrityError:
                if attempt:  # a concurrent sync/poll won the unique active slot twice: report, don't loop
                    raise DomainError("task_conflict", "Another task action was recorded at the same time. Reload.", 409)
        raise AssertionError("unreachable")

    def retry(self, task_id, command):
        fingerprint = canonical_digest({"op": "retry", "task_id": task_id, **command.model_dump()})
        try:
            with self.sessions.begin() as session:
                previous = self._receipt(session, command.mutation_id, "retry", fingerprint)
                if previous is not None:
                    return previous
                task = self._task(session, task_id)
                if task.state != "Failed" or task.version != command.expected_version:
                    raise DomainError("task_version_conflict", "Reload the failed task before retrying", 409,
                                      task_id=task_id, current_version=task.version, state=task.state)
                if task.config_digest != self.config.config_digest:
                    raise DomainError("task_configuration_changed",
                                      "The settings changed after this task was queued. "
                                      "Use Sync to start a task with the current settings.", 409, task_id=task_id)
                changed = session.execute(update(Task).where(
                    Task.id == task_id, Task.state == "Failed", Task.version == command.expected_version,
                ).values(state="Queued", version=task.version + 1, error=None, started_at=None, finished_at=None))
                if changed.rowcount != 1:
                    raise DomainError("task_version_conflict", "Reload the failed task before retrying", 409)
                # Failed units become pending again; completed units and old attempts/errors are kept.
                session.execute(update(TaskUnit).where(TaskUnit.task_id == task_id, TaskUnit.state == "failed")
                                .values(state="pending"))
                result = {"outcome": "queued", "task_id": task_id, "task_version": task.version + 1}
                saved = self._remember(session, command.mutation_id, "retry", fingerprint, result)
            log.info("Retry requested for %s", task_id,
                     extra={"event": "task_retry_requested", "task_id": task_id,
                            "config_reference": self.config.config_reference, "outcome": "queued"})
            return saved
        except IntegrityError as exc:
            raise DomainError("task_already_active", "Another task for this source is already queued or running", 409) from exc

    # ---- coverage (read inside B's snapshot Session; no writes, no network) -------------
    def coverage(self, session):
        ref = self.config.config_reference
        observation = session.scalar(select(SourceObservation).where(SourceObservation.config_reference == ref)
                                     .order_by(SourceObservation.id.desc()).limit(1))
        planned = session.scalar(select(Task).where(Task.config_reference == ref, Task.target_revision.is_not(None))
                                 .order_by(Task.queued_at.desc(), Task.id.desc()).limit(1))
        completed = latest_task(session, ref, "Completed")
        pending_review = session.scalar(select(func.count()).select_from(Candidate)
                                        .where(Candidate.review_state == "pending"))
        pending_units = failed_units = None
        if planned is not None:
            counts = dict(session.execute(select(TaskUnit.state, func.count()).where(TaskUnit.task_id == planned.id)
                                          .group_by(TaskUnit.state)).all())
            pending_units, failed_units = counts.get("pending", 0), counts.get("failed", 0)
        notices = []
        detected = observation.head_revision if observation else None
        analysed = completed.target_revision if completed else None
        if observation is None:
            notices.append("The worker has not observed the configured branch yet; coverage is unknown.")
        elif observation.error:
            notices.append("The latest branch check failed: " + observation.error)
        if completed is None:
            notices.append("No task has fully analysed this source yet.")
        elif detected and analysed and detected != analysed:
            notices.append("The branch has a newer revision than the last fully analysed one. "
                           "Answers cover only the analysed revision.")
        if completed is not None and completed.config_digest != self.config.config_digest:
            notices.append("The last complete analysis used a different configuration.")
        plan_docs = (planned.plan.get("documents")
                     if planned is not None and isinstance(planned.plan, dict) else None) or {}
        not_imported = plan_docs.get("not_imported") or []
        if not_imported:
            details = ", ".join(f"{item['path']} ({item['reason']})" for item in not_imported)
            noun = ("1 selected document was" if len(not_imported) == 1
                    else f"{len(not_imported)} selected documents were")
            notices.append(f"{noun} not imported: {details}.")
        notices.append("Pending review count covers all stored candidates in this PoC database.")
        known = observation is not None and not observation.error and completed is not None
        values = {"status": "known" if known else "unknown",
                  "repo_id": self.config.repo_id, "branch": self.config.branch,
                  "observed_at": observation.observed_at if observation else None,
                  "detected_revision": detected,
                  "imported_revision": planned.target_revision if planned else None,
                  "analysis_coverage_revision": analysed,
                  "manifest_id": planned.manifest_id if planned else None,
                  "config_digest": planned.config_digest if planned else None,
                  "pending_analysis_count": pending_units, "failed_unit_count": failed_units,
                  "pending_review_count": pending_review, "notices": notices}
        return {**values, "coverage_version": canonical_digest(values)[:32]}
