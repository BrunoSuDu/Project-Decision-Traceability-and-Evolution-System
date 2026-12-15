"""A's approved-history answer provider with a scripted model (standard library only).

All records here are synthetic. These checks cover prompt building, label-to-citation
mapping and refusal of unsupported claims, not real model answer quality.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import answer_questions as answers  # noqa: E402
from analyze_units import FakeProvider  # noqa: E402


def evidence(eid, kind="commit_message", content="Synthetic message", availability="available"):
    return {"id": eid, "kind": kind, "revision": "a" * 40, "locator": {"path": "app/main.py"},
            "content": content if availability in {"available", "truncated"} else None,
            "availability": availability, "content_digest": "d-" + eid}


def entry(cid, title, reason_status="unknown", reason_text=None, items=None):
    return {"id": cid, "version": 2, "latest_review_id": "rev-" + cid, "title": title,
            "description": "Synthetic description of " + title,
            "current_content": {"title": title, "description": "Synthetic description of " + title,
                                "reason": {"status": reason_status, "text": reason_text, "evidence_ids": []},
                                "evidence_ids": [item["id"] for item in items or []]},
            "reason_status": reason_status, "source_time": "2026-09-01T10:00:00+00:00",
            "reviewed_at": "2026-10-01T10:00:00+00:00", "evidence": items or []}


def context():
    return {"entries": [
        entry("c-ci", "Run tests in GitHub Actions", "documented", "So every push is checked.",
              [evidence("ev-ci-msg", content="add CI so every push is checked"),
               evidence("ev-ci-diff", kind="diff", content="+on: push")]),
        entry("c-model", "Stop storing the model file in Git", "reviewer_supplied", "Reviewer thinks it was size.",
              [evidence("ev-model-msg", content="remove model.pkl"),
               evidence("ev-model-bin", kind="diff", availability="binary")]),
    ], "coverage": {"notices": []}, "approved_total": 2, "truncated": False}


def verdicts(*values):
    return {"checks": [{"claim": number, "quote": "synthetic", "verdict": value} for number, value in enumerate(values, 1)]}


def provider(reply, check=None):
    """Scripted replies: the answer, then a check that confirms every claim unless one is given."""
    check = check if check is not None else verdicts(*[answers.SUPPORTED] * answers.MAX_CLAIMS)
    return FakeProvider(lambda step, prompt: json.dumps(check if step == "answer_check" else reply))


class AnswerMapping(unittest.TestCase):
    def test_labels_become_exact_b_citations(self):
        fake = provider({"status": "answered", "limitation": None, "claims": [
            {"text": "Tests run in GitHub Actions so every push is checked [E1].", "sources": ["E1"]}]})
        result = answers.HistoryAnswerer(fake).answer("Why do we use GitHub Actions?", context())
        self.assertEqual(result["status"], "answered")
        claim = result["claims"][0]
        self.assertNotIn("E1", claim["text"])
        self.assertTrue(claim["text"].endswith("checked."))
        self.assertEqual(claim["citations"], [{"candidate_id": "c-ci", "candidate_version": 2,
                                               "review_id": "rev-c-ci", "evidence_id": "ev-ci-msg",
                                               "revision": "a" * 40, "content_digest": "d-ev-ci-msg"}])
        self.assertEqual(fake.calls[0][0], "answer")
        self.assertIn("approved records only", result["limitation"])

    def test_decision_label_cites_all_its_evidence(self):
        fake = provider({"status": "answered", "limitation": None,
                         "claims": [{"text": "CI was added.", "sources": ["D1"]}]})
        result = answers.HistoryAnswerer(fake).answer("What about CI?", context())
        self.assertEqual([c["evidence_id"] for c in result["claims"][0]["citations"]], ["ev-ci-msg", "ev-ci-diff"])

    def test_unsupported_claims_are_removed_and_none_left_is_insufficient(self):
        fake = provider({"status": "answered", "limitation": None, "claims": [
            {"text": "It was decided by the CTO.", "sources": []},
            {"text": "Invented source.", "sources": ["E99", "X1"]}]})
        result = answers.HistoryAnswerer(fake).answer("Who decided CI?", context())
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["claims"], [])
        self.assertIn("2 generated statement(s)", result["limitation"])

    def test_model_insufficient_evidence_is_kept(self):
        fake = provider({"status": "insufficient_evidence", "claims": [], "limitation": "Nothing about databases."})
        result = answers.HistoryAnswerer(fake).answer("Which database?", context())
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIn("Nothing about databases.", result["limitation"])

    def test_supported_claims_count_even_if_the_model_says_insufficient(self):
        fake = provider({"status": "insufficient_evidence", "limitation": "Details for A and B are missing.",
                         "claims": [{"text": "The plan has three parts (A, B, C).", "sources": ["D1"]}]})
        result = answers.HistoryAnswerer(fake).answer("How many parts?", context())
        self.assertEqual(result["status"], "answered")
        self.assertIn("Details for A and B are missing.", result["limitation"])

    def test_caveat_comes_first_and_process_notes_follow_the_marker(self):
        fake = provider({"status": "answered", "limitation": "Details for A and B are missing.",
                         "claims": [{"text": "The plan has three parts.", "sources": ["D1"]}]})
        caveat, about = answers.HistoryAnswerer(fake).answer("How many parts?", context())["limitation"].split("\n\n")
        self.assertEqual(caveat, "Details for A and B are missing.")
        self.assertTrue(about.startswith(answers.ABOUT_MARKER))
        self.assertIn("a-answer-prompts-v5", about)
        fake = provider({"status": "answered", "limitation": None,
                         "claims": [{"text": "The plan has three parts.", "sources": ["D1"]}]})
        self.assertTrue(answers.HistoryAnswerer(fake).answer("Parts?", context())["limitation"].startswith(answers.ABOUT_MARKER))

    def test_unreadable_reply_fails_instead_of_answering(self):
        fake = FakeProvider(lambda step, prompt: "not json")
        with self.assertRaises(answers.AnswerFailure):
            answers.HistoryAnswerer(fake).answer("Why?", context())


    def test_claims_the_check_does_not_confirm_are_removed(self):
        reply = {"status": "answered", "limitation": None, "claims": [
            {"text": "Every push is checked.", "sources": ["D1"]}, {"text": "The model was too big.", "sources": ["D1"]},
            {"text": "Redis is used.", "sources": ["D1"]}, {"text": "Not mentioned by the check.", "sources": ["D1"]}]}
        fake = provider(reply, verdicts(answers.SUPPORTED, "true_but_does_not_answer", "not_stated"))
        result = answers.HistoryAnswerer(fake).answer("Why CI?", context())
        self.assertEqual([claim["text"] for claim in result["claims"]], ["Every push is checked."])
        self.assertIn("3 generated statement(s) were removed because a second check", result["limitation"])
        self.assertEqual([call[0] for call in fake.calls], ["answer", "answer_check"])
        self.assertIn("add CI so every push is checked", fake.calls[1][1])  # the check reads the same records
        result = answers.HistoryAnswerer(provider(reply, verdicts(*["not_stated"] * 4))).answer("Why CI?", context())
        self.assertEqual((result["status"], result["claims"]), ("insufficient_evidence", []))

    def test_unreadable_check_fails_and_no_claims_need_no_check(self):
        claims = {"status": "answered", "limitation": None, "claims": [{"text": "A.", "sources": ["D1"]}]}
        for broken in ([], {"checks": [{"claim": 1}]}, {"checks": None}):
            with self.assertRaises(answers.AnswerFailure):
                answers.HistoryAnswerer(provider(claims, broken)).answer("Why?", context())
        fake = provider({"status": "insufficient_evidence", "claims": [], "limitation": None})
        answers.HistoryAnswerer(fake).answer("Why?", context())
        self.assertEqual([call[0] for call in fake.calls], ["answer"])


class AnswerPrompt(unittest.TestCase):
    def test_reason_origin_and_time_caveats_are_in_the_prompt(self):
        prompt, labels, included, total = answers.build_prompt("Why remove the model?", context(), 20000)
        self.assertEqual((included, total), (2, 2))
        self.assertIn("written by a human reviewer, not found in the source", prompt)
        self.assertIn("Reason (documented in the source): So every push is checked.", prompt)
        self.assertIn("not a verified decision date", prompt)
        self.assertIn("(no text captured: binary)", prompt)
        # The most related decision comes first.
        self.assertTrue(prompt.index("Stop storing the model") < prompt.index("Run tests in GitHub Actions"))
        self.assertEqual(labels["D1"][0]["candidate_id"], "c-model")

    def test_long_evidence_is_shortened_and_budget_limits_decisions(self):
        data = context()
        data["entries"][0]["evidence"][1]["content"] = "+x\n" * 5000
        prompt, labels, included, total = answers.build_prompt("CI?", data, 2500)
        self.assertIn("[... shortened ...]", prompt)
        self.assertLess(included, total)
        fake = provider({"status": "answered", "limitation": None,
                         "claims": [{"text": "Something.", "sources": ["D1"]}]})
        answerer = answers.HistoryAnswerer(fake)
        answerer._budget = lambda: 2500
        self.assertIn("given the 1 most related of the 2", answerer.answer("CI?", data)["limitation"])

    def test_hyphens_and_plurals_match_and_summary_counts_double(self):
        data = context()
        plan = entry("c-plan", "Adopt team work-allocation plan", items=[evidence("ev-plan", content="add plan")])
        plan["current_content"]["description"] = "Define A/B/C work packages for the team."
        data["entries"].append(plan)
        ranked = answers.rank_entries("What was the split of work? How many parts and packages?", data["entries"])
        self.assertEqual(ranked[0]["id"], "c-plan")
        self.assertEqual(answers._words("work-allocation parts packages class"),
                         {"work", "allocation", "part", "package", "class"})

    def test_at_most_max_decisions_and_capped_evidence_per_decision(self):
        many = [entry(f"c{i}", f"Decision {i}", items=[evidence(f"ev{i}-{j}", content="x" * 1100) for j in range(4)])
                for i in range(12)]
        prompt, labels, included, total = answers.build_prompt("anything", {"entries": many}, 10 ** 6)
        self.assertEqual((included, total), (answers.MAX_DECISIONS, 12))
        self.assertIn("2 more evidence record(s) of D1 not shown", prompt)
        self.assertEqual(len(labels["D1"]), 2)  # a decision label cites only shown evidence

    def test_nothing_fits_means_no_model_call(self):
        fake = provider({})
        answerer = answers.HistoryAnswerer(fake)
        answerer._budget = lambda: 10
        result = answerer.answer("Why?", context())
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(fake.calls, [])

    def test_ollama_answerer_uses_its_own_system_prompt(self):
        sent = []
        answerer = answers.make_ollama_answerer("synthetic-model", "http://ollama:11434", 5, 8192)
        answerer.provider.transport = lambda url, body, timeout: sent.append(body) or {
            "model": "synthetic-model", "message": {"content": json.dumps(
                {"status": "insufficient_evidence", "claims": [], "limitation": None})}}
        answerer.answer("Why?", context())
        self.assertEqual(sent[0]["messages"][0]["content"], answers.ANSWER_SYSTEM_PROMPT)
        self.assertEqual(sent[0]["format"], answers.ANSWER_SCHEMA)
        # The model must write its claims before it judges whether the question can be answered.
        self.assertEqual(list(sent[0]["format"]["properties"]), ["claims", "limitation", "status"])
        self.assertFalse(sent[0]["think"])
        self.assertEqual(sent[0]["options"]["num_predict"], answers.ANSWER_MAX_TOKENS)


if __name__ == "__main__":
    unittest.main()
