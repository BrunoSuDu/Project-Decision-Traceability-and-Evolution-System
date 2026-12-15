"""Tests for explicitly selected versioned document import (FR-01 / AC-01)."""

import copy
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from unittest import mock

from sqlalchemy import func, select

from review_app.contracts import AnalysisInput, ReviewInput
from review_app.database import AnalysisRun, Candidate, make_engine
from review_app.integrations import RetryInput, SyncInput
from review_app.projections import timeline_graph
from review_app.storage import Store
from task_runtime import pipeline_bridge as bridge
from task_runtime.config import RuntimeConfig
from task_runtime.logging_setup import clear_log_context, configure_logging
from task_runtime.pipeline_bridge import ScriptedDemoProvider
from task_runtime.schema import Task, TaskUnit, initialize_runtime
from task_runtime.service import RuntimeTaskService
from task_runtime.worker import Worker
from tests.db_support import database_url

if str(bridge.PIPELINE) not in sys.path:
    sys.path.insert(0, str(bridge.PIPELINE))
import analyze_units  # noqa: E402
import build_units  # noqa: E402
import extract_commits  # noqa: E402
import extract_documents  # noqa: E402


class _GitFixtureMixin:
    def init_repo(self, path):
        path.mkdir(parents=True, exist_ok=True)
        self.repo = path
        self.git("init", "-b", "main")

    def git(self, *args, binary=False):
        result = subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=IACD Test Fixture",
             "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
            check=True,
            capture_output=True,
            text=not binary,
        )
        return result.stdout if binary else result.stdout.strip()

    def write_and_commit(self, rel_path, content, message):
        target = self.repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            with target.open("wb") as handle:
                handle.write(content.encode("utf-8"))
        self.git("add", "--", rel_path)
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")


class DocumentConfigTests(unittest.TestCase):
    BASE = {"DATABASE_URL": "sqlite://", "SOURCE_REPO_PATH": "/repo"}

    def test_empty_default_omits_documents_and_keeps_config_digest(self):
        with mock.patch.dict(os.environ, self.BASE, clear=True):
            default = RuntimeConfig.from_env()
        with mock.patch.dict(os.environ, {**self.BASE, "SOURCE_DOCUMENTS": " ,  , "}, clear=True):
            blanks = RuntimeConfig.from_env()
        self.assertEqual(default.documents, ())
        self.assertEqual(blanks.documents, ())
        self.assertNotIn("documents", default.requested())
        self.assertEqual(default.config_digest, blanks.config_digest)

    def test_order_does_not_change_config_digest(self):
        env_a = {**self.BASE, "SOURCE_DOCUMENTS": "docs/b.md, docs/a.md"}
        env_b = {**self.BASE, "SOURCE_DOCUMENTS": " docs/a.md , , docs/b.md "}
        with mock.patch.dict(os.environ, env_a, clear=True):
            cfg_a = RuntimeConfig.from_env()
        with mock.patch.dict(os.environ, env_b, clear=True):
            cfg_b = RuntimeConfig.from_env()
        self.assertEqual(cfg_a.documents, ("docs/a.md", "docs/b.md"))
        self.assertEqual(cfg_a.documents, cfg_b.documents)
        self.assertEqual(cfg_a.requested()["documents"], ["docs/a.md", "docs/b.md"])
        self.assertEqual(cfg_a.config_digest, cfg_b.config_digest)
        with mock.patch.dict(os.environ, self.BASE, clear=True):
            empty = RuntimeConfig.from_env()
        self.assertNotEqual(cfg_a.config_digest, empty.config_digest)

    def test_invalid_document_paths_are_rejected(self):
        invalid_cases = [
            "/etc/passwd",
            "/docs/a.md",
            "C:/docs/a.md",
            "D:docs/a.md",
            "docs\\a.md",
            ":(glob)docs/*.md",
            ":docs/a.md",
            "../a.md",
            "docs/../a.md",
            "docs/..",
            "./docs/a.md",
            "docs//a.md",
            "docs/",
            "docs/*.md",
            "docs/a?.md",
            "docs/[a-z].md",
            "docs/a.md, docs/a.md",
            ",".join(f"docs/doc-{i:02d}.md" for i in range(21)),
        ]
        for value in invalid_cases:
            with self.subTest(SOURCE_DOCUMENTS=value):
                with mock.patch.dict(os.environ, {**self.BASE, "SOURCE_DOCUMENTS": value}, clear=True):
                    with self.assertRaises(RuntimeError):
                        RuntimeConfig.from_env()

        # Exactly 20 distinct paths is allowed.
        twenty = ",".join(f"docs/doc-{i:02d}.md" for i in range(20))
        with mock.patch.dict(os.environ, {**self.BASE, "SOURCE_DOCUMENTS": twenty}, clear=True):
            cfg = RuntimeConfig.from_env()
        self.assertEqual(len(cfg.documents), 20)

        # Direct construction with a string instead of sequence is rejected.
        with self.assertRaises(RuntimeError):
            RuntimeConfig(database_url="sqlite://", config_reference="x", repo_path="/repo",
                          repo_id="r", branch="main", documents="docs/a.md")


