"""Checks for the ground-truth scorer, on synthetic analysis results."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("score_analysis", ROOT / "pipeline" / "score_analysis.py")
scorer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scorer)

HEAD = "f" * 40
SOURCE = {"repo_id": "fixture", "branch": "main", "head_revision": HEAD}


def rev(n):
    return f"{n:x}" * 40


def run_docs(units, candidates_by_unit, failed=()):
    """units: {unit_id: [commit numbers]}; candidates_by_unit: {unit_id: [(title, reason status)]}."""
    units_doc = {**SOURCE, "units": [{"change_set": {"id": uid, "commits": [{"revision": rev(n)} for n in nums]}}
                                     for uid, nums in units.items()]}
    results = []
    for uid in units:
        if uid in failed:
            results.append({"unit_id": uid, "status": "failed", "error": {"code": "invalid_output"}})
            continue
        cands = [{"title": t, "description": "", "evidence_ids": [],
                  "reason": {"status": s, "text": "x" if s == "documented" else None, "evidence_ids": []}}
                 for t, s in candidates_by_unit.get(uid, [])]
        results.append({"unit_id": uid, "status": "completed", "analysis": {"candidates": cands}})
    return {**SOURCE, "format": "a-analysis-results", "results": results}, units_doc


def truth(*decisions):
    entries = [{"id": "EXAMPLE-01", "example": True, "title": "ignored", "commits": ["aaaaaaa"],
                "reason": "documented"}]
    entries += [{"id": i, "title": i, "commits": [rev(n)[:7] for n in nums], "reason": r} for i, nums, r in decisions]
    return {**SOURCE, "format": "a-ground-truth", "decisions": entries}


class ScoreTests(unittest.TestCase):
    def score(self, units, cands, decisions, failed=()):
        analyses, units_doc = run_docs(units, cands, failed)
        return scorer.score(analyses, truth(*decisions), units_doc)

    def test_found_missed_wrong_and_ratios(self):
        report = self.score({"u1": [1], "u2": [2], "u3": [3]},
                            {"u1": [("CI setup", "unknown")], "u3": [("typo fix", "unknown")]},
                            [("D1", [1], "unknown"), ("D2", [2], "unknown")])
        c = report["counts"]
        self.assertEqual((c["found"], c["missed"], c["wrong_candidates"]), (1, 1, 1))
        self.assertEqual((report["recall"], report["precision"]), (0.5, 0.5))
        self.assertEqual(report["missed"][0]["why"], "no candidate")

    def test_reversal_split_over_two_change_sets_is_partial(self):
        report = self.score({"u5": [5], "u6": [6]}, {"u5": [("add model file", "unknown")]},
                            [("REV", [5, 6], "unknown")])
        self.assertEqual(report["counts"]["found_partial"], 1)
        self.assertTrue(report["found"][0]["partial"])

    def test_extra_candidate_for_same_decision_is_duplicate(self):
        report = self.score({"u1": [1, 2]}, {"u1": [("a", "unknown"), ("b", "unknown")]},
                            [("D1", [1, 2], "unknown")])
        self.assertEqual((report["counts"]["found"], report["counts"]["duplicates"],
                          report["counts"]["wrong_candidates"]), (1, 1, 0))

    def test_invented_and_missed_reasons(self):
        report = self.score({"u1": [1], "u2": [2], "u3": [3]},
                            {"u1": [("a", "documented")], "u2": [("b", "unknown")], "u3": [("c", "documented")]},
                            [("UNK", [1], "unknown"), ("DOC", [2], "documented")])
        self.assertEqual(report["counts"]["invented_reasons"], 2)  # on UNK, and on a non-decision
        self.assertEqual([r["id"] for r in report["reasons_missed"]], ["DOC"])

    def test_documented_reason_on_documented_decision_is_not_invented(self):
        report = self.score({"u1": [1]}, {"u1": [("a", "documented")]}, [("DOC", [1], "documented")])
        self.assertEqual(report["counts"]["invented_reasons"], 0)

    def test_failed_unit_is_reported_as_failed_not_as_no_candidate(self):
        report = self.score({"u1": [1]}, {}, [("D1", [1], "unknown")], failed={"u1"})
        self.assertEqual(report["missed"][0]["why"], "its change set failed to analyse")
        self.assertEqual(report["counts"]["failed_units"], 1)

    def test_examples_ignored_and_empty_truth_has_no_ratios(self):
        report = self.score({"u1": [1]}, {"u1": [("a", "unknown")]}, [])
        self.assertEqual(report["counts"]["decisions"], 0)
        self.assertIsNone(report["recall"])
        self.assertIsNone(report["precision"])

    def test_bad_ground_truth_is_refused(self):
        analyses, units_doc = run_docs({"u1": [1]}, {})
        bad = [truth(("D1", [9], "unknown")),                      # commit not in the run
               truth(("D1", [1], "maybe")),                        # bad reason value
               truth(("D1", [1], "unknown"), ("D1", [1], "unknown")),  # repeated id
               {**truth(("D1", [1], "unknown")), "head_revision": "0" * 40}]  # other snapshot
        short = truth(("D1", [1], "unknown"))
        short["decisions"][1]["commits"] = ["111"]
        for gt in bad + [short]:
            with self.assertRaises(scorer.ScoreError):
                scorer.score(analyses, gt, units_doc)

    def test_cli_reads_units_next_to_analyses(self):
        analyses, units_doc = run_docs({"u1": [1]}, {"u1": [("a", "unknown")]})
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name, doc in (("analyses.json", analyses), ("units.json", units_doc),
                              ("gt.json", truth(("D1", [1], "unknown")))):
                (tmp / name).write_text(json.dumps(doc), encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", str(ROOT / "pipeline" / "score_analysis.py"),
                                   str(tmp / "analyses.json"), str(tmp / "gt.json"), "--json", str(tmp / "s.json")],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("Recall 100%", done.stdout)
            self.assertEqual(json.loads((tmp / "s.json").read_text())["counts"]["found"], 1)


if __name__ == "__main__":
    unittest.main()
