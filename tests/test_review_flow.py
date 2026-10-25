"""B's real storage/API acceptance checks using isolated local databases."""

import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from review_app.contracts import AnalysisInput
from review_app.database import AnalysisRun, Candidate, Evidence, Review
from review_app.demo import sample_analyses, seed_demo
from review_app.storage import DomainError
from review_app.web import Settings, create_app
from tests.db_support import database_url


class ReviewFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="iacd-review-")
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(database_url(self, self.temp.name), "test-reviewer", "Test reviewer")
        self.app = create_app(self.settings)
        self.client = TestClient(self.app, raise_server_exceptions=False)
        self.client.__enter__()
        self.store = self.app.state.store
        self.addCleanup(self.client.__exit__, None, None, None)

    def seed(self):
        seed_demo(self.store)
        return self.client.get("/api/v1/candidates").json()["data"]

    def detail(self, candidate_id):
        response = self.client.get("/api/v1/candidates/" + candidate_id)
        self.assertEqual(response.status_code, 200)
        return response.json()["data"]

    def command(self, candidate_id, action="save", **changes):
        detail = self.detail(candidate_id)
        content = copy.deepcopy(detail["current_content"])
        content["reason"].pop("status")
        content.update(changes)
        return {"expected_version": detail["version"], "mutation_id": str(uuid4()),
                "action": action, "content": content}

    def post(self, candidate_id, command):
        return self.client.post(f"/api/v1/candidates/{candidate_id}/reviews", json=command)

    def test_empty_database_is_not_auto_seeded(self):
        self.assertEqual(self.client.get("/api/v1/candidates").json()["data"], [])
        self.assertEqual(self.client.get("/api/v1/history").json()["data"], [])
        self.assertEqual(self.client.get("/health").json()["data"]["status"], "ok")

    def test_demo_seed_reuses_three_candidates_and_one_zero_result(self):
        self.seed()
        again = seed_demo(self.store)
        self.assertTrue(all(item["reused"] for item in again))
        workspace = self.client.get("/api/v1/workspace").json()["data"]
        self.assertEqual(workspace["counts"], {"pending": 3, "approved": 0, "rejected": 0})
        self.assertEqual((workspace["completed_analyses"], workspace["empty_analyses"]), (4, 1))
        self.assertTrue(workspace["synthetic_only"])

    def test_save_approve_and_reject_publish_only_approved(self):
        first, second, _ = self.seed()
        command = self.command(first["id"], title="Reviewed title")
        self.assertEqual(self.post(first["id"], command).status_code, 200)
        self.assertEqual(self.detail(first["id"])["review_state"], "pending")
        self.assertEqual(self.client.get("/api/v1/history").json()["data"], [])
        self.assertEqual(self.post(first["id"], self.command(first["id"], "approve")).status_code, 200)
        self.assertEqual(self.post(second["id"], self.command(second["id"], "reject")).status_code, 200)
        history = self.client.get("/api/v1/history").json()["data"]
        self.assertEqual([item["id"] for item in history], [first["id"]])
        self.assertEqual(history[0]["title"], "Reviewed title")
        self.assertEqual(self.detail(second["id"])["review_state"], "rejected")

    def test_human_reason_does_not_replace_original_unknown_reason(self):
        first = self.seed()[0]
        before = self.detail(first["id"])
        command = self.command(first["id"], "approve", reason={"text": "My interpretation of this change", "evidence_ids": []})
        result = self.post(first["id"], command)
        self.assertEqual(result.status_code, 200, result.text)
        after = self.detail(first["id"])
        self.assertEqual(after["original_proposal"], before["original_proposal"])
        self.assertEqual(after["original_ai_output"], before["original_ai_output"])
        self.assertEqual(after["evidence"], before["evidence"])
        self.assertEqual(after["original_proposal"]["reason"]["status"], "unknown")
        self.assertEqual(after["current_content"]["reason"]["status"], "reviewer_supplied")
        event = after["review_page"]["items"][0]
        self.assertEqual(event["reviewer_id"], "test-reviewer")
        self.assertEqual(event["identity_assurance"], "declared_demo")
        self.assertNotEqual(event["reviewed_at"], after["source_time"])

    def test_unknown_reason_can_be_approved(self):
        first = self.seed()[0]
        self.assertEqual(self.post(first["id"], self.command(first["id"], "approve")).status_code, 200)
        self.assertIsNone(self.detail(first["id"])["current_content"]["reason"]["text"])

    def test_idempotent_receipt_stale_write_and_terminal_conflict(self):
        first = self.seed()[0]
        command = self.command(first["id"], "save", title="Saved once")
        original = self.post(first["id"], command)
        replay = self.post(first["id"], command)
        self.assertEqual(original.json()["data"], replay.json()["data"])
        self.assertEqual(self.detail(first["id"])["version"], 2)
        changed_payload = copy.deepcopy(command)
        changed_payload["content"]["title"] = "Different request"
        self.assertEqual(self.post(first["id"], changed_payload).status_code, 409)
        stale = {**command, "mutation_id": str(uuid4())}
        self.assertEqual(self.post(first["id"], stale).status_code, 409)
        approval = self.command(first["id"], "approve")
        self.assertEqual(self.post(first["id"], approval).status_code, 200)
        terminal = self.command(first["id"], "reject")
        self.assertEqual(self.post(first["id"], terminal).status_code, 409)
        self.assertEqual(len(self.detail(first["id"])["review_page"]["items"]), 2)

    def test_failed_analysis_rolls_back_every_record_including_first_candidate(self):
        data = sample_analyses()[0].model_dump()
        bad = copy.deepcopy(data["candidates"][0])
        bad["evidence_ids"] = ["absent-evidence"]
        data["candidates"].append(bad)
        with self.assertRaises(DomainError):
            self.store.store_analysis(AnalysisInput.model_validate(data))
        with self.store.sessions() as session:
            for model in (Evidence, AnalysisRun, Candidate, Review):
                self.assertEqual(session.scalar(select(func.count()).select_from(model)), 0)

    def test_reuse_preserves_review_and_rejects_changed_input_or_config(self):
        first = self.seed()[0]
        self.post(first["id"], self.command(first["id"], "approve", title="Approved wording"))
        before = self.detail(first["id"])
        seed_demo(self.store)
        self.assertEqual(self.detail(first["id"]), before)
        changed = sample_analyses()[0].model_dump()
        changed["evidence"][0]["content"] = "Different original content"
        with self.assertRaises(DomainError):
            self.store.store_analysis(AnalysisInput.model_validate(changed))
        changed = sample_analyses()[0].model_dump()
        changed["analysis_config"]["prompt_version"] = "different-prompt"
        with self.assertRaises(DomainError):
            self.store.store_analysis(AnalysisInput.model_validate(changed))

    def test_restart_preserves_data_and_does_not_need_ai(self):
        first = self.seed()[0]
        self.post(first["id"], self.command(first["id"], "approve", title="Survives restart"))
        restarted = create_app(self.settings)
        with TestClient(restarted) as client:
            detail = client.get("/api/v1/candidates/" + first["id"]).json()["data"]
            self.assertEqual(detail["title"], "Survives restart")
            self.assertEqual(detail["review_state"], "approved")
            self.assertEqual(len(client.get("/api/v1/history").json()["data"]), 1)
            # This application has no AI client or credentials at all.
            pending = client.get("/api/v1/candidates?state=pending").json()["data"][0]
            command = self.command(pending["id"], "save", title="Review without AI")
            self.assertEqual(client.post(f"/api/v1/candidates/{pending['id']}/reviews", json=command).status_code, 200)

    def test_review_pages_retain_every_event(self):
        first = self.seed()[0]
        for index in range(12):
            response = self.post(first["id"], self.command(first["id"], title=f"Edit {index}"))
            self.assertEqual(response.status_code, 200)
        page = self.detail(first["id"])["review_page"]
        self.assertEqual(len(page["items"]), 10)
        older = self.client.get(f"/api/v1/candidates/{first['id']}/reviews?before_version={page['next_before_version']}").json()["data"]
        self.assertEqual(len(older["items"]), 2)
        self.assertEqual(len({e["id"] for e in page["items"] + older["items"]}), 12)

    def test_time_unknown_unicode_and_source_text_are_preserved(self):
        data = sample_analyses()[2].model_dump()
        data["evidence"][0]["locator"]["path"] = "设计/存储.md"
        data["evidence"][0]["content"] = '<script>window.sourceExecuted = true</script>'
        self.store.store_analysis(AnalysisInput.model_validate(data))
        detail = self.detail("demo-run-03-candidate-1")
        self.assertIsNone(detail["source_time"])
        self.assertEqual(detail["evidence"][0]["locator"]["path"], "设计/存储.md")
        self.assertEqual(detail["evidence"][0]["content"], data["evidence"][0]["content"])

    def test_reviewer_spoof_invalid_fields_citations_and_cursor_are_rejected(self):
        first = self.seed()[0]
        spoof = {**self.command(first["id"]), "reviewer_id": "someone-else"}
        self.assertEqual(self.post(first["id"], spoof).status_code, 400)
        invalid = self.command(first["id"], title=" ")
        self.assertEqual(self.post(first["id"], invalid).status_code, 400)
        invalid = self.command(first["id"])
        invalid["content"]["evidence_ids"] = ["absent"]
        self.assertEqual(self.post(first["id"], invalid).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/candidates?cursor=invalid").status_code, 400)
        first_page = self.client.get("/api/v1/candidates?limit=1").json()
        self.assertIsNotNone(first_page["meta"]["next_cursor"])
        self.assertEqual(self.client.get("/api/v1/candidates?state=pending&cursor=" + first_page["meta"]["next_cursor"]).status_code, 400)

    def test_cross_origin_write_blocked_and_outage_is_not_empty_history(self):
        first = self.seed()[0]
        blocked = self.client.post(f"/api/v1/candidates/{first['id']}/reviews", json=self.command(first["id"]), headers={"Origin": "https://outside.example"})
        self.assertEqual(blocked.status_code, 403)
        with patch.object(self.store, "list_candidates", side_effect=SQLAlchemyError("sensitive diagnostic")):
            response = self.client.get("/api/v1/history")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "storage_unavailable")
        self.assertNotIn("sensitive diagnostic", response.text)
        self.assertEqual(self.detail(first["id"])["version"], 1)

    def test_missing_candidates_is_invalid_not_a_zero_result(self):
        data = sample_analyses()[0].model_dump()
        data.pop("candidates")
        with self.assertRaises(ValidationError):
            AnalysisInput.model_validate(data)


if __name__ == "__main__":
    unittest.main()