class DocumentSplittingTests(unittest.TestCase):
    def assert_contiguous_exact(self, text, chunks):
        self.assertEqual("".join(c["content"] for c in chunks), text)
        expected_lines = len(extract_documents.split_lines(text))
        self.assertEqual(chunks[0]["lines"][0], 1)
        self.assertEqual(chunks[-1]["lines"][1], expected_lines)
        for index, chunk in enumerate(chunks):
            self.assertIsInstance(chunk["lines"], list)
            start, end = chunk["lines"]
            self.assertLessEqual(start, end)
            self.assertEqual(len(extract_documents.split_lines(chunk["content"])), end - start + 1)
            self.assertTrue(chunk["content"].strip(), "Blank-only chunks must be merged into adjacent chunks")
            if index > 0:
                self.assertEqual(start, chunks[index - 1]["lines"][1] + 1)

    def test_headings_merging_oversized_sections_and_code_blocks(self):
        long_line = "X" * 1500
        body_a = "\n".join(f"Context line {i} explaining the architecture." for i in range(20))
        text = (
            "# Main Title\n"
            "\n"
            "Short intro.\n"
            "\n"
            "## Code Example\n"
            "```python\n"
            "# not a markdown heading inside backtick fence\n"
            "x = 1\n"
            "```\n"
            "~~~bash\n"
            "## not a heading inside tilde fence\n"
            "echo ok\n"
            "~~~\n"
            "\n"
            "## Large Section\n"
            f"{body_a}\n"
            f"{long_line}\n"
            "Final line after long line.\n"
            "\n"
            "\n"
        )
        chunks = extract_documents.split_document(text, max_chunk_chars=1200)
        self.assert_contiguous_exact(text, chunks)
        # No chunk should have the code-block comments as a heading.
        headings = [c["heading"] for c in chunks]
        self.assertNotIn("not a markdown heading inside backtick fence", headings)
        self.assertNotIn("not a heading inside tilde fence", headings)
        # Single oversized line is kept intact in one chunk.
        self.assertTrue(any(long_line in c["content"] for c in chunks))

    def test_chinese_content_and_crlf_line_endings(self):
        text = (
            "# 架构决策记录\r\n"
            "\r\n"
            "我们决定将 Web 服务与后台任务执行器分离。\r\n"
            "\r\n"
            "## 理由\r\n"
            "这样可以避免模型推理阻塞页面响应。\r\n"
            "```python\r\n"
            "# 代码块里的注释不是标题\r\n"
            "value = '中文测试'\r\n"
            "```\r\n"
            "## 后续计划\r\n"
            + ("这是一段较长的中文说明，用于验证按行边界切分时不会丢失任何字符。\r\n" * 40)
        )
        chunks = extract_documents.split_document(text, max_chunk_chars=1200)
        self.assert_contiguous_exact(text, chunks)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            if chunk["heading"] is not None:
                self.assertNotIn("\r", chunk["heading"])
                self.assertNotIn("\n", chunk["heading"])
        self.assertEqual(chunks[0]["heading"], "架构决策记录")
        self.assertNotIn("代码块里的注释不是标题", [c["heading"] for c in chunks])

    def test_document_without_headings_has_null_heading(self):
        text = "Plain line one.\nPlain line two.\n"
        chunks = extract_documents.split_document(text)
        self.assert_contiguous_exact(text, chunks)
        self.assertEqual(len(chunks), 1)
        self.assertIsNone(chunks[0]["heading"])


