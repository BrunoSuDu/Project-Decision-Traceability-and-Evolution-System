"""Injectable A/C ports. No real AI, worker, polling or fake production backend."""

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import Field, model_validator

from .contracts import Contract
from .projections import approved_context, unknown_coverage
from .storage import DomainError


class QuestionInput(Contract):
    question: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def nonblank(self):
        self.question = self.question.strip()
        if not self.question:
            raise ValueError("Enter a question")
        return self


class AnswerCitation(Contract):
    candidate_id: str
    candidate_version: int = Field(ge=1, strict=True)
    review_id: str
    evidence_id: str
    revision: str | None
    content_digest: str


class AnswerClaim(Contract):
    text: str = Field(min_length=1, max_length=12000)
    citations: list[AnswerCitation] = Field(min_length=1, max_length=100)


class AnswerOutput(Contract):
    status: Literal["answered", "insufficient_evidence"]
    claims: list[AnswerClaim] = Field(max_length=20)
    limitation: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def support(self):
        if self.status == "answered" and not self.claims:
            raise ValueError("An answer needs supported claims")
        if self.status == "insufficient_evidence" and self.claims:
            raise ValueError("An insufficient-evidence result must not assert claims")
        return self


class Coverage(Contract):
    status: Literal["known", "unknown", "not_connected", "source_history_changed"]
    coverage_version: str | None
    repo_id: str | None
    branch: str | None
    observed_at: str | None
    detected_revision: str | None
    imported_revision: str | None
    analysis_coverage_revision: str | None
    manifest_id: str | None
    config_digest: str | None
    pending_analysis_count: int | None = Field(ge=0)
    failed_unit_count: int | None = Field(ge=0)
    pending_review_count: int | None = Field(ge=0)
    notices: list[str] = Field(max_length=50)


class TaskSummary(Contract):
    id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    kind: str = Field(min_length=1, max_length=80)
    state: Literal["Queued", "Running", "Completed", "Failed"]
    version: int = Field(ge=1, strict=True)
    repo_id: str
    branch: str
    target_revision: str | None
    queued_at: str
    started_at: str | None
    finished_at: str | None
    completed_units: int | None = Field(ge=0)
    required_units: int | None = Field(ge=0)
    error: str | None = Field(default=None, max_length=4000)
    synthetic: bool


class Attempt(Contract):
    number: int = Field(ge=1)
    state: Literal["Running", "Completed", "Failed"]
    started_at: str
    finished_at: str | None
    error: str | None


class AttemptPage(Contract):
    items: list[Attempt] = Field(max_length=25)
    next_before_number: int | None = Field(ge=2)


class TaskDetail(TaskSummary):
    manifest_id: str | None
    config_digest: str | None
    attempts: AttemptPage


class TaskPage(Contract):
    items: list[TaskSummary] = Field(max_length=100)
    next_cursor: str | None


class SyncInput(Contract):
    mutation_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    configuration_reference: str = Field(min_length=1, max_length=128)


class RetryInput(Contract):
    mutation_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    expected_version: int = Field(ge=1, strict=True)


class TaskAction(Contract):
    outcome: Literal["queued", "already_active", "unchanged", "retry_required"]
    task_id: str | None
    task_version: int | None = Field(ge=1)

    @model_validator(mode="after")
    def identified(self):
        if self.outcome != "unchanged" and (not self.task_id or self.task_version is None):
            raise ValueError("A task outcome needs its stored identity and version")
        return self


class AnswerProvider(Protocol):
    def answer(self, question: str, context: dict) -> AnswerOutput: ...


class TaskService(Protocol):
    def list(self, limit: int, cursor: str | None) -> TaskPage: ...
    def detail(self, task_id: str) -> TaskDetail: ...
    def attempts(self, task_id: str, before: int | None) -> AttemptPage: ...
    def sync(self, command: SyncInput) -> TaskAction: ...
    def retry(self, task_id: str, command: RetryInput) -> TaskAction: ...
    def coverage(self, session) -> Coverage: ...


@dataclass(frozen=True)
class Services:
    answerer: AnswerProvider | None = None
    tasks: TaskService | None = None
    configuration_reference: str | None = None


def coverage_reader(services):
    if services.tasks is None:
        return None
    return lambda session: Coverage.model_validate(services.tasks.coverage(session)).model_dump()


def read_coverage(store, services):
    reader = coverage_reader(services)
    if reader is None:
        return unknown_coverage()
    with store.read_snapshot() as session:
        return reader(session)


def answer_question(store, services, question):
    context = approved_context(store, coverage_reader(services))
    notices = list(context["coverage"]["notices"])
    if context["truncated"]:
        notices.append("Only the bounded approved context shown here was supplied; additional approved records were omitted.")
    base = {"context": context, "notices": notices}
    if not context["entries"]:
        return {**base, "status": "empty_history" if context["approved_total"] == 0 else "context_limit",
                "claims": [], "limitation": "No usable approved evidence is available in this context."}
    if services.answerer is None:
        raise DomainError("answer_service_not_connected", "The approved history is available; A's answer service is not connected.", 503)
    # Capture identity before giving a separate copy to the external adapter.
    import copy
    allowed = set()
    for entry in context["entries"]:
        for evidence in entry["evidence"]:
            allowed.add((entry["id"], entry["version"], entry["latest_review_id"], evidence["id"],
                         evidence["revision"], evidence["content_digest"]))
    try:
        raw = services.answerer.answer(question, copy.deepcopy(context))
    except Exception as exc:
        raise DomainError("answer_service_unavailable", "The answer service could not complete this question. Try again later.", 503) from exc
    try:
        output = AnswerOutput.model_validate(raw)
        for claim in output.claims:
            for ref in claim.citations:
                key = (ref.candidate_id, ref.candidate_version, ref.review_id, ref.evidence_id, ref.revision, ref.content_digest)
                if key not in allowed:
                    raise ValueError("Citation is outside the supplied approved snapshot")
    except (ValueError, TypeError) as exc:
        raise DomainError("invalid_answer", "The answer contained invalid or unsupported source references and was not displayed.", 502) from exc
    latest = approved_context(store, coverage_reader(services))
    if latest["snapshot_id"] != context["snapshot_id"]:
        notices.append("History or coverage changed while this answer was generated. The answer refers to the earlier snapshot shown here.")
    return {**base, **output.model_dump()}
