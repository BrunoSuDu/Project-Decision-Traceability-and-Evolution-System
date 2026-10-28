"""Migration, recovery, consistent approved reads and the unconnected A/C ports."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text

from review_app.backup import export_backup, restore_backup
from review_app.contracts import AnalysisInput, ReviewInput
from review_app.database import (AnalysisRun, Base, Candidate, Evidence, MIGRATION_INDEXES,
                                 Review, SCHEMA_VERSION, SchemaVersion, initialize, make_engine)
from review_app.demo import sample_analyses
from review_app.identity import ALGORITHM, analysis_identity
from review_app.integrations import Services
from review_app.projections import approved_context
from review_app.storage import DomainError, Store, digest
from review_app.web import create_app
from tests.db_support import database_url
from tests.fakes import SyntheticAnswerer, SyntheticTasks, synthetic_services
from tests import test_review_flow as base


class IndependentBTests(unittest.TestCase):
    setUp = base.ReviewFlowTests.setUp
    seed = base.ReviewFlowTests.seed
    detail = base.ReviewFlowTests.detail
    command = base.ReviewFlowTests.command
    post = base.ReviewFlowTests.post

    def approved(self, index=0):
        items = self.seed()
        candidate_id = items[index]["id"]
        self.assertEqual(self.post(candidate_id, self.command(candidate_id, "approve")).status_code, 200)
        return candidate_id

    def integrated_client(self, services=None):
        app = create_app(self.settings, services or synthetic_services())
        client = TestClient(app, raise_server_exceptions=False)
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def extra_engine(self):
        engine = make_engine(database_url(self, self.temp.name))
        self.addCleanup(engine.dispose)
        return engine

    def test_v1_migration_retains_approved_records_and_receipts(self):
        candidate_id = self.approved()
        before = self.detail(candidate_id)
        with self.store.engine.begin() as connection:
            for index in MIGRATION_INDEXES:
                index.drop(connection)
            connection.execute(SchemaVersion.__table__.update().values(version=1))
        initialize(self.store.engine)
        initialize(self.store.engine)
        self.assertEqual(self.detail(candidate_id), before)
        with self.store.engine.connect() as connection:
            self.assertEqual(connection.scalar(select(SchemaVersion.version)), SCHEMA_VERSION)
            self.assertIn("ix_candidates_state_id", {i["name"] for i in inspect(connection).get_indexes("candidates")})

    def test_unknown_or_unversioned_database_is_not_silently_blessed(self):
        engine = self.extra_engine()
        with engine.begin() as connection:
            Evidence.__table__.create(connection)
        with self.assertRaisesRegex(RuntimeError, "Unversioned"):
            initialize(engine)
        with self.store.engine.begin() as connection:
            connection.execute(SchemaVersion.__table__.update().values(version=99))
        with self.assertRaisesRegex(RuntimeError, "Unsupported"):
            initialize(self.store.engine)

    def test_long_analysis_identity_fits_postgres_candidate_key(self):
        item = sample_analyses()[0].model_copy(update={"id": "x" * 128})
        self.store.store_analysis(item)
        result = self.client.get("/api/v1/candidates").json()["data"][0]
        self.assertLessEqual(len(result["id"]), 128)
        self.assertEqual(result["analysis_run_id"], item.id)

    def test_caller_transaction_rolls_back_analysis_and_completion_together(self):
        engine = self.store.engine
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE synthetic_completion (run_id VARCHAR(128) PRIMARY KEY)"))
        item = sample_analyses()[0]
        with self.assertRaisesRegex(RuntimeError, "lost attempt"):
            with self.store.sessions.begin() as session:
                self.store.store_analysis(item, session=session)
                session.execute(text("INSERT INTO synthetic_completion(run_id) VALUES (:id)"), {"id": item.id})
                raise RuntimeError("lost attempt")
        with self.store.sessions() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(AnalysisRun)), 0)
            self.assertEqual(session.scalar(text("SELECT count(*) FROM synthetic_completion")), 0)
        with self.store.sessions.begin() as session:
            self.store.store_analysis(item, session=session)
            session.execute(text("INSERT INTO synthetic_completion(run_id) VALUES (:id)"), {"id": item.id})
        with self.store.sessions() as session:
            self.assertEqual(session.scalar(text("SELECT count(*) FROM synthetic_completion")), 1)
            self.assertEqual(session.scalar(select(func.count()).select_from(Candidate)), 1)
        with self.store.sessions() as session:
            with self.assertRaisesRegex(ValueError, "active transaction"):
                self.store.store_analysis(item, session=session)

    def test_canonical_keys_ignore_later_head_actual_model_and_evidence_order(self):
        item = sample_analyses()[0].model_dump()
        keys = analysis_identity(item["change_set"], item["evidence"], item["analysis_config"])
        changed = copy.deepcopy(item)
        changed["analysed_revision"] = "f" * 40
        changed["analysed_at"] = "2027-01-01T00:00:00Z"
        changed["analysis_config"]["actual_model"] = "runtime-alias"
        changed["evidence"].reverse()
        self.assertEqual(keys, analysis_identity(changed["change_set"], changed["evidence"], changed["analysis_config"]))
        changed["analysis_config"]["prompt_version"] = "changed-prompt"
        self.assertNotEqual(keys["analysis_key"], analysis_identity(changed["change_set"], changed["evidence"], changed["analysis_config"])["analysis_key"])
        changed = copy.deepcopy(item)
        changed["evidence"][0]["content"] += " amended"
        self.assertNotEqual(keys["input_digest"], analysis_identity(changed["change_set"], changed["evidence"], changed["analysis_config"])["input_digest"])
        item["analysis_key"], item["config_digest"], item["key_algorithm"] = keys["analysis_key"], keys["config_digest"], ALGORITHM
        item["change_set"]["input_digest"] = keys["input_digest"]
        self.store.store_analysis(AnalysisInput.model_validate(item))
        item["analysis_key"] = "forged"
        with self.assertRaises(DomainError) as caught:
            self.store.store_analysis(AnalysisInput.model_validate(item))
        self.assertEqual(caught.exception.code, "analysis_digest_mismatch")

    def test_backup_round_trip_preserves_evidence_originals_reviews_and_zero_runs(self):
        candidate_id = self.approved()
        target = self.extra_engine()
        initialize(target)
        path = Path(self.temp.name) / "backup.json"
        receipt = export_backup(self.store.engine, path)
        self.assertEqual(receipt["rows"]["analysis_runs"], 4)
        with self.assertRaises(FileExistsError):
            export_backup(self.store.engine, path)
        restore_backup(target, path)
        restored = Store(target)
        self.assertEqual(restored.candidate(candidate_id), self.detail(candidate_id))
        self.assertEqual(restored.workspace(), self.store.workspace())
        self.assertEqual(restored.store_analysis(sample_analyses()[0])["reused"], True)
        with self.assertRaisesRegex(ValueError, "empty target"):
            restore_backup(target, path)

    def test_bad_backup_never_partially_restores(self):
        self.approved()
        target = self.extra_engine()
        initialize(target)
        path = Path(self.temp.name) / "backup.json"
        export_backup(self.store.engine, path)
        archive = json.loads(path.read_text(encoding="utf-8"))
        archive["payload"]["tables"]["evidence"][0]["snapshot"]["content"] += " changed"
        path.write_text(json.dumps(archive), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "checksum"):
            restore_backup(target, path)
        archive["sha256"] = digest(archive["payload"])
        path.write_text(json.dumps(archive), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "content hash"):
            restore_backup(target, path)
        self.assertEqual(Store(target).workspace()["completed_analyses"], 0)

    def test_postgres_backup_round_trip_across_sqlite_and_postgres(self):
        if self.store.engine.dialect.name != "postgresql":
            self.skipTest("Cross-adapter recovery is checked by scripts/verify_postgres.py")
        candidate_id = self.approved()
        archive = Path(self.temp.name) / "postgres-backup.json"
        export_backup(self.store.engine, archive)
        sqlite_engine = make_engine("sqlite:///" + (Path(self.temp.name) / "portable.sqlite3").as_posix())
        self.addCleanup(sqlite_engine.dispose)
        initialize(sqlite_engine)
        restore_backup(sqlite_engine, archive)
        self.assertEqual(Store(sqlite_engine).candidate(candidate_id), self.detail(candidate_id))
        sqlite_archive = Path(self.temp.name) / "sqlite-backup.json"
        export_backup(sqlite_engine, sqlite_archive)
        postgres_target = self.extra_engine()
        initialize(postgres_target)
        restore_backup(postgres_target, sqlite_archive)
        self.assertEqual(Store(postgres_target).candidate(candidate_id), self.detail(candidate_id))

    def test_timeline_only_approved_orders_known_times_then_unknown(self):
        items = self.seed()
        self.post(items[2]["id"], self.command(items[2]["id"], "approve"))
        self.post(items[0]["id"], self.command(items[0]["id"], "approve"))
        first = self.client.get("/api/v1/timeline?limit=1").json()
        self.assertEqual(first["data"][0]["id"], items[0]["id"])
        self.assertEqual(first["data"][0]["time_basis"], "earliest_linked_commit")
        self.assertIsNotNone(first["data"][0]["reviewed_at"])
        second = self.client.get("/api/v1/timeline", params={"limit": 1, "cursor": first["meta"]["next_cursor"]}).json()
        self.assertEqual(second["data"][0]["id"], items[2]["id"])
        self.assertIsNone(second["data"][0]["source_time"])
        self.assertIsNone(second["meta"]["next_cursor"])
        self.assertEqual(self.client.get("/api/v1/history", params={"cursor": first["meta"]["next_cursor"]}).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/timeline?cursor=bad").status_code, 400)

    def test_empty_history_bypasses_answer_service(self):
        services = synthetic_services()
        client = self.integrated_client(services)
        result = client.post("/api/v1/questions", json={"question": "Why?"})
        self.assertEqual(result.json()["data"]["status"], "empty_history")
        self.assertEqual(services.answerer.calls, [])
        self.assertEqual(client.post("/api/v1/questions", json={"question": "   "}).status_code, 400)

    def test_unconnected_dependencies_are_explicit_not_empty_success(self):
        self.approved()
        self.assertEqual(self.client.get("/api/v1/coverage").json()["data"]["pending_analysis_count"], None)
        self.assertEqual(self.client.post("/api/v1/questions", json={"question": "Why?"}).status_code, 503)
        self.assertEqual(self.client.get("/api/v1/tasks").status_code, 503)
        self.assertEqual(self.client.post("/api/v1/tasks/sync", json={"mutation_id": "m1", "configuration_reference": "configured"}).status_code, 503)

    def test_answer_uses_exact_approved_snapshot_with_original_and_human_provenance(self):
        items = self.seed()
        candidate_id = items[0]["id"]
        command = self.command(candidate_id, "approve")
        command["content"]["reason"]["text"] = "A reviewer interpretation."
        self.post(candidate_id, command)
        services = synthetic_services()
        client = self.integrated_client(services)
        response = client.post("/api/v1/questions", json={"question": "Why?"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()["data"]
        self.assertEqual(data["status"], "answered")
        self.assertEqual(len(data["context"]["entries"]), 1)
        entry = data["context"]["entries"][0]
        self.assertEqual(entry["original_proposal"]["reason"]["status"], "unknown")
        self.assertEqual(entry["current_content"]["reason"]["status"], "reviewer_supplied")
        self.assertEqual(data["claims"][0]["citations"][0]["candidate_version"], 2)
        self.assertNotIn("original_ai_output", entry)

    def test_invalid_foreign_stale_or_changed_source_citations_are_rejected(self):
        self.approved()
        for field, value in [("candidate_id", "pending-or-foreign"), ("candidate_version", 99),
                             ("review_id", "foreign"), ("revision", "f" * 40), ("content_digest", "wrong")]:
            with self.subTest(field=field):
                service = SyntheticAnswerer()
                original = service.answer
                def wrong(question, context):
                    output = original(question, context)
                    output["claims"][0]["citations"][0][field] = value
                    return output
                service.answer = wrong
                client = self.integrated_client(Services(service))
                response = client.post("/api/v1/questions", json={"question": "Why?"})
                self.assertEqual(response.status_code, 502, response.text)

    def test_ai_failure_and_malformed_output_are_distinct(self):
        self.approved()
        for error, expected in [(RuntimeError("secret provider credential"), 503), (None, 502)]:
            service = SyntheticAnswerer()
            if error:
                service.answer = lambda *_: (_ for _ in ()).throw(error)
            else:
                service.answer = lambda *_: {"status": "answered", "claims": []}
            response = self.integrated_client(Services(service)).post("/api/v1/questions", json={"question": "Why?"})
            self.assertEqual(response.status_code, expected)
            self.assertNotIn("secret provider", response.text)

    def test_snapshot_change_is_reported_and_external_adapter_cannot_mutate_returned_context(self):
        self.approved()
        service = SyntheticAnswerer()
        original = service.answer
        def answer(question, context):
            self.assertEqual(client.app.state.store.engine.pool.checkedout(), 0)
            candidate_id = self.client.get("/api/v1/candidates?state=pending").json()["data"][0]["id"]
            self.post(candidate_id, self.command(candidate_id, "approve"))
            output = original(question, context)
            context["entries"][0]["title"] = "adapter mutation"
            return output
        service.answer = answer
        client = self.integrated_client(Services(service))
        result = client.post("/api/v1/questions", json={"question": "Why?"}).json()["data"]
        self.assertTrue(any("changed while" in notice for notice in result["notices"]))
        self.assertNotEqual(result["context"]["entries"][0]["title"], "adapter mutation")

    def test_context_limits_are_explicit(self):
        items = self.seed()
        for item in items:
            self.post(item["id"], self.command(item["id"], "approve"))
        result = approved_context(self.store, limit=1)
        self.assertEqual(len(result["entries"]), 1)
        self.assertEqual(result["approved_total"], 3)
        self.assertTrue(result["truncated"])
        self.assertEqual(approved_context(self.store, character_budget=1)["entries"], [])

    def test_contract_artifacts_match_code_and_golden_key_vectors(self):
        from scripts.export_b_contracts import artifacts
        directory = Path(__file__).resolve().parents[1] / "docs/contracts"
        for name, value in artifacts().items():
            self.assertEqual(json.loads((directory / name).read_text(encoding="utf-8")), value, name)
        vectors = json.loads((directory / "analysis-key-vectors.synthetic.json").read_text(encoding="utf-8"))["vectors"]
        for vector in vectors:
            self.assertEqual(analysis_identity(vector["change_set"], vector["evidence"], vector["configuration"]), vector["expected"])
        specification = self.client.get("/docs").json()
        responses = specification["paths"]["/api/v1/questions"]["post"]["responses"]
        self.assertIn("400", responses)
        self.assertNotIn("422", responses)
        self.assertEqual(responses["400"]["content"]["application/json"]["schema"]["$ref"], "#/components/schemas/ErrorEnvelope")
        self.assertEqual(vectors[0]["expected"], vectors[1]["expected"])
        self.store.store_analysis(AnalysisInput.model_validate(json.loads((directory / "analysis.synthetic.json").read_text(encoding="utf-8"))))

    def test_postgres_approved_context_and_coverage_share_one_snapshot(self):
        if self.store.engine.dialect.name != "postgresql":
            self.skipTest("Repeatable-read behavior is checked by scripts/verify_postgres.py")
        self.approved()
        pending = self.client.get("/api/v1/candidates?state=pending").json()["data"][0]["id"]
        def coverage(session):
            self.post(pending, self.command(pending, "approve"))
            count = session.scalar(select(func.count()).select_from(Candidate).where(Candidate.review_state == "approved"))
            return {"synthetic_approved_count": count}
        result = approved_context(self.store, coverage)
        self.assertEqual(result["coverage"]["synthetic_approved_count"], 1)
        self.assertEqual(len(result["entries"]), 1)
        self.assertEqual(result["approved_total"], 1)
        self.assertEqual(approved_context(self.store)["approved_total"], 2)

    def test_tasks_four_states_progress_attempts_sync_and_idempotent_retry(self):
        client = self.integrated_client()
        first = client.get("/api/v1/tasks?limit=2").json()
        second = client.get("/api/v1/tasks", params={"limit": 2, "cursor": first["meta"]["next_cursor"]}).json()
        self.assertEqual({t["state"] for t in first["data"] + second["data"]}, {"Queued", "Running", "Completed", "Failed"})
        detail = client.get("/api/v1/tasks/synthetic-task-1").json()["data"]
        self.assertEqual(detail["attempts"]["items"][0]["state"], "Failed")
        self.assertEqual(client.get("/api/v1/tasks/synthetic-task-1/attempts?before_number=2").status_code, 200)
        self.assertEqual(client.get("/api/v1/tasks/missing").status_code, 404)
        self.assertEqual(client.post("/api/v1/tasks/sync", json={"mutation_id": "s1", "configuration_reference": "unknown"}).status_code, 400)
        self.assertEqual(client.post("/api/v1/tasks/sync", json={"mutation_id": "s1", "configuration_reference": "synthetic-source"}).status_code, 202)
        command = {"expected_version": 1, "mutation_id": "retry1"}
        response = client.post("/api/v1/tasks/synthetic-task-1/retry", json=command)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(client.post("/api/v1/tasks/synthetic-task-1/retry", json=command).json()["data"], response.json()["data"])
        self.assertEqual(client.post("/api/v1/tasks/synthetic-task-1/retry", json={**command, "mutation_id": "different"}).status_code, 409)
        self.assertEqual(client.get("/api/v1/tasks/synthetic-task-1").json()["data"]["attempts"]["items"][0]["state"], "Failed")

    def test_bad_task_adapter_does_not_expose_internal_error(self):
        service = SyntheticTasks()
        service.list = lambda *_: (_ for _ in ()).throw(RuntimeError("secret endpoint"))
        client = self.integrated_client(Services(tasks=service))
        response = client.get("/api/v1/tasks")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret endpoint", response.text)

    def test_postgres_concurrent_reviews_allow_exactly_one_winner(self):
        if self.store.engine.dialect.name != "postgresql":
            self.skipTest("Real row concurrency is checked by scripts/verify_postgres.py")
        candidate_id = self.seed()[0]["id"]
        barrier = threading.Barrier(2)
        def write(index):
            command = ReviewInput.model_validate(self.command(candidate_id, "save", title=f"Concurrent editor {index}"))
            barrier.wait(timeout=10)
            try:
                self.store.review(candidate_id, command, "test-reviewer", "Test reviewer")
                return "saved"
            except DomainError as error:
                return error.code
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(write, [1, 2]))
        self.assertCountEqual(results, ["saved", "candidate_version_conflict"])
        self.assertEqual(self.detail(candidate_id)["version"], 2)
        self.assertEqual(len(self.detail(candidate_id)["review_page"]["items"]), 1)

    def test_postgres_concurrent_same_analysis_reuses_one_complete_result(self):
        if self.store.engine.dialect.name != "postgresql":
            self.skipTest("Real unique-key concurrency is checked by scripts/verify_postgres.py")
        barrier = threading.Barrier(2)
        def write(_):
            barrier.wait(timeout=10)
            return self.store.store_analysis(sample_analyses()[0])
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(write, [1, 2]))
        self.assertCountEqual([r["reused"] for r in results], [False, True])
        self.assertEqual(self.store.workspace()["total"], 1)
