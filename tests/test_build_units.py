"""Acceptance checks for evidence and change-set building, using disposable repositories."""

import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


PIPELINE = Path(__file__).resolve().parents[1] / "pipeline"


def load(name):
    spec = importlib.util.spec_from_file_location(name, PIPELINE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


extractor = load("extract_commits")
units = load("build_units")

# Field sets of B's proposed EvidenceInput / ChangeSetInput (contract 0.1, origin/feat/b-review-flow 4d46893).
EVIDENCE_FIELDS = {"id", "repo_id", "branch", "kind", "revision", "locator", "content",
                   "availability", "limitation", "source_time", "synthetic"}
CHANGE_SET_FIELDS = {"id", "repo_id", "branch", "commits", "explicit_references",
                     "evidence_ids", "input_digest", "synthetic"}
ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


class ReferenceParsing(unittest.TestCase):
    def test_recognised_forms_are_normalised(self):
        parser = units.ReferenceParser(github_repo="Owner/Demo")
        message = ("fix: close #12 and GH-13\n\nSee owner/demo#14, other/lib#2 and "
                   "https://github.com/Other/Lib/pull/3")
        self.assertEqual(parser.references(message), ["#12", "#13", "#14", "other/lib#2", "other/lib#3"])

    def test_non_references_are_ignored(self):
        parser = units.ReferenceParser()
        self.assertEqual(parser.references("style: colour #fff, anchor page#top, id #12abc, &#38;"), [])


@unittest.skipUnless(shutil.which("git"), "git is required")
class UnitBuilding(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="iacd-units-check-")
        self.base = Path(self.temporary.name).resolve()
        self.addCleanup(self.cleanup_fixture)
        self.repo = self.base / "repository"
        self.repo.mkdir()
        self.hooks = self.base / "empty-hooks"
        self.hooks.mkdir()
        self.git("init", "-b", "main")

    def cleanup_fixture(self):
        # Verify the recursive cleanup target is our disposable fixture only.
        temporary_root = Path(tempfile.gettempdir()).resolve()
        if self.base.parent != temporary_root or not self.base.name.startswith("iacd-units-check-"):
            raise RuntimeError("Refusing cleanup outside the disposable fixture directory")
        self.temporary.cleanup()

    def git(self, *args):
        result = subprocess.run(
            ["git", "-c", "user.name=IACD Test Fixture",
             "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
             "-c", "core.hooksPath=" + str(self.hooks),
             "-C", str(self.repo), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def write(self, name, contents):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def export(self, max_lines=200):
        commits = extractor.extract(self.repo, "main", max_lines, extractor.DEFAULT_SKIP_DIFF)
        return extractor.export_document(self.repo, "main", commits, max_lines, extractor.DEFAULT_SKIP_DIFF)

    def build(self, **options):
        return units.build_units(self.export(options.pop("max_lines", 200)), "fixture", synthetic=True, **options)

    def members(self, output):
        return [[c["revision"] for c in u["change_set"]["commits"]] for u in output["units"]]

    def assert_matches_b_shapes(self, output):
        evidence = {e["id"]: e for e in output["evidence"]}
        self.assertEqual(len(evidence), len(output["evidence"]))
        for record in output["evidence"]:
            self.assertEqual(set(record), EVIDENCE_FIELDS)
            self.assertRegex(record["id"], ID_PATTERN)
            self.assertTrue(record["revision"])
            if record["availability"] in {"available", "truncated"}:
                self.assertIsNotNone(record["content"])
            if record["availability"] != "available":
                self.assertTrue(record["limitation"])
        seen = []
        for unit in output["units"]:
            change_set = unit["change_set"]
            self.assertEqual(set(change_set), CHANGE_SET_FIELDS)
            self.assertRegex(change_set["id"], ID_PATTERN)
            self.assertTrue(change_set["commits"])
            self.assertTrue(set(change_set["evidence_ids"]) <= set(evidence))
            seen.extend(c["revision"] for c in change_set["commits"])
        self.assertEqual(sorted(seen), sorted({e["revision"] for e in output["evidence"]}))
        self.assertEqual(len(seen), len(set(seen)))

    def test_shared_references_group_commits_and_unlinked_commits_stand_alone(self):
        a = self.commit("feat: add importer (#3)")
        b = self.commit("docs: unrelated note")
        c = self.commit("fix: importer path, refs #3 and #4")
        d = self.commit("test: cover #4")
        e = self.commit("chore: tidy")
        output = self.build()
        self.assert_matches_b_shapes(output)
        self.assertEqual(self.members(output), [[a, c, d], [b], [e]])
        self.assertEqual(output["units"][0]["change_set"]["explicit_references"], ["#3", "#4"])
        self.assertEqual(output["units"][0]["grouping"]["name"], "explicit-reference")
        self.assertEqual(output["units"][1]["change_set"]["explicit_references"], [])
        self.assertEqual(output["units"][1]["grouping"]["name"], "single-commit")

    def test_added_then_deleted_binary_stays_two_units_without_a_reason(self):
        # Mirrors the demonstration case: a model file is added, then removed by "corrected mistake".
        self.write("app/main.py", "print('app')\n")
        self.commit("initial commit")
        (self.repo / "app/data").mkdir(parents=True)
        (self.repo / "app/data/model.pkl").write_bytes(b"\x80\x04\x95\x00\xff")
        added = self.commit("adding the actual model")
        (self.repo / "app/data/model.pkl").unlink()
        removed = self.commit("corrected mistake")
        output = self.build()
        self.assert_matches_b_shapes(output)
        self.assertIn([added], self.members(output))
        self.assertIn([removed], self.members(output))
        binary = [e for e in output["evidence"] if e["locator"].get("path") == "app/data/model.pkl"]
        self.assertEqual([(e["revision"], e["locator"]["status"], e["availability"]) for e in binary],
                         [(added, "added", "binary"), (removed, "deleted", "binary")])
        self.assertTrue(all(e["content"] is None for e in binary))
        message = next(e for e in output["evidence"] if e["revision"] == removed and e["kind"] == "commit_message")
        self.assertEqual(message["content"], "corrected mistake")
        self.assertNotIn("reason", json.dumps(output["units"]))

    def test_truncated_and_skipped_diffs_are_marked_without_extractor_text(self):
        self.write("notes.md", "".join("Line %d\n" % i for i in range(20)))
        self.write("package-lock.json", '{"lockfileVersion": 3}\n')
        self.commit("docs: add fixtures")
        output = self.build(max_lines=4)
        self.assert_matches_b_shapes(output)
        records = {e["locator"].get("path"): e for e in output["evidence"]}
        notes = records["notes.md"]
        self.assertEqual(notes["availability"], "truncated")
        self.assertNotIn("more lines truncated", notes["content"])
        self.assertEqual(len(notes["content"].split("\n")), 4)
        self.assertIn("first 4 of 21 lines", notes["limitation"])
        self.assertEqual(records["package-lock.json"]["availability"], "skipped")
        self.assertIsNone(records["package-lock.json"]["content"])

    def test_locators_carry_revision_base_and_rename_paths(self):
        self.write("old.md", "Unchanged content\n")
        root = self.commit("docs: add file")
        (self.repo / "old.md").rename(self.repo / "new.md")
        renamed = self.commit("docs: rename file")
        output = self.build()
        diffs = [e for e in output["evidence"] if e["kind"] == "diff"]
        self.assertEqual(diffs[0]["locator"]["diff_base"], units.EMPTY_TREE)
        self.assertEqual(diffs[1]["locator"], {"commit": renamed, "diff_base": root, "path": "new.md",
                                               "status": "renamed", "old_path": "old.md"})

    def test_identity_is_deterministic_and_follows_captured_content(self):
        self.write("notes.md", "".join("Line %d\n" % i for i in range(20)))
        self.commit("docs: add notes")
        first, second = self.build(), self.build()
        self.assertEqual(first, second)
        shorter = self.build(max_lines=4)
        self.assertEqual(first["units"][0]["change_set"]["id"], shorter["units"][0]["change_set"]["id"])
        self.assertNotEqual(first["units"][0]["change_set"]["input_digest"],
                            shorter["units"][0]["change_set"]["input_digest"])

    def test_an_inserted_strategy_claims_commits_before_the_fallback(self):
        class SameTopicGrouping:
            # Stand-in for a later similarity-based strategy.
            name, version = "same-topic-test", "0"

            def group(self, commits):
                docs = [c for c in commits if c["message"].startswith("docs")]
                return ([docs] if docs else []), [c for c in commits if c not in docs]

            def describe(self):
                return {"name": self.name, "version": self.version}

        a = self.commit("docs: first")
        b = self.commit("feat: thing (#9)")
        c = self.commit("docs: second")
        d = self.commit("chore: other")
        parser = units.ReferenceParser()
        strategies = [units.ExplicitReferenceGrouping(parser), SameTopicGrouping(), units.SingleCommitGrouping()]
        output = self.build(parser=parser, strategies=strategies)
        self.assert_matches_b_shapes(output)
        self.assertEqual(self.members(output), [[a, c], [b], [d]])
        self.assertEqual([u["grouping"]["name"] for u in output["units"]],
                         ["same-topic-test", "explicit-reference", "single-commit"])
        self.assertEqual([s["name"] for s in output["grouping"]["strategies"]],
                         ["explicit-reference", "same-topic-test", "single-commit"])

    def test_strategies_must_partition_and_cover_every_commit(self):
        class Duplicating:
            name = "duplicating"

            def group(self, commits):
                return [commits, commits[:1]], []

        self.commit("one")
        self.commit("two")
        with self.assertRaises(ValueError):
            self.build(strategies=[Duplicating()])
        with self.assertRaises(ValueError):
            self.build(strategies=[units.ExplicitReferenceGrouping(units.ReferenceParser())])

    def test_cli_builds_units_outside_the_source_repository(self):
        self.write("README.md", "Demonstration history\n")
        self.commit("docs: add fixture, see owner/demo#5")
        commits_path, units_path = self.base / "commits.json", self.base / "units.json"
        for command in ([str(PIPELINE / "extract_commits.py"), str(self.repo), "--branch", "main",
                         "--output", str(commits_path)],
                        [str(PIPELINE / "build_units.py"), str(commits_path), "--repo-id", "fixture",
                         "--github-repo", "owner/demo", "--synthetic", "--output", str(units_path)]):
            result = subprocess.run([sys.executable, "-B", *command], capture_output=True,
                                    text=True, encoding="utf-8", errors="replace")
            self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(units_path.read_text(encoding="utf-8"))
        self.assert_matches_b_shapes(output)
        self.assertTrue(output["synthetic"])
        self.assertEqual(output["units"][0]["change_set"]["explicit_references"], ["#5"])
        self.assertNotIn(str(self.repo), units_path.read_text(encoding="utf-8"))
        self.assertEqual(self.git("status", "--porcelain"), "")


class CanonicalKeyCompatibility(unittest.TestCase):
    def test_input_digest_matches_b_baseline_vector(self):
        # Synthetic baseline vector copied from B's proposal
        # (docs/contracts/analysis-key-vectors.synthetic.json at 4d46893); not real evidence.
        change_set = {
            "id": "demo-change-set-01", "repo_id": "sample-project", "branch": "main",
            "commits": [{"revision": "1" * 40, "source_time": "2026-09-18T09:20:00+00:00"}],
            "explicit_references": [], "evidence_ids": ["demo-evidence-01"], "synthetic": True,
        }
        evidence = [{
            "id": "demo-evidence-01", "repo_id": "sample-project", "branch": "main", "kind": "diff",
            "revision": "1" * 40, "locator": {"path": "pipeline/import.py"},
            "content": ("- result = import_repository(source)\n- return result\n"
                        "+ task = queue_import(source)\n+ return {\"task_id\": task.id}\n"),
            "availability": "available", "limitation": None,
            "source_time": "2026-09-18T09:20:00+00:00", "synthetic": True,
        }]
        self.assertEqual(units.input_digest(change_set, evidence),
                         "0dfbefd31290dd3dbd6cd1509b327e2524a10826f42162735f58d1ce77125cf2")


if __name__ == "__main__":
    unittest.main()
