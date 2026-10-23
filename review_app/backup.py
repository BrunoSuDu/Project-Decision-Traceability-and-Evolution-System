"""Portable logical backup; only trusted, checksummed archives into empty targets."""

import hashlib
import json
from pathlib import Path

from sqlalchemy import func, select

from .database import AnalysisRun, Base, Candidate, Evidence, Review, SCHEMA_VERSION, SchemaVersion, now
from .storage import Store, digest


def export_backup(engine, destination):
    path = Path(destination).resolve()
    if path.suffix.lower() != ".json":
        raise ValueError("Choose a .json backup file")
    with Store(engine).read_snapshot() as session:
        version = session.scalar(select(SchemaVersion.version).where(SchemaVersion.id == 1))
        if version != SCHEMA_VERSION:
            raise ValueError("Initialize/migrate the database before backing it up")
        tables = {table.name: [dict(row) for row in session.execute(select(table)).mappings()]
                  for table in Base.metadata.sorted_tables if table.name != "schema_version"}
    payload = {"format": "iacd-b-logical-v1", "schema_version": SCHEMA_VERSION, "created_at": now(), "tables": tables}
    archive = {"payload": payload, "sha256": digest(payload)}
    # Exclusive create prevents replacing an earlier backup by accident.
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(archive, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return {"file": str(path), "sha256": archive["sha256"], "rows": {k: len(v) for k, v in tables.items()}}


def restore_backup(engine, source):
    path = Path(source).resolve()
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("This local restore tool supports archives up to 64 MiB")
    archive = json.loads(path.read_text(encoding="utf-8"))
    if set(archive) != {"payload", "sha256"} or digest(archive["payload"]) != archive["sha256"]:
        raise ValueError("Backup checksum does not match")
    payload = archive["payload"]
    tables = [table for table in Base.metadata.sorted_tables if table.name != "schema_version"]
    if (set(payload) != {"format", "schema_version", "created_at", "tables"}
            or payload["format"] != "iacd-b-logical-v1" or payload["schema_version"] != SCHEMA_VERSION
            or set(payload["tables"]) != {table.name for table in tables}):
        raise ValueError("Unsupported backup format or schema")
    with engine.begin() as connection:
        if connection.scalar(select(SchemaVersion.version).where(SchemaVersion.id == 1)) != SCHEMA_VERSION:
            raise ValueError("Initialize an empty target before restoring")
        if engine.dialect.name == "postgresql":
            # Block simultaneous app writes for this one-shot offline restore.
            connection.exec_driver_sql("LOCK TABLE " + ", ".join(table.name for table in tables) + " IN ACCESS EXCLUSIVE MODE")
        for table in tables:
            if connection.scalar(select(func.count()).select_from(table)):
                raise ValueError("Restore requires an empty target; existing records were preserved")
        for table in tables:
            rows = payload["tables"][table.name]
            if not isinstance(rows, list) or any(not isinstance(row, dict) or set(row) != set(table.columns.keys()) for row in rows):
                raise ValueError("Backup row shape does not match the schema")
            for row in rows:
                connection.execute(table.insert().values(**row))
        # Validate content hashes and the review projection in the same transaction.
        with Store(engine).sessions(bind=connection) as session:
            for source in session.scalars(select(Evidence)):
                content = source.snapshot["content"]
                expected = hashlib.sha256(content.encode("utf-8")).hexdigest() if content is not None else None
                if source.content_digest != expected:
                    raise ValueError("Backup evidence content hash does not match")
            for run in session.scalars(select(AnalysisRun)):
                count = session.scalar(select(func.count()).select_from(Candidate).where(Candidate.analysis_run_id == run.id))
                if count != run.candidate_count:
                    raise ValueError("Backup analysis candidate count does not match")
            for candidate in session.scalars(select(Candidate)):
                reviews = session.scalars(select(Review).where(Review.candidate_id == candidate.id).order_by(Review.resulting_version)).all()
                if [r.resulting_version for r in reviews] != list(range(2, candidate.version + 1)):
                    raise ValueError("Backup review history is incomplete")
                if reviews:
                    latest = reviews[-1]
                    event = latest.event
                    if (candidate.latest_review_id != latest.id or event["content_snapshot"] != candidate.current_content
                            or event["resulting_state"] != candidate.review_state or event["field_origins"] != candidate.field_origins):
                        raise ValueError("Backup review projection does not match its latest event")
                elif candidate.latest_review_id is not None or candidate.review_state != "pending" or candidate.original_proposal != candidate.current_content:
                    raise ValueError("Unreviewed backup candidate was modified")
    return {"restored": True, "sha256": archive["sha256"], "rows": {k: len(v) for k, v in payload["tables"].items()}}