@unittest.skipUnless(shutil.which("git"), "git is required")
class DocumentExtractionAndIdentityTests(_GitFixtureMixin, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="iacd-docs-ext-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.init_repo(self.tmp / "repo")

    def test_reads_frozen_revision_handles_all_five_reasons_and_leaves_repo_unchanged(self):
        rev1 = self.write_and_commit(
            "docs/adr.md",
            "# ADR-0001\n\nWe chose SQLite for local tests because it requires no daemon.\n",
            "docs: add adr v1",
        )
        # Add files for all unimportable reasons plus an executable text file and an exact 60,000-char file.
        self.write_and_commit("docs/empty.md", "", "docs: add empty file")
        self.write_and_commit("docs/spaces.md", "   \r\n\t\n", "docs: add whitespace-only file")
        self.write_and_commit("docs/binary_nul.md", b"hello\x00world", "docs: add nul file")
        self.write_and_commit("docs/bad_utf8.md", b"hello\xffworld", "docs: add non-utf8 file")
        self.write_and_commit("docs/exact_60k.md", "a" * 60000, "docs: add 60k file")
        self.write_and_commit("docs/too_large.md", "a" * 60001, "docs: add 60001 file")

        # Add a Git symlink entry (mode 120000) directly in the index so no Windows symlink privilege is required.
        blob_sha = subprocess.run(
            ["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"],
            input=b"adr.md", check=True, capture_output=True,
        ).stdout.decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"120000,{blob_sha},docs/link.md")
        self.git("commit", "-m", "docs: add symlink")

        # Update docs/adr.md in a later commit, and also write uncommitted working-tree edits.
        rev2 = self.write_and_commit(
            "docs/adr.md",
            "# ADR-0001\n\nWe later switched to PostgreSQL in production.\n",
            "docs: update adr v2",
        )
        (self.repo / "docs/adr.md").write_text("# UNCOMMITTED EDIT\nShould never be read.\n", encoding="utf-8")

        before = (self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.git("count-objects", "-v"))

        # Reading at rev1 must see v1 content and rev1 revision (not rev2, not working tree).
        at_rev1 = extract_documents.extract_documents(self.repo, rev1, ["docs/adr.md"])
        self.assertEqual(len(at_rev1["imported"]), 1)
        self.assertEqual(at_rev1["imported"][0]["revision"], rev1)
        self.assertIn("SQLite", at_rev1["imported"][0]["chunks"][0]["content"])
        self.assertNotIn("UNCOMMITTED", at_rev1["imported"][0]["chunks"][0]["content"])

        # Reading at rev2 must see v2 content (not working tree) and classify all five unimportable reasons.
        at_rev2 = extract_documents.extract_documents(
            self.repo,
            rev2,
            [
                "docs",
                "docs/adr.md",
                "docs/bad_utf8.md",
                "docs/binary_nul.md",
                "docs/empty.md",
                "docs/exact_60k.md",
                "docs/link.md",
                "docs/missing.md",
                "docs/spaces.md",
                "docs/too_large.md",
            ],
        )
        imported_paths = {d["path"]: d for d in at_rev2["imported"]}
        self.assertEqual(set(imported_paths), {"docs/adr.md", "docs/exact_60k.md"})
        self.assertEqual(imported_paths["docs/adr.md"]["revision"], rev2)
        self.assertIn("PostgreSQL", imported_paths["docs/adr.md"]["chunks"][0]["content"])

        reasons = {item["path"]: item["reason"] for item in at_rev2["not_imported"]}
        self.assertEqual(reasons, {
            "docs": "not_a_regular_file",
            "docs/link.md": "not_a_regular_file",
            "docs/missing.md": "not_found",
            "docs/empty.md": "empty",
            "docs/spaces.md": "empty",
            "docs/binary_nul.md": "not_text",
            "docs/bad_utf8.md": "not_text",
            "docs/too_large.md": "too_large",
        })

        after = (self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.git("count-objects", "-v"))
        self.assertEqual(before, after)

        # Invalid revision causes GitError -> bridge wraps as SourceError.
        with self.assertRaises(extract_documents.GitError):
            extract_documents.extract_documents(self.repo, "0" * 40, ["docs/adr.md"])

    def test_identity_stability_across_document_and_commit_changes(self):
        self.write_and_commit("docs/adr1.md", "# ADR 1\n\nWe chose FastAPI.\n", "docs: add adr1")
        head1 = self.write_and_commit("docs/adr2.md", "# ADR 2\n\nWe chose Postgres.\n", "docs: add adr2")
        provider = bridge.ScriptedDemoProvider()

        cfg_no_docs = RuntimeConfig(database_url="sqlite://", config_reference="id-test",
                                    repo_path=str(self.repo), repo_id="fixture", branch="main")
        cfg_one_doc = replace(cfg_no_docs, documents=("docs/adr1.md",))
        cfg_two_docs = replace(cfg_no_docs, documents=("docs/adr1.md", "docs/adr2.md"))

        plan_no = bridge.build_plan(cfg_no_docs, head1)
        plan_one = bridge.build_plan(cfg_one_doc, head1)
        plan_two = bridge.build_plan(cfg_two_docs, head1)

        self.assertNotIn("documents", plan_no)
        self.assertEqual(plan_two["documents"], {"selected": ["docs/adr1.md", "docs/adr2.md"], "not_imported": []})

        # JSON round-trip preserves exact structure and types.
        self.assertEqual(json.loads(json.dumps(plan_two)), plan_two)

        # Commit unit keys are completely unaffected by enabling documents.
        commit_keys_no = [bridge.unit_keys(provider, plan_no, u)["analysis_key"] for u in plan_no["units"]]
        commit_keys_two = [bridge.unit_keys(provider, plan_two, u)["analysis_key"] for u in plan_two["units"][:2]]
        self.assertEqual(commit_keys_no, commit_keys_two)

        # Document units come after commit units and have distinct IDs from the same-commit commit unit.
        doc1_unit_one = plan_one["units"][2]
        doc1_unit_two, doc2_unit_two = plan_two["units"][2], plan_two["units"][3]
        self.assertEqual(doc1_unit_two["grouping"], {"name": "selected-document", "version": "1"})
        all_ids = [u["change_set"]["id"] for u in plan_two["units"]]
        self.assertEqual(len(all_ids), len(set(all_ids)))

        # Adding a second document does not change the first document's analysis key.
        key_doc1_one = bridge.unit_keys(provider, plan_one, doc1_unit_one)["analysis_key"]
        key_doc1_two = bridge.unit_keys(provider, plan_two, doc1_unit_two)["analysis_key"]
        key_doc2_two = bridge.unit_keys(provider, plan_two, doc2_unit_two)["analysis_key"]
        self.assertEqual(key_doc1_one, key_doc1_two)

        # An unrelated new commit does not change either document's unit ID or analysis key.
        head2 = self.write_and_commit("app.py", "print('unrelated')\n", "feat: unrelated app change")
        plan_after_unrelated = bridge.build_plan(cfg_two_docs, head2)
        doc1_after = plan_after_unrelated["units"][3]
        doc2_after = plan_after_unrelated["units"][4]
        self.assertEqual(doc1_after["change_set"]["id"], doc1_unit_two["change_set"]["id"])
        self.assertEqual(doc2_after["change_set"]["id"], doc2_unit_two["change_set"]["id"])
        self.assertEqual(bridge.unit_keys(provider, plan_after_unrelated, doc1_after)["analysis_key"], key_doc1_two)
        self.assertEqual(bridge.unit_keys(provider, plan_after_unrelated, doc2_after)["analysis_key"], key_doc2_two)

        # Modifying adr1 changes ONLY adr1's unit ID and analysis key; adr2 stays identical.
        head3 = self.write_and_commit("docs/adr1.md", "# ADR 1\n\nWe chose FastAPI and Uvicorn.\n", "docs: update adr1")
        plan_after_edit = bridge.build_plan(cfg_two_docs, head3)
        doc1_edited = plan_after_edit["units"][4]
        doc2_same = plan_after_edit["units"][5]
        self.assertNotEqual(doc1_edited["change_set"]["id"], doc1_unit_two["change_set"]["id"])
        self.assertNotEqual(bridge.unit_keys(provider, plan_after_edit, doc1_edited)["analysis_key"], key_doc1_two)
        self.assertEqual(doc2_same["change_set"]["id"], doc2_unit_two["change_set"]["id"])
        self.assertEqual(bridge.unit_keys(provider, plan_after_edit, doc2_same)["analysis_key"], key_doc2_two)

        # Planned key equals analysed result key.
        outcome = analyze_units.analyse_unit(provider, plan_after_edit, doc1_edited)
        self.assertEqual(outcome["status"], "completed")
        self.assertEqual(
            outcome["analysis"]["analysis_key"],
            bridge.unit_keys(provider, plan_after_edit, doc1_edited)["analysis_key"],
        )

        # Changing synthetic changes document unit ID (avoids OF-34).
        cfg_real = replace(cfg_two_docs, provider="ollama")
        plan_real = bridge.build_plan(cfg_real, head3)
        self.assertNotEqual(plan_real["units"][4]["change_set"]["id"], doc1_edited["change_set"]["id"])


