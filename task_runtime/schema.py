"""C runtime tables, versioned separately from B's review schema (v2 stays untouched).

Additive only: B's tables are created/migrated by B's own initialize(); C adds its own
tables with an independent `runtime_schema_version`. B's logical backup does not yet
include these tables (OF-21) -- this is recorded as an open integration gap.
"""

from sqlalchemy import (JSON, Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text,
                        inspect, select, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from review_app.database import initialize as initialize_review_schema

RUNTIME_SCHEMA_VERSION = 1
TASK_STATES = ("Queued", "Running", "Completed", "Failed")
ACTIVE_STATES = ("Queued", "Running")


class RuntimeBase(DeclarativeBase):
    pass


class RuntimeSchemaVersion(RuntimeBase):
    __tablename__ = "runtime_schema_version"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(nullable=False)


class Task(RuntimeBase):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("state IN ('Queued','Running','Completed','Failed')", name="ck_tasks_state"),
        CheckConstraint("version >= 1 AND fence >= 0 AND completed_units >= 0", name="ck_tasks_counts"),
        # At most one Queued/Running task per configured source: enforced by the database,
        # so a manual sync and the poller cannot both enqueue the same work.
        Index("uq_tasks_one_active_per_source", "config_reference", unique=True,
              sqlite_where=text("state IN ('Queued','Running')"),
              postgresql_where=text("state IN ('Queued','Running')")),
        Index("ix_tasks_source_queued", "config_reference", "queued_at", "id"),
    )
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    kind: Mapped[str] = mapped_column(String(80), nullable=False)
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)
    config_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    config_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    configuration: Mapped[dict] = mapped_column(JSON, nullable=False)
    repo_id: Mapped[str] = mapped_column(String(200), nullable=False)
    branch: Mapped[str] = mapped_column(String(200), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    fence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    target_revision: Mapped[str | None] = mapped_column(String(64))
    manifest_id: Mapped[str | None] = mapped_column(String(128))
    plan: Mapped[dict | None] = mapped_column(JSON)
    required_units: Mapped[int | None] = mapped_column(Integer)
    completed_units: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    queued_at: Mapped[str] = mapped_column(String(40), nullable=False)
    started_at: Mapped[str | None] = mapped_column(String(40))
    finished_at: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)
    synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False)


class TaskAttempt(RuntimeBase):
    __tablename__ = "task_attempts"
    __table_args__ = (CheckConstraint("state IN ('Running','Completed','Failed')", name="ck_attempt_state"),)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), primary_key=True)
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    fence: Mapped[int] = mapped_column(Integer, nullable=False)
    worker_id: Mapped[str] = mapped_column(String(128), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[str] = mapped_column(String(40), nullable=False)
    finished_at: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)


class TaskUnit(RuntimeBase):
    """Frozen manifest entry: one change set the task must cover."""
    __tablename__ = "task_units"
    __table_args__ = (CheckConstraint("state IN ('pending','completed','failed')", name="ck_unit_state"),)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), primary_key=True)
    unit_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_key: Mapped[str] = mapped_column(String(128), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(128))
    candidate_count: Mapped[int | None] = mapped_column(Integer)
    reused: Mapped[bool | None] = mapped_column(Boolean)
    error: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[str | None] = mapped_column(String(40))


class TaskMutation(RuntimeBase):
    """Idempotency receipt for sync/retry requests (stable mutation ID from the UI)."""
    __tablename__ = "task_mutations"
    mutation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    operation: Mapped[str] = mapped_column(String(16), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    recorded_at: Mapped[str] = mapped_column(String(40), nullable=False)


class SourceObservation(RuntimeBase):
    """What the worker saw on the configured branch, and when (coverage / FR-08)."""
    __tablename__ = "source_observations"
    __table_args__ = (Index("ix_observations_source_time", "config_reference", "id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    config_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    repo_id: Mapped[str] = mapped_column(String(200), nullable=False)
    branch: Mapped[str] = mapped_column(String(200), nullable=False)
    observed_at: Mapped[str] = mapped_column(String(40), nullable=False)
    head_revision: Mapped[str | None] = mapped_column(String(64))
    error: Mapped[str | None] = mapped_column(Text)


def initialize_runtime(engine):
    """Create/verify B's schema first, then C's additive runtime schema (transactional)."""
    initialize_review_schema(engine)
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(7421602302)"))
        names = set(inspect(connection).get_table_names())
        ours = set(RuntimeBase.metadata.tables)
        if "runtime_schema_version" not in names:
            if names.intersection(ours - {"runtime_schema_version"}):
                raise RuntimeError("Unversioned runtime tables exist; inspect them before continuing")
            RuntimeBase.metadata.create_all(connection)
            connection.execute(RuntimeSchemaVersion.__table__.insert().values(id=1, version=RUNTIME_SCHEMA_VERSION))
            return "created"
        rows = connection.execute(select(RuntimeSchemaVersion.id, RuntimeSchemaVersion.version)).all()
        if len(rows) != 1 or rows[0].version != RUNTIME_SCHEMA_VERSION:
            raise RuntimeError("Unsupported runtime schema version; an explicit migration is required")
        if not ours.issubset(names):
            raise RuntimeError("Runtime tables are missing; restore a verified backup")
        return "verified"
