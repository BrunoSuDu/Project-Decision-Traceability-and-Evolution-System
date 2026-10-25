"""Relational storage. PostgreSQL is the target; SQLite is a local demo adapter."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, ForeignKey, Integer, String, Text,
    UniqueConstraint, Index, create_engine, event, inspect, select, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class SchemaVersion(Base):
    __tablename__ = "schema_version"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(nullable=False)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    content_digest: Mapped[str | None] = mapped_column(String(64))
    recorded_at: Mapped[str] = mapped_column(String(40), nullable=False)


class ChangeSet(Base):
    __tablename__ = "change_sets"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    source_time: Mapped[str | None] = mapped_column(String(40))


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (CheckConstraint("candidate_count >= 0"),)
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    analysis_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    change_set_id: Mapped[str] = mapped_column(ForeignKey("change_sets.id"), nullable=False)
    input_digest: Mapped[str] = mapped_column(String(128), nullable=False)
    config_digest: Mapped[str] = mapped_column(String(128), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    original_ai_output: Mapped[str] = mapped_column(Text, nullable=False)
    candidate_count: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_at: Mapped[str] = mapped_column(String(40), nullable=False)


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("analysis_run_id", "proposal_index"),
        CheckConstraint("review_state IN ('pending','approved','rejected')"),
        CheckConstraint("version >= 1"),
    )
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    analysis_run_id: Mapped[str] = mapped_column(ForeignKey("analysis_runs.id"), nullable=False)
    proposal_index: Mapped[int] = mapped_column(Integer, nullable=False)
    original_proposal: Mapped[dict] = mapped_column(JSON, nullable=False)
    current_content: Mapped[dict] = mapped_column(JSON, nullable=False)
    field_origins: Mapped[dict] = mapped_column(JSON, nullable=False)
    review_state: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    latest_review_id: Mapped[str | None] = mapped_column(String(128))
    recorded_at: Mapped[str] = mapped_column(String(40), nullable=False)
    synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False)


class Citation(Base):
    __tablename__ = "candidate_citations"
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id"), primary_key=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"), primary_key=True)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("candidate_id", "mutation_id"),
        UniqueConstraint("candidate_id", "resulting_version"),
        CheckConstraint("action IN ('save','approve','reject')"),
    )
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id"), nullable=False)
    mutation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    resulting_version: Mapped[int] = mapped_column(Integer, nullable=False)
    event: Mapped[dict] = mapped_column(JSON, nullable=False)
    receipt: Mapped[dict] = mapped_column(JSON, nullable=False)


SCHEMA_VERSION = 2
MIGRATION_INDEXES = (
    Index("ix_candidates_state_id", Candidate.review_state, Candidate.id),
    Index("ix_change_sets_source_time_id", ChangeSet.source_time, ChangeSet.id),
)


def make_engine(url):
    sqlite = url.startswith("sqlite:")
    engine = create_engine(
        url, pool_pre_ping=True,
        connect_args={"check_same_thread": False, "timeout": 15} if sqlite else {},
    )
    if sqlite:
        @event.listens_for(engine, "connect")
        def sqlite_connect(connection, _):
            connection.isolation_level = None
            connection.execute("PRAGMA foreign_keys=ON")

        @event.listens_for(engine, "begin")
        def sqlite_begin(connection):
            connection.exec_driver_sql("BEGIN")
    return engine


def initialize(engine):
    """Transactional, additive v1 -> v2 migration; preserve every retained record."""
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(7421602301)"))
        names = set(inspect(connection).get_table_names())
        if "schema_version" not in names:
            if names.intersection(Base.metadata.tables):
                raise RuntimeError("Unversioned retained tables require manual inspection")
            Base.metadata.create_all(connection)
            connection.execute(SchemaVersion.__table__.insert().values(id=1, version=SCHEMA_VERSION))
            return
        rows = connection.execute(select(SchemaVersion.id, SchemaVersion.version)).all()
        if len(rows) != 1 or rows[0].id != 1 or rows[0].version not in {1, SCHEMA_VERSION}:
            raise RuntimeError("Unsupported database schema version; an explicit migration is required")
        if not set(Base.metadata.tables).issubset(names):
            raise RuntimeError("The versioned database has missing tables; restore a verified backup")
        if rows[0].version == 1:
            for index in MIGRATION_INDEXES:
                index.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.update().where(SchemaVersion.id == 1).values(version=SCHEMA_VERSION))


def sessions(engine):
    return sessionmaker(engine, expire_on_commit=False)