class DocumentAnalysisTests(unittest.TestCase):
    NOW = staticmethod(lambda: "2026-12-15T12:00:00+00:00")

    def make_doc_plan(self, content, path="docs/adr.md", max_chunk_chars=1200):
        sha = "a" * 40
        source_time = "2026-12-15T10:00:00+00:00"
        extraction = {
            "branch": "main",
            "head_revision": sha,
            "settings": {"max_diff_lines": 200},
            "commits": [{
                "index": 1, "sha": sha, "short_sha": sha[:7], "parents": [],
                "author": "Fixture", "date": source_time, "message": "docs: add adr",
                "is_root": True, "is_merge": False, "files": [],
            }],
        }
        docs = {
            "selected": [path],
            "splitter": extract_documents.describe_splitter(max_chunk_chars=max_chunk_chars),
            "imported": [{
                "path": path,
                "revision": sha,
                "source_time": source_time,
                "chunks": extract_documents.split_document(content, max_chunk_chars=max_chunk_chars),
            }],
            "not_imported": [],
        }
        plan = build_units.build_units(extraction, "fixture", synthetic=True, documents=docs)
        return plan, plan["units"][-1]

    def test_numbering_excludes_headings_tables_code_and_blanks(self):
        doc_text = (
            "# Decision Record\n"
            "\n"
            "## Alternatives\n"
            "| Option | Status |\n"
            "  | SQLite | Rejected for concurrency |\n"
            "\n"
            "## Decision\n"
            "We run one serial worker backed by PostgreSQL.\n"
            "This prevents concurrent updates to the same source repository.\n"
            "```python\n"
            "# code comment\n"
            "[1] fake numbered line inside code\n"
            "```\n"
            "Short note.\n"
        )
        plan, unit = self.make_doc_plan(doc_text)
        seen_prompts = []
        seen_schemas = []

        class InspectProvider(analyze_units.FakeProvider):
            def generate(self, step, prompt, schema):
                seen_prompts.append((step, prompt))
                seen_schemas.append(schema)
                return super().generate(step, prompt, schema)

        def answer(step, prompt):
            return json.dumps({"candidates": [{
                "title": "Single serial worker on PostgreSQL",
                "description": "Use one serial worker backed by PostgreSQL.",
                "decision_lines": [8],
                "reason_lines": [9],
            }]})

        provider = InspectProvider(answer)
        result = analyze_units.analyse_unit(provider, plan, unit, now=self.NOW)
        self.assertEqual(result["status"], "completed", result.get("error"))
        self.assertEqual(seen_prompts[0][0], "document_part")
        prompt = seen_prompts[0][1]
        # Selectable lines are ONLY 8, 9, 14.
        allowed = seen_schemas[0]["properties"]["candidates"]["items"]["properties"]["decision_lines"]["items"]["enum"]
        self.assertEqual(allowed, [8, 9, 14])
        self.assertIn("[8] We run one serial worker backed by PostgreSQL.", prompt)
        self.assertIn("[9] This prevents concurrent updates to the same source repository.", prompt)
        self.assertIn("[14] Short note.", prompt)
        # Non-selectable lines appear as context without [N] prefix.
        self.assertNotIn("[1] # Decision Record", prompt)
        self.assertNotIn("[4] | Option", prompt)
        self.assertNotIn("[5]   | SQLite", prompt)
        self.assertNotIn("[11] # code comment", prompt)
        self.assertIn("| Option | Status |", prompt)
        self.assertIn("# code comment", prompt)

        # Reason is verbatim source line text and passes B's AnalysisInput validation.
        analysis = result["analysis"]
        AnalysisInput.model_validate(analysis)
        candidate = analysis["candidates"][0]
        self.assertEqual(candidate["reason"]["status"], "documented")
        self.assertEqual(candidate["reason"]["text"], "This prevents concurrent updates to the same source repository.")
        self.assertEqual(analysis["analysis_config"]["prompt_version"], "a-document-prompts-v1")
        self.assertEqual(analysis["analysis_config"]["analyser_version"], "a-document-analyser-0.1")

        # ScriptedDemoProvider picks first selectable line (8), NOT [1] inside the code fence.
        demo_result = analyze_units.analyse_unit(ScriptedDemoProvider(), plan, unit, now=self.NOW)
        self.assertEqual(demo_result["status"], "completed", demo_result.get("error"))
        self.assertEqual(len(demo_result["analysis"]["candidates"]), 1)
        self.assertIn("Synthetic", demo_result["analysis"]["candidates"][0]["title"])

    def test_unknown_reason_when_empty_or_too_short(self):
        doc_text = "# ADR\n\nWe chose PostgreSQL.\nBecause.\n"
        plan, unit = self.make_doc_plan(doc_text)
        for reason_lines in ([], [4]):  # line 4 ("Because.") is < MIN_QUOTE_CHARS (12)
            with self.subTest(reason_lines=reason_lines):
                provider = analyze_units.FakeProvider(lambda s, p: json.dumps({"candidates": [{
                    "title": "Use PostgreSQL",
                    "description": "Use PostgreSQL for storage.",
                    "decision_lines": [3],
                    "reason_lines": reason_lines,
                }]}))
                result = analyze_units.analyse_unit(provider, plan, unit, now=self.NOW)
                self.assertEqual(result["status"], "completed", result.get("error"))
                self.assertEqual(result["analysis"]["candidates"][0]["reason"], {
                    "status": "unknown", "text": None, "evidence_ids": [],
                })

    def test_invalid_line_numbers_fail_with_invalid_citation(self):
        doc_text = "# Heading\n\n| Col |\nWe chose X.\n```py\nx = 1\n```\n"
        plan, unit = self.make_doc_plan(doc_text)
        # Only line 4 is selectable.
        bad_payloads = [
            {"decision_lines": [1], "reason_lines": []},      # heading
            {"decision_lines": [2], "reason_lines": []},      # blank
            {"decision_lines": [3], "reason_lines": []},      # table
            {"decision_lines": [6], "reason_lines": []},      # code block
            {"decision_lines": [99], "reason_lines": []},     # out of range
            {"decision_lines": [], "reason_lines": []},       # empty
            {"decision_lines": [True], "reason_lines": []},   # bool
            {"decision_lines": [4], "reason_lines": [3]},     # invalid reason line
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                provider = analyze_units.FakeProvider(lambda s, p, pl=payload: json.dumps({"candidates": [{
                    "title": "Choice", "description": "Chose X.", **pl,
                }]}))
                result = analyze_units.analyse_unit(provider, plan, unit, now=self.NOW)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["error"]["code"], "invalid_citation")

    def test_duplicate_candidates_dropped_and_logged_and_zero_candidates_succeed(self):
        doc_text = (
            "# ADR\n\n"
            "We chose a PostgreSQL database for all persistent data.\n"
            "We separate the web service from the background worker.\n"
            "This keeps user HTTP requests responsive during long model calls.\n"
        )
        plan, unit = self.make_doc_plan(doc_text)
        dup_item = {
            "title": "Duplicate DB choice",
            "description": "Repeats line 3 only.",
            "decision_lines": [3],
            "reason_lines": [],
        }
        provider = analyze_units.FakeProvider(lambda s, p: json.dumps({"candidates": [
            {
                "title": "PostgreSQL storage",
                "description": "Use PostgreSQL for persistent data.",
                "decision_lines": [3, 4],
                "reason_lines": [5],
            },
            dup_item,
            {
                "title": "Worker separation detail",
                "description": "Adds a new line 5 alongside 4.",
                "decision_lines": [4, 5],
                "reason_lines": [],
            },
        ]}))
        result = analyze_units.analyse_unit(provider, plan, unit, now=self.NOW)
        self.assertEqual(result["status"], "completed", result.get("error"))
        candidates = result["analysis"]["candidates"]
        self.assertEqual([c["title"] for c in candidates], ["PostgreSQL storage", "Worker separation detail"])
        steps = json.loads(result["analysis"]["original_ai_output"])["steps"]
        self.assertEqual(steps[0]["dropped_candidates"], [dup_item])

        # Zero candidates is a valid completed result.
        zero_provider = analyze_units.FakeProvider(lambda s, p: json.dumps({"candidates": []}))
        zero = analyze_units.analyse_unit(zero_provider, plan, unit, now=self.NOW)
        self.assertEqual(zero["status"], "completed")
        self.assertEqual(zero["analysis"]["candidates"], [])

    def test_part_without_selectable_lines_skips_model_call(self):
        doc_text = "# Only Headings\n\n| A | B |\n```txt\ncode\n```\n"
        plan, unit = self.make_doc_plan(doc_text)
        provider = analyze_units.FakeProvider(lambda s, p: self.fail("Model should not be called"))
        result = analyze_units.analyse_unit(provider, plan, unit, now=self.NOW)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["analysis"]["candidates"], [])
        self.assertEqual(provider.calls, [])

    def test_multipart_document_calls_provider_per_part(self):
        # Create > 12,000 chars so the document spans 2 parts.
        part_text = "\n".join(f"Line {i:03d}: " + ("decision detail " * 5) for i in range(1, 200)) + "\n"
        plan, unit = self.make_doc_plan(part_text)
        provider = analyze_units.FakeProvider(lambda s, p: json.dumps({"candidates": []}))
        result = analyze_units.analyse_unit(provider, plan, unit, now=self.NOW)
        self.assertEqual(result["status"], "completed")
        self.assertGreaterEqual(len(provider.calls), 2)
        self.assertTrue(all(step == "document_part" for step, _ in provider.calls))

    def test_code_fence_spanning_chunk_boundary_stays_unselectable(self):
        doc_text = (
            "# Fence Test\n"
            "Before code decision.\n"
            "```python\n"
            + ("code_line = 'inside fenced block'\n" * 6)
            + "```\n"
            "After code decision.\n"
        )
        plan, unit = self.make_doc_plan(doc_text, max_chunk_chars=80)
        self.assertGreater(len(unit["change_set"]["evidence_ids"]), 1)
        seen_schemas = []

        class CaptureProvider(analyze_units.FakeProvider):
            def generate(self, step, prompt, schema):
                seen_schemas.append(schema)
                return super().generate(step, prompt, schema)

        provider = CaptureProvider(lambda s, p: json.dumps({"candidates": []}))
        result = analyze_units.analyse_unit(provider, plan, unit, now=self.NOW)
        self.assertEqual(result["status"], "completed")
        allowed = seen_schemas[0]["properties"]["candidates"]["items"]["properties"]["decision_lines"]["items"]["enum"]
        # Line 2 ("Before code decision.") and line 11 ("After code decision.") only; none of lines 3..10.
        self.assertEqual(allowed, [2, 11])


