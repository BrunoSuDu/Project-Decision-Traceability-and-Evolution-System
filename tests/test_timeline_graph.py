"""Approved-only timeline graph: order, evidence files, shared-file links and the common-file rule."""

import json
import unittest

from review_app.contracts import AnalysisInput
from review_app.projections import timeline_graph
from review_app.storage import digest
from tests import test_review_flow as base

CONFIG = {"provider": "synthetic_fixture", "requested_model": "not-used", "actual_model": None,
          "prompt_version": "synthetic-graph-v1", "analyser_version": "graph-test-v1"}


def graph_run(number, files, source_time, titles=None):
    """Synthetic run; files are (kind, locator) pairs of one change set."""
    revision = f"{number:02d}" * 20
    evidence = [{"id": f"graph-ev-{number}-{index}", "repo_id": "sample-project", "branch": "main", "kind": kind,
                 "revision": revision, "locator": locator, "content": "+synthetic graph fixture\n",
                 "availability": "available", "source_time": source_time, "synthetic": True}
                for index, (kind, locator) in enumerate(files)]
    proposals = [{"title": title, "description": "Synthetic graph fixture.",
                  "reason": {"text": None, "status": "unknown", "evidence_ids": []},
                  "evidence_ids": [evidence[0]["id"]]} for title in titles or [f"Graph decision {number}"]]
    change = {"id": f"graph-change-{number}", "repo_id": "sample-project", "branch": "main",
              "commits": [{"revision": revision, "source_time": source_time}], "explicit_references": [],
              "evidence_ids": [item["id"] for item in evidence], "input_digest": digest(evidence), "synthetic": True}
    return AnalysisInput.model_validate({
        "id": f"graph-run-{number}", "analysis_key": digest({"input": change["input_digest"], "config": CONFIG}),
        "key_algorithm": "synthetic-demo-v1", "config_digest": digest(CONFIG), "analysed_revision": revision,
        "analysed_at": "2026-10-01T10:00:00+00:00", "analysis_config": CONFIG, "change_set": change,
        "evidence": evidence, "candidates": proposals,
        "original_ai_output": json.dumps({"candidates": proposals}), "synthetic": True})


def diff(path, **extra):
    return "diff", {"commit": "synthetic", "path": path, **extra}


class TimelineGraphTests(unittest.TestCase):
    setUp = base.ReviewFlowTests.setUp
    detail = base.ReviewFlowTests.detail
    command = base.ReviewFlowTests.command
    post = base.ReviewFlowTests.post

    def seed_graph(self):
        runs = [
            graph_run(1, [("commit_message", {"commit": "synthetic", "field": "message"}), diff("README.md"),
                          diff("docs/a.md"), diff("src/x.py")], "2026-09-01T10:00:00+00:00"),
            graph_run(2, [diff("README.md"), diff("docs/a.md")], "2026-09-02T10:00:00+00:00"),
            graph_run(3, [diff("README.md"), diff("src/x.py"), diff("src/new.py", old_path="src/old.py", status="renamed"),
                          ("document", {"path": "docs/spec.md"})], "2026-09-03T10:00:00+00:00"),
            graph_run(4, [diff("README.md"), diff("src/old.py")], None),
            graph_run(5, [diff("README.md"), diff("docs/b.md")], "2026-09-04T10:00:00+00:00",
                      titles=["Graph decision 5a", "Graph decision 5b"]),
            graph_run(6, [diff("README.md"), diff("docs/a.md")], "2026-09-05T10:00:00+00:00", titles=["Still pending"]),
        ]
        for run in runs:
            self.store.store_analysis(run)
        ids = {}
        for item in self.client.get("/api/v1/candidates?state=pending").json()["data"]:
            ids[item["title"]] = item["id"]
            if item["title"] != "Still pending":
                self.assertEqual(self.post(item["id"], self.command(item["id"], "approve")).status_code, 200)
        return ids

    def test_graph_orders_approved_records_and_links_shared_files(self):
        ids = self.seed_graph()
        response = self.client.get("/api/v1/timeline/graph")
        self.assertEqual(response.status_code, 200)
        graph = response.json()["data"]
        titles = [item["title"] for item in graph["nodes"]]
        self.assertEqual(titles[:3], ["Graph decision 1", "Graph decision 2", "Graph decision 3"])
        self.assertEqual(set(titles[3:5]), {"Graph decision 5a", "Graph decision 5b"})
        self.assertEqual(titles[5], "Graph decision 4")
        self.assertNotIn("Still pending", titles)
        undated = graph["nodes"][5]
        self.assertIsNone(undated["source_time"])
        self.assertEqual(undated["time_basis"], "unknown")
        self.assertTrue(all(item["reviewed_at"] for item in graph["nodes"]))
        third = graph["nodes"][2]
        self.assertEqual(third["files"], ["README.md", "docs/spec.md", "src/new.py", "src/old.py", "src/x.py"])
        self.assertEqual(graph["nodes"][0]["files"], ["README.md", "docs/a.md", "src/x.py"])

        self.assertEqual(graph["common_files"], [{"path": "README.md", "decision_count": 6}])
        self.assertEqual(graph["common_file_rule"]["threshold"], 5)
        links = {frozenset((link["source"], link["target"])): link for link in graph["links"]}
        expected = {
            frozenset((ids["Graph decision 1"], ids["Graph decision 2"])): (["docs/a.md"], False),
            frozenset((ids["Graph decision 1"], ids["Graph decision 3"])): (["src/x.py"], False),
            frozenset((ids["Graph decision 3"], ids["Graph decision 4"])): (["src/old.py"], False),
            frozenset((ids["Graph decision 5a"], ids["Graph decision 5b"])): (["docs/b.md"], True),
        }
        self.assertEqual({pair: (link["shared_files"], link["same_change_set"]) for pair, link in links.items()}, expected)
        self.assertEqual((graph["approved_total"], graph["truncated"]), (6, False))
        self.assertIn("not a verified decision date", graph["time_notice"])
        self.assertIn("does not show", graph["link_notice"])

    def test_graph_limit_truncates_and_rejects_out_of_range(self):
        self.seed_graph()
        graph = self.client.get("/api/v1/timeline/graph?limit=2").json()["data"]
        self.assertEqual([item["title"] for item in graph["nodes"]], ["Graph decision 1", "Graph decision 2"])
        self.assertEqual((graph["approved_total"], graph["truncated"], graph["limit"]), (6, True, 2))
        self.assertEqual(graph["common_files"], [])
        self.assertEqual([link["shared_files"] for link in graph["links"]], [["README.md", "docs/a.md"]])
        for limit in (0, 201):
            self.assertEqual(self.client.get(f"/api/v1/timeline/graph?limit={limit}").status_code, 400)

    def test_small_or_empty_history_has_no_common_files(self):
        self.assertEqual(timeline_graph(self.store)["nodes"], [])
        self.store.store_analysis(graph_run(1, [diff("README.md")], "2026-09-01T10:00:00+00:00"))
        self.store.store_analysis(graph_run(2, [diff("README.md")], None))
        for item in self.client.get("/api/v1/candidates?state=pending").json()["data"]:
            self.post(item["id"], self.command(item["id"], "approve"))
        graph = timeline_graph(self.store)
        self.assertEqual(graph["common_files"], [])
        self.assertEqual([link["shared_files"] for link in graph["links"]], [["README.md"]])
        self.assertEqual([item["time_basis"] for item in graph["nodes"]], ["earliest_linked_commit", "unknown"])


if __name__ == "__main__":
    unittest.main()
