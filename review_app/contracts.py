"""Validated inputs shared by the storage service and Web/API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class APIError(Contract):
    code: str
    message: str
    details: dict
    correlation_id: str


class ErrorEnvelope(Contract):
    error: APIError


class Reason(Contract):
    text: str | None = Field(default=None, max_length=20000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("text")
    @classmethod
    def normalize_text(cls, value):
        return value.strip() or None if value is not None else None


class OriginalReason(Reason):
    status: Literal["documented", "unknown"]

    @model_validator(mode="after")
    def check_status(self):
        if self.status == "unknown" and self.text is not None:
            raise ValueError("An unknown reason must have null text")
        if self.status == "documented" and (not self.text or not self.evidence_ids):
            raise ValueError("A documented reason needs text and source references")
        return self


class Content(Contract):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(min_length=1, max_length=20000)
    reason: Reason
    evidence_ids: list[str] = Field(min_length=1, max_length=100)

    @field_validator("title", "description")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("This field cannot be blank")
        return value.strip()


class Proposal(Content):
    reason: OriginalReason


class ReviewInput(Contract):
    expected_version: int = Field(ge=1, strict=True)
    mutation_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    action: Literal["save", "approve", "reject"]
    content: Content


class EvidenceInput(Contract):
    id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    repo_id: str
    branch: str
    kind: Literal["commit_message", "diff", "document", "discussion_export"]
    revision: str | None
    locator: dict
    content: str | None
    availability: Literal["available", "missing", "skipped", "binary", "truncated"]
    limitation: str | None = None
    source_time: str | None = None
    synthetic: bool

    @model_validator(mode="after")
    def source_shape(self):
        if self.kind != "discussion_export" and not self.revision:
            raise ValueError("Git evidence needs an exact revision")
        if self.availability in {"available", "truncated"} and self.content is None:
            raise ValueError("Available text must include captured content")
        if self.availability != "available" and not self.limitation:
            raise ValueError("Partial or unavailable evidence needs a limitation")
        return self


class ChangeSetInput(Contract):
    id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    repo_id: str
    branch: str
    commits: list[dict] = Field(min_length=1)
    explicit_references: list[str] = Field(default_factory=list)
    evidence_ids: list[str]
    input_digest: str
    synthetic: bool


class AnalysisInput(Contract):
    contract_version: Literal["0.1"] = "0.1"
    id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    analysis_key: str = Field(min_length=1, max_length=128)
    key_algorithm: str
    config_digest: str
    analysed_revision: str
    analysed_at: str
    analysis_config: dict
    change_set: ChangeSetInput
    evidence: list[EvidenceInput]
    candidates: list[Proposal]
    original_ai_output: str
    synthetic: bool
