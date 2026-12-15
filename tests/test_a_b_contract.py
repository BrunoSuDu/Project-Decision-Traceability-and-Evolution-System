"""Synthetic A builder/analyser output through B's real contract and storage.

These checks call a scripted provider and an in-memory SQLite database, never Ollama.
They verify the component boundary, not model quality or worker/Web deployment.
"""

import copy
import json
import unittest

from review_app.contracts import AnalysisInput, ReviewInput
from review_app.database import initialize, make_engine
from review_app.identity import analysis_identity
from review_app.integrations import Services, answer_question
from review_app.projections import approved_context, timeline
from review_app.storage import Store
from tests import test_analyze_units as fixtures
import answer_questions  # noqa: E402  (pipeline/ is on sys.path through the fixtures module)


class AToBContractTests(unittest.TestCase):
    def setUp(self):
        self.doc = fixtures.synthetic_units()
        self.engine = make_engine("sqlite:///:memory:")
        self.addCleanup(self.engine.dispose)
        initialize(self.engine)
        self.store = Store(self.engine)

    def analyse(self, index, reason=None):
        unit = self.doc["units"][index]
        message_ids = [e["id"] for e in self.doc["evidence"]
                       if e["id"] in unit["change_set"]["evidence_ids"] and e["kind"] == "commit_message"]
        if reason is None:
            answer = {"candidates": []}
        else:
            answer = {"candidates": [{"title": "Synthetic model handling decision",
                                      "description": "Synthetic candidate used to check the A/B boundary.",
                                      "evidence_ids": message_ids, "reason": reason(message_ids)}]}
        result = fixtures.analyzer.analyse_unit(
            fixtures.analyzer.FakeProvider(fixtures.scripted(answer)), self.doc, unit, now=fixtures.NOW)
        self.assertEqual(result["status"], "completed", result.get("error"))
        return AnalysisInput.model_validate(result["analysis"])

    def test_binary_change_preserves_evidence_originals_review_and_reuse(self):
        data = self.analyse(2, lambda ids: {"status": "unknown", "text": None,
                                          "quote": None, "evidence_ids": []})
        receipt = self.store.store_analysis(data)
        self.assertEqual(receipt["candidate_count"], 1)
        candidate_id = self.store.list_candidates()["items"][0]["id"]
        detail = self.store.candidate(candidate_id)
        self.assertEqual(detail["original_proposal"], data.candidates[0].model_dump())
        self.assertEqual(detail["original_ai_output"], data.original_ai_output)
        binary = next(e for e in detail["evidence"] if e["availability"] == "binary")
        self.assertIsNone(binary["content"])
        self.assertNotIn(binary["id"], detail["original_proposal"]["evidence_ids"])
        self.assertEqual(approved_context(self.store)["entries"], [])
        content = copy.deepcopy(detail["current_content"])
        content["reason"].pop("status")
        content["title"] = "Synthetic human-reviewed title"
        command = ReviewInput(expected_version=1, mutation_id="synthetic-a-b-approve",
                              action="approve", content=content)
        self.store.review(candidate_id, command, "synthetic-reviewer", "Synthetic reviewer")
        self.assertTrue(self.store.store_analysis(data)["reused"])
        saved = self.store.candidate(candidate_id)
        self.assertEqual(saved["version"], 2)
        self.assertEqual(saved["current_content"]["title"], content["title"])
        self.assertEqual(saved["original_proposal"], data.candidates[0].model_dump())
        self.assertEqual(saved["original_ai_output"], data.original_ai_output)
        self.assertEqual([e["id"] for e in timeline(self.store)["items"]], [candidate_id])
        self.assertEqual(approved_context(self.store)["entries"][0]["field_origins"]["title"], "human_edit")

    def test_documented_and_zero_results_match_b_identity_and_store(self):
        documented = self.analyse(0, lambda ids: {
            "status": "documented", "text": "Avoid retraining in the deploy job.",
            "quote": "so that the deploy job does not retrain it", "evidence_ids": ids})
        empty = self.analyse(1)
        for data in (documented, empty):
            with self.subTest(candidates=len(data.candidates)):
                keys = analysis_identity(data.change_set.model_dump(),
                                         [e.model_dump() for e in data.evidence], data.analysis_config)
                self.assertEqual(data.analysis_key, keys["analysis_key"])
                self.assertEqual(data.config_digest, keys["config_digest"])
                self.assertEqual(data.change_set.input_digest, keys["input_digest"])
                self.assertFalse(self.store.store_analysis(data)["reused"])
                self.assertTrue(self.store.store_analysis(data)["reused"])
        self.assertEqual(self.store.workspace()["completed_analyses"], 2)
        self.assertEqual(self.store.workspace()["empty_analyses"], 1)
        proposal = self.store.candidate(self.store.list_candidates()["items"][0]["id"])
        self.assertEqual(proposal["original_proposal"]["reason"]["status"], "documented")
        self.assertIn("so that the deploy job", proposal["original_ai_output"])

    def test_new_citation_rules_do_not_reuse_the_old_analysis_configuration(self):
        data = self.analyse(1)
        prior = dict(data.analysis_config, prompt_version="a-prompts-v1", analyser_version="a-analyser-0.1")
        old_keys = analysis_identity(data.change_set.model_dump(),
                                     [e.model_dump() for e in data.evidence], prior)
        self.assertNotEqual(data.config_digest, old_keys["config_digest"])
        self.assertNotEqual(data.analysis_key, old_keys["analysis_key"])
        self.assertEqual(json.loads(data.original_ai_output)["steps"][-1]["step"], "group")

    def approve_documented(self):
        data = self.analyse(0, lambda ids: {
            "status": "documented", "text": "Avoid retraining in the deploy job.",
            "quote": "so that the deploy job does not retrain it", "evidence_ids": ids})
        self.store.store_analysis(data)
        candidate_id = self.store.list_candidates()["items"][0]["id"]
        content = copy.deepcopy(self.store.candidate(candidate_id)["current_content"])
        content["reason"].pop("status")
        self.store.review(candidate_id, ReviewInput(expected_version=1, mutation_id="synthetic-answer-approve",
                                                    action="approve", content=content),
                          "synthetic-reviewer", "Synthetic reviewer")
        return candidate_id

    def test_answer_provider_passes_b_citation_checks(self):
        candidate_id = self.approve_documented()
        seen = []

        def model(step, prompt):
            seen.append(prompt)
            if step == "answer_check":
                return json.dumps({"checks": [{"claim": 1, "quote": "so that the deploy job does not retrain it",
                                               "verdict": answer_questions.SUPPORTED}]})
            return json.dumps({"status": "answered", "limitation": None, "claims": [
                {"text": "The model file is built so the deploy job does not retrain it.", "sources": ["E1"]},
                {"text": "Unsupported statement.", "sources": ["E42"]}]})
        services = Services(answerer=answer_questions.HistoryAnswerer(fixtures.analyzer.FakeProvider(model)))
        result = answer_question(self.store, services, "Why is the model not retrained on deploy?")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(len(result["claims"]), 1)
        citation = result["claims"][0]["citations"][0]
        self.assertEqual((citation["candidate_id"], citation["candidate_version"]), (candidate_id, 2))
        self.assertIn("Reason (documented in the source)", seen[0])
        self.assertIn("1 generated statement(s)", result["limitation"])

    def test_answer_provider_without_supported_claims_is_insufficient(self):
        self.approve_documented()
        model = lambda step, prompt: json.dumps({"status": "answered", "limitation": None,
                                                 "claims": [{"text": "Guess.", "sources": []}]})
        services = Services(answerer=answer_questions.HistoryAnswerer(fixtures.analyzer.FakeProvider(model)))
        result = answer_question(self.store, services, "Who approved the database?")
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["claims"], [])

    def test_runtime_connects_answers_only_for_a_real_model(self):
        from task_runtime.__main__ import make_answerer
        from task_runtime.config import RuntimeConfig
        base = dict(database_url="sqlite://", config_reference="synthetic", repo_path="/repo",
                    repo_id="synthetic", branch="main")
        self.assertIsNone(make_answerer(RuntimeConfig(**base, provider="scripted")))
        answerer = make_answerer(RuntimeConfig(**base, provider="ollama", model="synthetic-model", num_ctx=4096))
        self.assertIsInstance(answerer, answer_questions.HistoryAnswerer)
        self.assertEqual((answerer.provider.model, answerer.provider.num_ctx), ("synthetic-model", 4096))


if __name__ == "__main__":
    unittest.main()
