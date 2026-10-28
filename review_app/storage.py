"""Atomic analysis persistence and append-only, version-checked review."""

import base64
import copy
import hashlib
import json
import re
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from .contracts import AnalysisInput, ReviewInput
from .database import AnalysisRun, Candidate, ChangeSet, Citation, Evidence, Review, now, sessions
from .identity import ALGORITHM, analysis_identity


class DomainError(Exception):
    def __init__(self, code, message, status=400, **details):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details


def digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("A timestamp needs an explicit timezone")
    return parsed


def full_revision(value):
    return bool(value and re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", value))


class Store:
    def __init__(self, engine):
        self.engine = engine
        self.sessions = sessions(engine)

    @staticmethod
    def _brief(candidate, run, change_set):
        return {
            "id": candidate.id, "analysis_run_id": candidate.analysis_run_id,
            "title": candidate.current_content["title"],
            "description": candidate.current_content["description"],
            "reason_status": candidate.current_content["reason"]["status"],
            "review_state": candidate.review_state, "version": candidate.version,
            "latest_review_id": candidate.latest_review_id,
            "source_time": change_set.source_time, "recorded_at": candidate.recorded_at,
            "repo_id": change_set.snapshot["repo_id"], "branch": change_set.snapshot["branch"],
            "analysed_revision": run.snapshot["analysed_revision"], "synthetic": candidate.synthetic,
        }

    @contextmanager
    def read_snapshot(self):
        """One consistent read, released before any external inference call."""
        with self.engine.connect() as connection:
            if self.engine.dialect.name == "postgresql":
                connection = connection.execution_options(isolation_level="REPEATABLE READ")
            with connection.begin():
                if self.engine.dialect.name == "postgresql":
                    connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                with self.sessions(bind=connection) as session:
                    yield session

    def store_analysis(self, data: AnalysisInput, *, session=None):
        """C may pass an active Session: result + task completion then share its commit.

        No commit/recovery occurs inside a caller-owned transaction. Any exception
        requires the caller to roll back the whole transaction before retrying.
        Worker claim/fencing and completion checks remain C's responsibility.
        """
        external_session = session
        if external_session is not None and (
                not external_session.in_transaction() or external_session.get_bind().engine is not self.engine):
            raise ValueError("Pass an active transaction bound to this Store's engine")
        change = data.change_set
        if data.key_algorithm == ALGORITHM:
            try:
                keys = analysis_identity(change.model_dump(), [e.model_dump() for e in data.evidence], data.analysis_config)
            except (ValueError, TypeError) as exc:
                raise DomainError("invalid_analysis_identity", "Canonical analysis identity could not be computed") from exc
            if (data.analysis_key, change.input_digest, data.config_digest) != (keys["analysis_key"], keys["input_digest"], keys["config_digest"]):
                raise DomainError("analysis_digest_mismatch", "Source/configuration digests do not match the canonical input")
        if data.synthetic != change.synthetic or any(e.synthetic != data.synthetic for e in data.evidence):
            raise DomainError("mixed_provenance", "Synthetic and real inputs must remain separate")
        if not full_revision(data.analysed_revision):
            raise DomainError("invalid_revision", "Use a full source revision")
        try:
            timestamp(data.analysed_at)
            source_times = [timestamp(c["source_time"]) if c.get("source_time") else None for c in change.commits]
            if any(not full_revision(c.get("revision")) for c in change.commits):
                raise ValueError("Use complete commit revisions")
        except (KeyError, ValueError, TypeError) as exc:
            raise DomainError("invalid_source_metadata", "Commit/revision/time metadata is incomplete") from exc
        source_time = min(source_times).astimezone(timezone.utc).isoformat() if all(source_times) else None
        try:
            with (nullcontext(external_session) if external_session is not None else self.sessions.begin()) as session:
                existing = session.scalar(select(AnalysisRun).where(AnalysisRun.analysis_key == data.analysis_key))
                if existing:
                    stored_change = session.get(ChangeSet, existing.change_set_id)
                    if (existing.input_digest != change.input_digest or existing.config_digest != data.config_digest
                            or stored_change.snapshot != change.model_dump()
                            or self._requested_config(existing.snapshot["analysis_config"]) != self._requested_config(data.analysis_config)
                            or existing.snapshot["key_algorithm"] != data.key_algorithm
                            or len({e.id for e in data.evidence}) != len(data.evidence)
                            or set(change.evidence_ids) != {e.id for e in data.evidence}
                            or any(session.get(Evidence, e.id) is None or session.get(Evidence, e.id).snapshot != e.model_dump() for e in data.evidence)):
                        raise DomainError("analysis_key_conflict", "The completed key belongs to different input", 409)
                    return {"run_id": existing.id, "candidate_count": existing.candidate_count, "reused": True}
                items = {e.id: e for e in data.evidence}
                if len(items) != len(data.evidence) or set(change.evidence_ids) != set(items):
                    raise DomainError("invalid_evidence", "Provide every selected evidence item exactly once")
                for item in items.values():
                    if (item.repo_id, item.branch) != (change.repo_id, change.branch):
                        raise DomainError("source_context_mismatch", "Evidence must match the selected repository and branch")
                    if item.revision is not None and not full_revision(item.revision):
                        raise DomainError("invalid_revision", "Evidence needs its full source revision")
                    if item.source_time:
                        try:
                            timestamp(item.source_time)
                        except ValueError as exc:
                            raise DomainError("invalid_source_time", "Evidence time needs an explicit timezone") from exc
                    previous = session.get(Evidence, item.id)
                    snapshot = item.model_dump()
                    if previous and previous.snapshot != snapshot:
                        raise DomainError("immutable_evidence", "An evidence ID cannot replace original content", 409)
                    if not previous:
                        session.add(Evidence(
                            id=item.id, snapshot=snapshot, recorded_at=now(),
                            content_digest=hashlib.sha256(item.content.encode("utf-8")).hexdigest() if item.content is not None else None,
                        ))
                previous_change = session.get(ChangeSet, change.id)
                if previous_change and previous_change.snapshot != change.model_dump():
                    raise DomainError("immutable_change_set", "A source unit cannot change its membership", 409)
                if not previous_change:
                    session.add(ChangeSet(id=change.id, snapshot=change.model_dump(), source_time=source_time))
                session.flush()
                run_snapshot = data.model_dump(exclude={"evidence", "candidates", "change_set", "original_ai_output"})
                session.add(AnalysisRun(
                    id=data.id, analysis_key=data.analysis_key, change_set_id=change.id,
                    input_digest=change.input_digest, config_digest=data.config_digest,
                    snapshot=run_snapshot, original_ai_output=data.original_ai_output,
                    candidate_count=len(data.candidates), completed_at=now(),
                ))
                session.flush()
                for index, proposal in enumerate(data.candidates):
                    self._validate_citations(session, proposal.model_dump(), change.evidence_ids)
                    candidate_id = f"{data.id}-candidate-{index + 1}"
                    if len(candidate_id) > 128:
                        candidate_id = "candidate-" + digest({"run_id": data.id, "index": index})
                    content = proposal.model_dump()
                    session.add(Candidate(
                        id=candidate_id, analysis_run_id=data.id, proposal_index=index,
                        original_proposal=content, current_content=copy.deepcopy(content),
                        field_origins={field: "ai_proposal" for field in ("title", "description", "reason")},
                        review_state="pending", version=1, synthetic=data.synthetic, recorded_at=now(),
                    ))
                    session.flush()
                    for evidence_id in set(content["evidence_ids"] + content["reason"]["evidence_ids"]):
                        session.add(Citation(candidate_id=candidate_id, evidence_id=evidence_id))
                session.flush()
                return {"run_id": data.id, "candidate_count": len(data.candidates), "reused": False}
        except IntegrityError as exc:
            if external_session is not None:
                raise DomainError("storage_identity_conflict", "Roll back the task transaction before retrying", 409) from exc
            # An external caller may retry an uncertain/concurrent completion; no partial result survives.
            with self.sessions() as session:
                existing = session.scalar(select(AnalysisRun).where(AnalysisRun.analysis_key == data.analysis_key))
                if existing and existing.input_digest == change.input_digest and existing.config_digest == data.config_digest:
                    stored_change = session.get(ChangeSet, existing.change_set_id)
                    if (stored_change.snapshot == change.model_dump()
                            and existing.snapshot["key_algorithm"] == data.key_algorithm
                            and self._requested_config(existing.snapshot["analysis_config"]) == self._requested_config(data.analysis_config)
                            and len({e.id for e in data.evidence}) == len(data.evidence)
                            and set(change.evidence_ids) == {e.id for e in data.evidence}
                            and all(session.get(Evidence, e.id) is not None and session.get(Evidence, e.id).snapshot == e.model_dump() for e in data.evidence)):
                        return {"run_id": existing.id, "candidate_count": existing.candidate_count, "reused": True}
            raise DomainError("storage_identity_conflict", "A stored identity conflicts with this analysis", 409) from exc

    @staticmethod
    def _requested_config(config):
        return {key: value for key, value in config.items() if key != "actual_model"}

    @staticmethod
    def _validate_citations(session, content, allowed):
        refs = set(content["evidence_ids"] + content["reason"]["evidence_ids"])
        if not refs.issubset(set(allowed)):
            raise DomainError("invalid_citation", "Citations must belong to this source unit")
        for ref in refs:
            evidence = session.get(Evidence, ref)
            if evidence is None or evidence.snapshot["content"] is None:
                raise DomainError("unavailable_citation", "A cited item must have captured source text")

    def workspace(self):
        with self.sessions() as session:
            counts = {"pending": 0, "approved": 0, "rejected": 0}
            for state, count in session.execute(select(Candidate.review_state, func.count()).group_by(Candidate.review_state)):
                counts[state] = count
            total = sum(counts.values())
            synthetic = session.scalar(select(func.count()).select_from(Candidate).where(Candidate.synthetic.is_(True)))
            return {"counts": counts, "total": total, "synthetic_only": total > 0 and synthetic == total,
                    "completed_analyses": session.scalar(select(func.count()).select_from(AnalysisRun)),
                    "empty_analyses": session.scalar(select(func.count()).select_from(AnalysisRun).where(AnalysisRun.candidate_count == 0))}

    def list_candidates(self, state="all", limit=25, cursor=None):
        after = None
        if cursor:
            try:
                payload = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
                if set(payload) != {"after", "state"} or payload["state"] != state or not isinstance(payload["after"], str):
                    raise ValueError("Cursor scope mismatch")
                after = payload["after"]
            except (ValueError, TypeError, UnicodeError) as exc:
                raise DomainError("invalid_cursor", "The page cursor does not match this view") from exc
        with self.sessions() as session:
            query = (select(Candidate, AnalysisRun, ChangeSet).select_from(Candidate)
                     .join(AnalysisRun, Candidate.analysis_run_id == AnalysisRun.id)
                     .join(ChangeSet, AnalysisRun.change_set_id == ChangeSet.id))
            if state != "all":
                query = query.where(Candidate.review_state == state)
            if after:
                query = query.where(Candidate.id > after)
            rows = session.execute(query.order_by(Candidate.id).limit(limit + 1)).all()
            more = len(rows) > limit
            items = [self._brief(*row) for row in rows[:limit]]
            next_cursor = base64.urlsafe_b64encode(json.dumps({"after": items[-1]["id"], "state": state}).encode()).decode() if more else None
            return {"items": items, "next_cursor": next_cursor}

    def candidate(self, candidate_id):
        with self.sessions() as session:
            candidate = session.get(Candidate, candidate_id)
            if candidate is None:
                raise DomainError("candidate_not_found", "This candidate could not be found", 404)
            run = session.get(AnalysisRun, candidate.analysis_run_id)
            change = session.get(ChangeSet, run.change_set_id)
            reviews = self._review_page(session, candidate_id)
            evidence = [self._evidence(session.get(Evidence, ref)) for ref in change.snapshot["evidence_ids"]]
            return {**self._brief(candidate, run, change),
                    "original_proposal": candidate.original_proposal, "current_content": candidate.current_content,
                    "field_origins": candidate.field_origins,
                    "change_set": change.snapshot, "evidence": evidence,
                    "analysis": {**run.snapshot, "completed_at": run.completed_at, "candidate_count": run.candidate_count},
                    "original_ai_output": run.original_ai_output, "review_page": reviews}

    @staticmethod
    def _evidence(item):
        return {**item.snapshot, "recorded_at": item.recorded_at, "content_digest": item.content_digest}

    def evidence(self, evidence_id):
        with self.sessions() as session:
            item = session.get(Evidence, evidence_id)
            if item is None:
                raise DomainError("evidence_not_found", "This evidence could not be found", 404)
            return self._evidence(item)

    @staticmethod
    def _review_page(session, candidate_id, before=None):
        query = select(Review).where(Review.candidate_id == candidate_id)
        if before is not None:
            query = query.where(Review.resulting_version < before)
        rows = session.scalars(query.order_by(Review.resulting_version.desc()).limit(11)).all()
        return {"items": [row.event for row in rows[:10]],
                "next_before_version": rows[9].resulting_version if len(rows) > 10 else None}

    def review_page(self, candidate_id, before=None):
        with self.sessions() as session:
            if session.get(Candidate, candidate_id) is None:
                raise DomainError("candidate_not_found", "This candidate could not be found", 404)
            return self._review_page(session, candidate_id, before)

    def review(self, candidate_id: str, command: ReviewInput, reviewer_id: str, reviewer_name: str):
        fingerprint = digest({"command": command.model_dump(), "reviewer_id": reviewer_id,
                              "reviewer_name": reviewer_name, "identity_assurance": "declared_demo"})
        with self.sessions.begin() as session:
            previous = session.scalar(select(Review).where(Review.candidate_id == candidate_id, Review.mutation_id == command.mutation_id))
            if previous:
                if previous.fingerprint != fingerprint:
                    raise DomainError("mutation_conflict", "This request ID was already used for another review", 409)
                return previous.receipt
            candidate = session.get(Candidate, candidate_id)
            if candidate is None:
                raise DomainError("candidate_not_found", "This candidate could not be found", 404)
            if candidate.version != command.expected_version or candidate.review_state != "pending":
                raise DomainError("candidate_version_conflict", "The candidate changed. Reload and compare before submitting.", 409,
                                  candidate_id=candidate_id, current_version=candidate.version, review_state=candidate.review_state)
            run = session.get(AnalysisRun, candidate.analysis_run_id)
            change = session.get(ChangeSet, run.change_set_id)
            content = command.content.model_dump()
            self._validate_citations(session, content, change.snapshot["evidence_ids"])
            old = candidate.current_content
            origins = copy.deepcopy(candidate.field_origins)
            changed = []
            for field in ("title", "description", "reason"):
                before = {k: v for k, v in old[field].items() if k != "status"} if field == "reason" else old[field]
                if before != content[field]:
                    origins[field] = "human_edit"
                    changed.append(field)
            content["reason"]["status"] = (
                "unknown" if content["reason"]["text"] is None else
                "reviewer_supplied" if origins["reason"] == "human_edit" else old["reason"]["status"]
            )
            new_state = {"save": "pending", "approve": "approved", "reject": "rejected"}[command.action]
            version, review_id, reviewed_at = candidate.version + 1, str(uuid4()), now()
            result = session.execute(update(Candidate).where(
                Candidate.id == candidate_id, Candidate.version == command.expected_version,
                Candidate.review_state == "pending",
            ).values(current_content=content, field_origins=origins, review_state=new_state,
                     version=version, latest_review_id=review_id))
            if result.rowcount != 1:
                # Concurrent writer won; no event/projection is inserted by this transaction.
                raise DomainError("candidate_version_conflict", "The candidate changed. Reload and compare before submitting.", 409)
            event = {"id": review_id, "candidate_id": candidate_id, "action": command.action,
                     "mutation_id": command.mutation_id, "expected_version": command.expected_version,
                     "resulting_version": version, "resulting_state": new_state,
                     "content_snapshot": content, "changed_fields": changed, "field_origins": origins,
                     "reviewer_id": reviewer_id, "reviewer_name": reviewer_name,
                     "identity_assurance": "declared_demo", "reviewed_at": reviewed_at}
            receipt = {"candidate": {"id": candidate_id, "version": version, "review_state": new_state,
                                      "current_content": content, "field_origins": origins, "latest_review_id": review_id},
                       "review": event}
            session.add(Review(id=review_id, candidate_id=candidate_id, mutation_id=command.mutation_id,
                               fingerprint=fingerprint, action=command.action, resulting_version=version, event=event, receipt=receipt))
            session.flush()
            return receipt
