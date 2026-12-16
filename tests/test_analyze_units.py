"""Acceptance checks for the LLM analysis step, using only scripted (fake) providers."""

import importlib.util
import json
from pathlib import Path
import socket
import sys
import unittest


PIPELINE = Path(__file__).resolve().parents[1] / "pipeline"
sys.path.insert(0, str(PIPELINE))


def load(name):
    spec = importlib.util.spec_from_file_location(name, PIPELINE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


units = load("build_units")
analyzer = load("analyze_units")

# Field sets of B's proposed AnalysisInput / Proposal (contract 0.1, origin/feat/b-review-flow 4d46893).
ANALYSIS_FIELDS = {"contract_version", "id", "analysis_key", "key_algorithm", "config_digest",
                   "analysed_revision", "analysed_at", "analysis_config", "change_set", "evidence",
                   "candidates", "original_ai_output", "synthetic"}
PROPOSAL_FIELDS = {"title", "description", "reason", "evidence_ids"}
REASON_FIELDS = {"text", "evidence_ids", "status"}
NOW = lambda: "2026-10-25T12:00:00+00:00"  # noqa: E731


def commit(index, message, files, parent=None):
    sha = f"{index:x}" * 40
    return {"index": index, "sha": sha[:40], "short_sha": sha[:7], "parents": [parent] if parent else [],
            "author": "Fixture", "date": f"2026-10-14T00:0{index}:00+01:00", "message": message,
            "is_root": parent is None, "is_merge": False, "files": files}


def text_file(path, status, diff):
    return {"path": path, "status": status, "binary": False, "additions": 1, "deletions": 0,
            "truncated": False, "diff": diff}


def binary_file(path, status):
    return {"path": path, "status": status, "binary": True, "additions": 0, "deletions": 0,
            "truncated": False, "diff": None}


def synthetic_units():
    """Four synthetic single-commit units, modelled on the demonstration repository's shapes."""
    first = commit(1, "ci: cache the trained model\n\nWe cache the model so that the deploy job does not retrain it.",
                   [text_file(".github/workflows/ci.yml", "modified", "@@ -1 +1,2 @@\n+  - uses: actions/cache@v4")])
    added = commit(2, "adding the actual model", [binary_file("app/data/model.pkl", "added")], first["sha"])
    removed = commit(3, "corrected mistake", [binary_file("app/data/model.pkl", "deleted")], added["sha"])
    docs = commit(4, "docs: explain the web framework",
                  [text_file("README.md", "modified", "@@ -1 +1 @@\n+We use FastAPI because the course requires it.")],
                  removed["sha"])
    extraction = {"branch": "main", "head_revision": docs["sha"], "settings": {"max_diff_lines": 200},
                  "commits": [first, added, removed, docs]}
    return units.build_units(extraction, "fixture", synthetic=True)


def scripted(group, file=None, commit_summary="Changes a file."):
    """A fake answer function: fixed file/commit answers, and the group answer given as a value or callable."""
    def answer(step, prompt):
        if step == "file":
            return file(prompt) if callable(file) else (file or json.dumps({"summary": "Edits a file.",
                                                                              "stated_reasons": []}))
        if step == "commit":
            return json.dumps({"summary": commit_summary})
        result = group(prompt) if callable(group) else group
        return result if isinstance(result, (str, Exception)) or result is None else json.dumps(result)
    return answer


class AnalysisWithFakeProvider(unittest.TestCase):
    def setUp(self):
        self.doc = synthetic_units()
        self.unit = {u["change_set"]["commits"][0]["revision"][:1]: u for u in self.doc["units"]}
        self.evidence = {e["id"]: e for e in self.doc["evidence"]}

    def ids(self, key, kind):
        return [i for i in self.unit[key]["change_set"]["evidence_ids"] if self.evidence[i]["kind"] == kind]

    def run_unit(self, key, answer):
        provider = analyzer.FakeProvider(answer)
        return analyzer.analyse_unit(provider, self.doc, self.unit[key], now=NOW), provider

    def candidate(self, key, reason, evidence_ids=None):
        if evidence_ids is None:
            evidence_ids = [i for i in self.ids(key, "diff") if self.evidence[i]["content"] is not None]
            evidence_ids = evidence_ids or self.ids(key, "commit_message")
        return {"candidates": [{"title": "Cache the trained model", "description": "CI caches the model.",
                                "evidence_ids": evidence_ids,
                                "reason": reason}]}

    def assert_b_shape(self, analysis):
        self.assertEqual(set(analysis), ANALYSIS_FIELDS)
        for proposal in analysis["candidates"]:
            self.assertEqual(set(proposal), PROPOSAL_FIELDS)
            self.assertEqual(set(proposal["reason"]), REASON_FIELDS)
            self.assertTrue(proposal["evidence_ids"])
            if proposal["reason"]["status"] == "unknown":
                self.assertIsNone(proposal["reason"]["text"])

    def test_zero_candidates_is_a_completed_result(self):
        result, provider = self.run_unit("3", scripted({"candidates": []}))
        self.assertEqual(result["status"], "completed")
        analysis = result["analysis"]
        self.assert_b_shape(analysis)
        self.assertEqual(analysis["candidates"], [])
        self.assertEqual(analysis["analysed_revision"], self.doc["head_revision"])
        self.assertEqual(analysis["analysis_config"]["actual_model"], "fake-model")
        self.assertTrue(analysis["synthetic"])
        self.assertEqual([s for s, _ in provider.calls], ["commit", "group"])
        steps = json.loads(analysis["original_ai_output"])["steps"]
        self.assertEqual([s["step"] for s in steps], ["commit", "group"])

    def test_documented_reason_with_verbatim_quote_is_kept_without_the_quote(self):
        reason = {"status": "documented", "text": "Avoid retraining in the deploy job.",
                  "quote": "so that the deploy job does not retrain it", "evidence_ids": self.ids("1", "commit_message")}
        result, _ = self.run_unit("1", scripted(self.candidate("1", reason)))
        self.assertEqual(result["status"], "completed", result.get("error"))
        self.assert_b_shape(result["analysis"])
        proposal = result["analysis"]["candidates"][0]
        self.assertEqual(proposal["reason"], {"text": "Avoid retraining in the deploy job.",
                                              "evidence_ids": self.ids("1", "commit_message"),
                                              "status": "documented"})
        self.assertIn("so that the deploy job", result["analysis"]["original_ai_output"])

    def test_corrected_mistake_with_unknown_reason_is_accepted(self):
        reason = {"status": "unknown", "text": None, "quote": None, "evidence_ids": []}
        answer = self.candidate("3", reason, self.ids("3", "commit_message"))
        result, provider = self.run_unit("3", scripted(answer))
        self.assertEqual(result["status"], "completed", result.get("error"))
        self.assertEqual(result["analysis"]["candidates"][0]["reason"],
                         {"text": None, "evidence_ids": [], "status": "unknown"})
        # The binary model file was described by a fixed note, never sent to the model.
        self.assertNotIn("file", [s for s, _ in provider.calls])
        self.assertIn("app/data/model.pkl deleted (binary, no text)", provider.calls[0][1])
        citable_section = provider.calls[-1][1].split("Evidence you may cite:\n", 1)[1].split(
            "Unavailable files remain part of the change set", 1)[0]
        self.assertNotIn(self.ids("3", "diff")[0], citable_section)
        self.assertEqual(result["analysis"]["evidence"],
                         [self.evidence[i] for i in self.unit["3"]["change_set"]["evidence_ids"]])

    def test_unavailable_candidate_or_reason_citations_fail_without_discarding_raw_output(self):
        unavailable_id = self.ids("3", "diff")[0]
        for status in ("binary", "skipped", "missing"):
            with self.subTest(availability=status):
                self.evidence[unavailable_id]["availability"] = status
                self.evidence[unavailable_id]["limitation"] = "Synthetic unavailable evidence."
                selected = [self.evidence[i] for i in self.unit["3"]["change_set"]["evidence_ids"]]
                self.unit["3"]["change_set"]["input_digest"] = units.input_digest(
                    self.unit["3"]["change_set"], selected)
                for candidate_refs, reason_refs in (([unavailable_id], []),
                                                    (self.ids("3", "commit_message"), [unavailable_id])):
                    reason = {"status": "unknown", "text": None, "quote": None,
                              "evidence_ids": reason_refs}
                    answer = self.candidate("3", reason, candidate_refs)
                    result, _ = self.run_unit("3", scripted(answer))
                    self.assertEqual(result["status"], "failed")
                    self.assertEqual(result["error"]["code"], "unavailable_citation")
                    self.assertNotIn("analysis", result)
                    self.assertEqual(json.loads(result["steps"][-1]["raw"]), answer)

    def test_invented_reason_without_evidence_fails_the_unit(self):
        reason = {"status": "documented", "text": "The model file was too large for Git.",
                  "quote": "the model file was too large for Git", "evidence_ids": self.ids("3", "commit_message")}
        result, _ = self.run_unit("3", scripted(self.candidate("3", reason)))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"]["code"], "unsupported_reason")
        self.assertNotIn("analysis", result)
        self.assertIn("too large for Git", result["steps"][-1]["raw"])

    def test_documented_reason_needs_text_evidence_and_a_real_quote(self):
        for reason, code in (
            # Quotes the message but cites only the binary diff, which has no text.
            ({"status": "documented", "text": "x", "quote": "corrected mistake", "evidence_ids": self.ids("3", "diff")},
             "unavailable_citation"),
            # Cites the right evidence but gives no quote.
            ({"status": "documented", "text": "x", "quote": None, "evidence_ids": self.ids("3", "commit_message")},
             "unsupported_reason"),
            # A quote too short to show anything.
            ({"status": "documented", "text": "x", "quote": "mistake", "evidence_ids": self.ids("3", "commit_message")},
             "unsupported_reason"),
        ):
            result, _ = self.run_unit("3", scripted(self.candidate("3", reason)))
            self.assertEqual(result["error"]["code"], code, reason)

    def test_broken_or_malformed_output_fails_the_unit(self):
        unknown = {"status": "unknown", "text": None, "quote": None, "evidence_ids": []}
        cases = {
            "not json {": "invalid_output",
            "[]": "invalid_output",
            json.dumps({"answer": []}): "invalid_output",
            json.dumps(self.candidate("3", {**unknown, "text": "Because it was wrong."})): "invalid_output",
            json.dumps(self.candidate("3", {**unknown, "status": "maybe"})): "invalid_output",
            json.dumps({"candidates": [{**self.candidate("3", unknown)["candidates"][0], "title": " "}]}):
                "invalid_output",
        }
        for text, code in cases.items():
            result, _ = self.run_unit("3", scripted(text))
            self.assertEqual((result["status"], result["error"]["code"]), ("failed", code), text)

    def test_citing_evidence_outside_the_change_set_fails(self):
        unknown = {"status": "unknown", "text": None, "quote": None, "evidence_ids": []}
        result, _ = self.run_unit("3", scripted(self.candidate("3", unknown, self.ids("1", "diff"))))
        self.assertEqual(result["error"]["code"], "invalid_citation")
        result, _ = self.run_unit("3", scripted(self.candidate("3", unknown, [])))
        self.assertEqual(result["error"]["code"], "invalid_citation")

    def test_no_response_fails_and_stops_the_unit(self):
        result, provider = self.run_unit("1", scripted({"candidates": []},
                                                       file=lambda p: analyzer.ProviderUnavailable("timed out")))
        self.assertEqual(result["error"]["code"], "provider_unavailable")
        self.assertEqual([s for s, _ in provider.calls], ["file"])
        for empty in (None, "", "   "):
            result, _ = self.run_unit("3", scripted(empty))
            self.assertEqual(result["error"]["code"], "no_output")
        result, _ = self.run_unit("3", scripted(analyzer.ProviderError("model not found")))
        self.assertEqual(result["error"]["code"], "provider_error")

    def test_reasons_quoted_from_diffs_are_verified_before_reaching_the_group_step(self):
        file_answer = json.dumps({"summary": "README explains the framework.",
                                  "stated_reasons": ["We use FastAPI because the course requires it.",
                                                     "FastAPI is the fastest framework available."]})
        seen = []
        result, _ = self.run_unit("4", scripted(lambda prompt: seen.append(prompt) or {"candidates": []},
                                                file=file_answer))
        self.assertEqual(result["status"], "completed")
        self.assertIn("We use FastAPI because the course requires it.", seen[0])
        self.assertNotIn("fastest framework", seen[0])
        steps = json.loads(result["analysis"]["original_ai_output"])["steps"]
        self.assertEqual(steps[0]["rejected_quotes"], ["FastAPI is the fastest framework available."])

    def test_a_documented_reason_may_quote_diff_lines(self):
        file_answer = json.dumps({"summary": "README explains the framework.",
                                  "stated_reasons": ["We use FastAPI because the course requires it."]})
        reason = {"status": "documented", "text": "Required by the course.",
                  "quote": "We use FastAPI because the course requires it", "evidence_ids": self.ids("4", "diff")}
        result, _ = self.run_unit("4", scripted(self.candidate("4", reason), file=file_answer))
        self.assertEqual(result["status"], "completed", result.get("error"))

    def test_changed_input_is_refused(self):
        unit = json.loads(json.dumps(self.unit["3"]))
        self.doc["evidence"] = [dict(e, content="edited") if e["id"] == self.ids("3", "commit_message")[0] else e
                                for e in self.doc["evidence"]]
        result = analyzer.analyse_unit(analyzer.FakeProvider(scripted({"candidates": []})), self.doc, unit, now=NOW)
        self.assertEqual(result["error"]["code"], "input_mismatch")


class AnalysisIdentity(unittest.TestCase):
    def setUp(self):
        self.doc = synthetic_units()
        self.unit = self.doc["units"][2]

    def analyse(self, provider):
        return analyzer.analyse_unit(provider, self.doc, self.unit, now=NOW)["analysis"]

    def test_identity_is_stable_and_ignores_the_actual_model(self):
        answer = scripted({"candidates": []})
        first = self.analyse(analyzer.FakeProvider(answer, model="a"))
        again = self.analyse(analyzer.FakeProvider(answer, model="a"))
        self.assertEqual(first, again)
        # Same requested model, different reported model: audit only, same key.
        drifted = analyzer.FakeProvider(answer, model="a")
        drifted.generate = lambda step, prompt, schema: (answer(step, prompt), "a-v2")
        self.assertEqual(self.analyse(drifted)["analysis_key"], first["analysis_key"])
        self.assertEqual(self.analyse(drifted)["analysis_config"]["actual_model"], "a-v2")
        self.assertNotEqual(self.analyse(analyzer.FakeProvider(answer, model="b"))["analysis_key"],
                            first["analysis_key"])

    def test_keys_match_b_baseline_vector(self):
        # Synthetic baseline vector copied from B's proposal
        # (docs/contracts/analysis-key-vectors.synthetic.json at 4d46893); not real evidence.
        change_set = {"id": "demo-change-set-01", "repo_id": "sample-project", "branch": "main",
                      "commits": [{"revision": "1" * 40, "source_time": "2026-09-18T09:20:00+00:00"}],
                      "explicit_references": [], "evidence_ids": ["demo-evidence-01"], "synthetic": True,
                      "input_digest": "0dfbefd31290dd3dbd6cd1509b327e2524a10826f42162735f58d1ce77125cf2"}
        evidence = [{"id": "demo-evidence-01", "repo_id": "sample-project", "branch": "main", "kind": "diff",
                     "revision": "1" * 40, "locator": {"path": "pipeline/import.py"},
                     "content": ("- result = import_repository(source)\n- return result\n"
                                 "+ task = queue_import(source)\n+ return {\"task_id\": task.id}\n"),
                     "availability": "available", "limitation": None,
                     "source_time": "2026-09-18T09:20:00+00:00", "synthetic": True}]
        configuration = {"provider": "synthetic_fixture", "requested_model": "not-used", "actual_model": None,
                         "prompt_version": "synthetic-v1", "analyser_version": "demo-v1"}
        keys = analyzer.analysis_identity(change_set, evidence, configuration)
        self.assertEqual(keys["config_digest"], "b7fb9fd18cb75a3a61a23567c6750d1eb301d3b1fe20d5c43ad6b458a54eca59")
        self.assertEqual(keys["analysis_key"], "6ad8ed29bc29ac179a7ee92d2d1f4f2053e3ef466e5550517cf2be4a78ffb3a6")


class OllamaProviderWithoutOllama(unittest.TestCase):
    """The Ollama provider's request and response handling, with a fake transport (no server)."""

    def test_request_uses_schema_fixed_options_and_parses_reply(self):
        sent = []

        def transport(url, body, timeout):
            sent.append((url, body, timeout))
            return {"model": "qwen3.5:4b-q4_K_M", "message": {"role": "assistant", "content": "{\"summary\": \"x\"}"}}

        provider = analyzer.OllamaProvider("qwen3.5:4b-q4_K_M", "http://ollama:11434/", timeout=7,
                                           transport=transport)
        text, model = provider.generate("commit", "Summarise", analyzer.COMMIT_SCHEMA)
        self.assertEqual((text, model), ("{\"summary\": \"x\"}", "qwen3.5:4b-q4_K_M"))
        url, body, timeout = sent[0]
        self.assertEqual((url, timeout), ("http://ollama:11434/api/chat", 7))
        self.assertEqual(body["format"], analyzer.COMMIT_SCHEMA)
        self.assertFalse(body["stream"])
        self.assertEqual(body["options"], {"temperature": 0, "seed": 42, "num_ctx": 8192})
        self.assertEqual(provider.describe()["options"]["num_ctx"], "8192")

    def test_errors_and_oversized_prompts_are_reported(self):
        provider = analyzer.OllamaProvider(transport=lambda url, body, timeout: {"error": "model not found"})
        with self.assertRaises(analyzer.ProviderError):
            provider.generate("group", "x", {})
        small = analyzer.OllamaProvider(num_ctx=100, transport=lambda *a: self.fail("must not send"))
        with self.assertRaises(analyzer.PromptTooLarge):
            small.generate("group", "x" * 1000, {})

    def test_unreachable_server_is_provider_unavailable(self):
        # A just-closed local port: connection refused, no Ollama involved.
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        provider = analyzer.OllamaProvider(base_url=f"http://127.0.0.1:{port}", timeout=5)
        with self.assertRaises(analyzer.ProviderUnavailable):
            provider.generate("commit", "x", {})


if __name__ == "__main__":
    unittest.main()