@unittest.skipUnless(shutil.which("git"), "git is required")
class DocumentRuntimeEndToEndTests(_GitFixtureMixin, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="iacd-docs-e2e-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.init_repo(self.tmp / "source")
        self.write_and_commit("README.md", "# Project\n", "docs: start project")
        self.write_and_commit(
            "docs/decisions/ADR-0001.md",
            "# ADR-0001\n\nWe separate the web service and worker.\n"
            "This keeps interactive pages responsive while models run.\n"
            "SECRET_DOC_BODY_TOKEN_9911 should never appear in logs.\n",
            "docs: add ADR-0001",
        )
        self.url = database_url(self, self.tmp)
        self.engine = make_engine(self.url)
        self.addCleanup(self.engine.dispose)
        self.assertEqual(initialize_runtime(self.engine), "created")
        self.config = RuntimeConfig(
            database_url=self.url,
            config_reference="doc-e2e",
            repo_path=str(self.repo),
            repo_id="fixture",
            branch="main",
            provider="scripted",
            idle_sleep=0,
            documents=("docs/decisions/ADR-0001.md", "docs/missing.md"),
        )
        self.service = RuntimeTaskService(self.engine, self.config)
        self.store = Store(self.engine)

    @contextmanager
    def capture_logs(self, log_format="json", log_level="INFO"):
        root = logging.getLogger()
        saved_handlers = list(root.handlers)
        saved_level = root.level
        stream = io.StringIO()
        try:
            clear_log_context()
            configure_logging(log_format=log_format, log_level=log_level, stream=stream)
            yield stream
        finally:
            clear_log_context()
            root.handlers[:] = saved_handlers
            root.setLevel(saved_level)

    def count(self, model, *where):
        with self.service.sessions() as session:
            return session.scalar(select(func.count()).select_from(model).where(*where))

    def test_end_to_end_sync_reuse_review_logs_coverage_and_timeline(self):
        calls = []

        class CountingDocProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                calls.append(step)
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, CountingDocProvider())
        task_id = self.service.sync(SyncInput(mutation_id="sync-1", configuration_reference="doc-e2e"))["task_id"]

        with self.capture_logs("json", "INFO") as stream:
            self.assertEqual(worker.run_once(), "Completed")
            self.assertEqual(worker.poll_once(), "unchanged")

        detail = self.service.detail(task_id)
        # 2 commits + 1 imported document (missing doc does not fail the task).
        self.assertEqual((detail["completed_units"], detail["required_units"]), (3, 3))
        self.assertEqual(self.count(AnalysisRun), 3)
        self.assertEqual(self.count(Candidate), 3)

        # Verify structured logs: document_imported + document_not_imported, no doc body leak.
        raw_log = stream.getvalue()
        self.assertNotIn("SECRET_DOC_BODY_TOKEN_9911", raw_log)
        entries = [json.loads(line) for line in raw_log.splitlines() if line.strip()]
        imported_ev = next(e for e in entries if e["event"] == "document_imported")
        self.assertEqual(imported_ev["document_path"], "docs/decisions/ADR-0001.md")
        self.assertEqual(imported_ev["chunk_count"], 1)
        self.assertEqual(imported_ev["task_id"], task_id)
        not_imp_ev = next(e for e in entries if e["event"] == "document_not_imported")
        self.assertEqual(not_imp_ev["level"], "WARNING")
        self.assertEqual(not_imp_ev["document_path"], "docs/missing.md")
        self.assertEqual(not_imp_ev["reason"], "not_found")
        self.assertEqual(not_imp_ev["task_id"], task_id)

        # Missing document notice appears in coverage().
        with self.store.read_snapshot() as session:
            cov = self.service.coverage(session)
        self.assertIn("1 selected document was not imported: docs/missing.md (not_found).", cov["notices"])

        # Find the document candidate, edit and approve it.
        doc_candidate = None
        for item in self.store.list_candidates()["items"]:
            full = self.store.candidate(item["id"])
            if any(ev["kind"] == "document" for ev in full["evidence"]):
                doc_candidate = full
                break
        self.assertIsNotNone(doc_candidate)
        doc_ev = doc_candidate["evidence"][0]
        self.assertEqual(doc_ev["locator"]["path"], "docs/decisions/ADR-0001.md")
        self.assertEqual(doc_ev["locator"]["lines"], [1, 5])

        content = copy.deepcopy(doc_candidate["current_content"])
        content["reason"].pop("status")
        content["title"] = "Approved human-edited document decision"
        self.store.review(
            doc_candidate["id"],
            ReviewInput(expected_version=1, mutation_id="rev-doc-1", action="approve", content=content),
            "fixture-reviewer",
            "Fixture reviewer",
        )

        # Timeline graph includes the document's path.
        graph = timeline_graph(self.store)
        self.assertEqual(len(graph["nodes"]), 1)
        self.assertEqual(graph["nodes"][0]["files"], ["docs/decisions/ADR-0001.md"])

        # Repeat sync: all 3 units reused, zero model calls, candidate count & approved edit unchanged.
        calls_before = len(calls)
        again_id = self.service.sync(SyncInput(mutation_id="sync-2", configuration_reference="doc-e2e"))["task_id"]
        with self.capture_logs("json", "INFO"):
            self.assertEqual(worker.run_once(), "Completed")
        self.assertEqual(len(calls), calls_before)
        self.assertEqual(self.count(Candidate), 3)
        self.assertEqual(self.count(TaskUnit, TaskUnit.task_id == again_id, TaskUnit.reused.is_(True)), 3)
        saved = self.store.candidate(doc_candidate["id"])
        self.assertEqual(saved["review_state"], "approved")
        self.assertEqual(saved["current_content"]["title"], "Approved human-edited document decision")

        # Unrelated commit: poll queues task, reuses the document unit without calling document_part.
        self.write_and_commit("notes.txt", "unrelated note\n", "chore: unrelated note")
        self.assertEqual(worker.poll_once(), "queued")
        calls_before_unrelated = list(calls)
        with self.capture_logs("json", "INFO"):
            self.assertEqual(worker.run_once(), "Completed")
        new_steps = calls[len(calls_before_unrelated):]
        self.assertNotIn("document_part", new_steps)

        # Adding another selected document triggers poll_once() via config_digest change
        # and analyses ONLY the new document while reusing all commits and ADR-0001.
        self.write_and_commit("docs/decisions/ADR-0002.md", "# ADR-0002\n\nWe chose PostgreSQL.\n", "docs: add ADR-0002")
        with self.capture_logs("json", "INFO"):
            self.assertEqual(worker.poll_once(), "queued")
            self.assertEqual(worker.run_once(), "Completed")
        expanded_cfg = replace(self.config, documents=("docs/decisions/ADR-0001.md", "docs/decisions/ADR-0002.md"))
        expanded_worker = Worker(self.engine, expanded_cfg, CountingDocProvider())
        calls_before_expand = list(calls)
        with self.capture_logs("json", "INFO"):
            self.assertEqual(expanded_worker.poll_once(), "queued")
            self.assertEqual(expanded_worker.run_once(), "Completed")
        expand_steps = calls[len(calls_before_expand):]
        self.assertEqual(expand_steps, ["document_part"])

    def test_retry_after_failure_uses_frozen_document_plan(self):
        fail_doc = True

        class FailDocOnceProvider(ScriptedDemoProvider):
            def generate(self, step, prompt, schema):
                if step == "document_part" and fail_doc:
                    return "not valid json", None
                return super().generate(step, prompt, schema)

        worker = Worker(self.engine, self.config, FailDocOnceProvider())
        task_id = self.service.sync(SyncInput(mutation_id="retry-sync", configuration_reference="doc-e2e"))["task_id"]
        with self.capture_logs("json", "WARNING"):
            self.assertEqual(worker.run_once(), "Failed")
        failed = self.service.detail(task_id)
        self.assertEqual(failed["completed_units"], 2)  # 2 commits done, document unit failed
        frozen_head = failed["target_revision"]

        # Modify the document in a brand-new commit BEFORE retrying.
        self.write_and_commit(
            "docs/decisions/ADR-0001.md",
            "# ADR-0001 MODIFIED AFTER PLAN FROZEN\n\nBrand new text after freeze.\n",
            "docs: modify ADR after freeze",
        )

        # Retry must use the frozen plan (old document revision & content), NOT re-read the repo.
        fail_doc = False
        self.service.retry(task_id, RetryInput(mutation_id="retry-1", expected_version=failed["version"]))
        self.assertEqual(worker.run_once(), "Completed")

        doc_candidate = next(
            self.store.candidate(item["id"])
            for item in self.store.list_candidates()["items"]
            if any(ev["kind"] == "document" for ev in self.store.candidate(item["id"])["evidence"])
        )
        self.assertEqual(doc_candidate["analysed_revision"], frozen_head)
        self.assertNotIn("MODIFIED AFTER PLAN FROZEN", doc_candidate["evidence"][0]["content"])
        self.assertIn("We separate the web service and worker.", doc_candidate["evidence"][0]["content"])

    def test_legacy_plan_without_documents_field_works_in_coverage(self):
        cfg_no_docs = replace(self.config, config_reference="legacy-no-docs", documents=())
        service = RuntimeTaskService(self.engine, cfg_no_docs)
        worker = Worker(self.engine, cfg_no_docs, ScriptedDemoProvider())
        service.sync(SyncInput(mutation_id="leg-1", configuration_reference="legacy-no-docs"))
        self.assertEqual(worker.run_once(), "Completed")
        with self.service.sessions() as session:
            task = session.scalar(select(Task).where(Task.config_reference == "legacy-no-docs"))
            self.assertNotIn("documents", task.plan)
        with self.store.read_snapshot() as session:
            cov = service.coverage(session)
        self.assertFalse(any("selected document" in n for n in cov["notices"]))

    def test_removing_failing_document_recovers_via_poll_and_reuses_completed_units(self):
        self.write_and_commit(
            "docs/decisions/ADR-bad.md",
            "# ADR-bad\n\nThis document always triggers malformed provider output.\n",
            "docs: add failing document",
        )
        both_cfg = replace(self.config, documents=("docs/decisions/ADR-0001.md", "docs/decisions/ADR-bad.md"))

        class FailBadDocProvider(ScriptedDemoProvider):
            def __init__(self):
                super().__init__()
                self.calls = []

            def generate(self, step, prompt, schema):
                self.calls.append(step)
                if step == "document_part" and "docs/decisions/ADR-bad.md" in prompt:
                    return "not valid json", None
                return super().generate(step, prompt, schema)

        provider = FailBadDocProvider()
        worker = Worker(self.engine, both_cfg, provider)
        with self.capture_logs("json", "WARNING"):
            self.assertEqual(worker.poll_once(), "queued")
            self.assertEqual(worker.run_once(), "Failed")
        # 3 commits + ADR-0001 succeeded (4 completed units), ADR-bad failed.
        self.assertEqual(self.count(AnalysisRun), 4)
        self.assertEqual(self.count(Candidate), 4)

        # New commit arrives while settings still include ADR-bad -> polling stays blocked.
        new_head = self.write_and_commit("extra.py", "VALUE = 42\n", "feat: new commit after document failure")
        self.assertEqual(worker.poll_once(), "retry_required")

        # Drop ADR-bad from SOURCE_DOCUMENTS under the same SOURCE_CONFIG_ID.
        recovered_cfg = replace(both_cfg, documents=("docs/decisions/ADR-0001.md",))
        recovered_provider = FailBadDocProvider()
        recovered_worker = Worker(self.engine, recovered_cfg, recovered_provider)
        recovered_service = RuntimeTaskService(self.engine, recovered_cfg)

        self.assertEqual(recovered_worker.poll_once(), "queued")
        self.assertEqual(recovered_worker.run_once(), "Completed")

        tasks = recovered_service.list(10, None)["items"]
        self.assertEqual(len(tasks), 2)
        newest, oldest = tasks[0], tasks[1]
        self.assertEqual(newest["state"], "Completed")
        self.assertEqual(newest["target_revision"], new_head)
        self.assertEqual((newest["completed_units"], newest["required_units"]), (5, 5))
        self.assertEqual(oldest["state"], "Failed")

        # Previously completed 4 units (3 earlier commits + ADR-0001) were reused; only the new commit ran.
        self.assertEqual(
            self.count(TaskUnit, TaskUnit.task_id == newest["id"], TaskUnit.reused.is_(True)),
            4,
        )
        self.assertEqual(
            self.count(TaskUnit, TaskUnit.task_id == newest["id"], TaskUnit.reused.is_(False)),
            1,
        )
        self.assertNotIn("document_part", recovered_provider.calls)
        self.assertEqual(self.count(AnalysisRun), 5)
        self.assertEqual(self.count(Candidate), 5)


if __name__ == "__main__":
    unittest.main()
