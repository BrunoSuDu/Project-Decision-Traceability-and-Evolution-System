"""Acceptance checks for the imported Git extractor, using disposable repositories."""

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "pipeline" / "extract_commits.py"
SPEC = importlib.util.spec_from_file_location("extract_commits", SCRIPT)
extractor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(extractor)


@unittest.skipUnless(shutil.which("git"), "git is required")
class ExtractorAcceptance(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="iacd-extractor-check-")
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
        if self.base.parent != temporary_root or not self.base.name.startswith("iacd-extractor-check-"):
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
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def extract(self, max_lines=200):
        return extractor.extract(self.repo, "main", max_lines, extractor.DEFAULT_SKIP_DIFF)

    def test_root_and_later_change_preserve_source_metadata(self):
        self.write("notes.md", "Original choice\n")
        first = self.commit("docs: record initial choice")
        self.write("notes.md", "Revised choice\n")
        second = self.commit("docs: revise choice\n\nReason documented in source.")
        commits = self.extract()
        self.assertEqual([c["sha"] for c in commits], [first, second])
        self.assertTrue(commits[0]["is_root"])
        self.assertEqual(commits[0]["parents"], [])
        self.assertEqual(commits[1]["parents"], [first])
        self.assertIn("Reason documented in source.", commits[1]["message"])
        self.assertEqual(commits[1]["files"][0]["status"], "modified")
        self.assertIn("-Original choice", commits[1]["files"][0]["diff"])
        self.assertIn("+Revised choice", commits[1]["files"][0]["diff"])

    def test_rename_retains_old_and_new_paths(self):
        self.write("old.md", "Unchanged content\n")
        self.commit("docs: add original file")
        (self.repo / "old.md").rename(self.repo / "new.md")
        self.commit("docs: rename file")
        change = self.extract()[-1]["files"][0]
        self.assertEqual(change["status"], "renamed")
        self.assertEqual(change["old_path"], "old.md")
        self.assertEqual(change["path"], "new.md")

    def test_unicode_path_is_not_replaced_by_git_quoted_notation(self):
        name = "notes/技术 选择.md"
        self.write(name, "Evidence for a choice\n")
        self.commit("docs: add decision evidence")
        change = self.extract()[0]["files"][0]
        self.assertEqual(change["path"], name)
        self.assertIn("+Evidence for a choice", change["diff"])

    def test_binary_content_is_identified_without_text_diff(self):
        (self.repo / "artifact.bin").write_bytes(b"\x00\x01\x02\xff")
        self.commit("chore: add binary fixture")
        change = self.extract()[0]["files"][0]
        self.assertTrue(change["binary"])
        self.assertIsNone(change["diff"])

    def test_truncation_and_skipped_diff_are_explicit(self):
        self.write("notes.md", "".join("Line %d\n" % i for i in range(20)))
        self.write("package-lock.json", '{"lockfileVersion": 3}\n')
        self.commit("docs: add extraction fixtures")
        changes = {f["path"]: f for f in self.extract(max_lines=4)[0]["files"]}
        self.assertTrue(changes["notes.md"]["truncated"])
        self.assertEqual(changes["notes.md"]["additions"], 20)
        self.assertIn("more lines truncated", changes["notes.md"]["diff"])
        self.assertTrue(changes["package-lock.json"]["diff_skipped"])
        self.assertIsNone(changes["package-lock.json"]["diff"])

    def test_add_then_delete_is_reported_as_a_file_lifecycle(self):
        self.write("temporary.md", "Temporary design\n")
        added = self.commit("docs: add design")
        (self.repo / "temporary.md").unlink()
        deleted = self.commit("docs: remove design")
        events = extractor.file_lifecycles(self.extract())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["path"], "temporary.md")
        self.assertEqual(events[0]["added_in"]["sha"], added[:7])
        self.assertEqual(events[0]["deleted_in"]["sha"], deleted[:7])
        self.assertNotIn("reason", events[0])

    def test_cli_exports_json_outside_the_source_repository(self):
        self.write("README.md", "Demonstration history\n")
        sha = self.commit("docs: add fixture")
        output = self.base / "commits.json"
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(self.repo), "--branch", "main",
             "--output", str(output)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["branch"], "main")
        self.assertEqual(data["commit_count"], 1)
        self.assertEqual(data["commits"][0]["sha"], sha)
        self.assertEqual(self.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
