"""Tests for incremental commit extraction and planning heartbeats (W1; OF-36, OF-30)."""

import copy
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from sqlalchemy import select, update

from review_app.contracts import ReviewInput
from review_app.database import AnalysisRun, Candidate, make_engine
from review_app.integrations import SyncInput
from review_app.storage import Store
from task_runtime import pipeline_bridge as bridge
from task_runtime.config import RuntimeConfig
from task_runtime.logging_setup import clear_log_context, configure_logging
from task_runtime.pipeline_bridge import ScriptedDemoProvider
from task_runtime.schema import Task, initialize_runtime
from task_runtime.service import RuntimeTaskService
from task_runtime.worker import Worker
from tests.db_support import database_url

if str(bridge.PIPELINE) not in sys.path:
    sys.path.insert(0, str(bridge.PIPELINE))
import extract_commits  # noqa: E402


class CountingProvider(ScriptedDemoProvider):
    def __init__(self, fail_messages=()):
        super().__init__()
        self.fail_messages = set(fail_messages)
        self.group_calls = 0

    def generate(self, step, prompt, schema):
        if step == "group":
            self.group_calls += 1
            if any(m in prompt for m in self.fail_messages):
                return "not json", None
        return super().generate(step, prompt, schema)


@unittest.skipUnless(shutil.which("git"), "git is required")
class IncrementalPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="iacd-w1-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "source"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        self.commit_file("README.md", "# Project\n", "docs: start project (#3)")
        self.commit_file("app.py", "print('hello')\n", "feat: add entry point")
        self.commit_file("ci.yml", "steps: [test]\n", "ci: add pipeline")

        self.url = database_url(self, self.tmp)
        self.engine = make_engine(self.url)
        self.addCleanup(self.engine.dispose)
        self.assertEqual(initialize_runtime(self.engine), "created")
        self.config = RuntimeConfig(
            database_url=self.url,
            config_reference="w1-source",
            repo_path=str(self.repo),
            repo_id="w1-repo",
            branch="main",
            provider="scripted",
            idle_sleep=0,
        )
        self.service = RuntimeTaskService(self.engine, self.config)
        self.provider = CountingProvider()
        self.worker = Worker(self.engine, self.config, self.provider)
        self._mutation_seq = 0

    def git(self, *args, env=None):
        full_env = os.environ.copy()
        if env:
            full_env.update(env)
        result = subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=IACD Test Fixture",
             "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
             "-c", "core.autocrlf=false", *args],
            check=True, capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=full_env,
        )
        return result.stdout.strip()

    def write(self, rel_path, content):
        target = self.repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8", newline="\n")

    def commit_file(self, rel_path, content, message, date=None):
        self.write(rel_path, content)
        self.git("add", "--all")
        env = {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date} if date else None
        self.git("commit", "-m", message, env=env)
        return self.git("rev-parse", "HEAD")

    def next_mutation(self):
        self._mutation_seq += 1
        return f"m-{self._mutation_seq}"

    def sync_and_run(self, worker=None, service=None, config_reference=None):
        worker = worker or self.worker
        service = service or self.service
        ref = config_reference or service.config.config_reference
        action = service.sync(SyncInput(mutation_id=self.next_mutation(), configuration_reference=ref))
        self.assertEqual(action["outcome"], "queued", action)
        task_id = action["task_id"]
        read_shas = []
        original_extract = extract_commits.extract_commit

        def spy_extract(repo, sha, index, max_lines, skip_patterns):
            read_shas.append(sha)
            return original_extract(repo, sha, index, max_lines, skip_patterns)

        with self.capture_logs("json", "INFO") as stream:
            with mock.patch.object(extract_commits, "extract_commit", side_effect=spy_extract):
                state = worker.run_once()
        entries = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        with self.worker.sessions() as session:
            plan = session.scalar(select(Task.plan).where(Task.id == task_id))
        return task_id, state, plan, read_shas, entries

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

    def assert_matches_full_reread(self, plan, config=None, provider=None):
        config = config or self.config
        provider = provider or self.provider
        head = plan["head_revision"]
        full = bridge.build_plan(config, head, previous_plan=None)
        self.assertEqual(plan, full)
        inc_keys = [bridge.unit_keys(provider, plan, u)["analysis_key"] for u in plan["units"]]
        full_keys = [bridge.unit_keys(provider, full, u)["analysis_key"] for u in full["units"]]
        self.assertEqual(inc_keys, full_keys)

    def plan_frozen_entry(self, entries):
        return next(e for e in entries if e["event"] == "plan_frozen")

    # ---- 1 & 2: single new commit and manual sync without new commits ------------------
    def test_new_commit_reads_only_one_and_manual_sync_reads_zero(self):
        _, state1, plan1, reads1, entries1 = self.sync_and_run()
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(reads1), 3)
        frozen1 = self.plan_frozen_entry(entries1)
        self.assertEqual((frozen1["commits"], frozen1["commits_read"], frozen1["commits_reused"]), (3, 3, 0))
        self.assert_matches_full_reread(plan1)

        # Case 1: add one normal commit -> only 1 commit read.
        new_sha = self.commit_file("notes.md", "new note\n", "docs: add note")
        _, state2, plan2, reads2, entries2 = self.sync_and_run()
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [new_sha])
        frozen2 = self.plan_frozen_entry(entries2)
        self.assertEqual((frozen2["commits"], frozen2["commits_read"], frozen2["commits_reused"]), (4, 1, 3))
        self.assert_matches_full_reread(plan2)

        # Case 2: no new commit, manual Sync -> 0 commits read.
        _, state3, plan3, reads3, entries3 = self.sync_and_run()
        self.assertEqual(state3, "Completed")
        self.assertEqual(reads3, [])
        frozen3 = self.plan_frozen_entry(entries3)
        self.assertEqual((frozen3["commits"], frozen3["commits_read"], frozen3["commits_reused"]), (4, 0, 4))
        self.assert_matches_full_reread(plan3)

    # ---- 3: merging a side branch whose commits interleave with earlier history --------
    def test_merged_side_branch_interleaving_matches_full_reread(self):
        base = self.git("rev-parse", "HEAD~1")
        _, state1, _, reads1, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(reads1), 3)

        # Create a side branch with an older commit timestamp so rev-list interleaves it.
        self.git("checkout", "-b", "side", base)
        side_a = self.commit_file("side_a.py", "A = 1\n", "feat: side change A",
                                  date="2020-01-01T10:00:00+00:00")
        side_b = self.commit_file("side_b.py", "B = 2\n", "feat: side change B",
                                  date="2020-01-01T11:00:00+00:00")
        self.git("checkout", "main")
        self.git("merge", "--no-ff", "side", "-m", "merge: bring in side branch")
        merge_sha = self.git("rev-parse", "HEAD")

        _, state2, plan2, reads2, entries2 = self.sync_and_run()
        self.assertEqual(state2, "Completed")
        self.assertEqual(set(reads2), {side_a, side_b, merge_sha})
        self.assertEqual(len(reads2), 3)
        frozen2 = self.plan_frozen_entry(entries2)
        self.assertEqual((frozen2["commits"], frozen2["commits_read"], frozen2["commits_reused"]), (6, 3, 3))
        self.assert_matches_full_reread(plan2)

    # ---- 4: new commit references an earlier unit's #n -> merged into one unit ---------
    def test_new_commit_referencing_old_issue_merges_unit(self):
        _, state1, plan1, _, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(plan1["units"]), 3)

        new_sha = self.commit_file("follow.py", "X = 3\n", "fix: follow up on #3")
        _, state2, plan2, reads2, _ = self.sync_and_run()
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [new_sha])
        # The first commit ("docs: start project (#3)") and new_sha now share one unit.
        self.assertEqual(len(plan2["units"]), 3)
        merged = next(u for u in plan2["units"] if "#3" in u["change_set"]["explicit_references"])
        self.assertEqual(len(merged["change_set"]["commits"]), 2)
        self.assertIn(new_sha, [c["revision"] for c in merged["change_set"]["commits"]])
        self.assert_matches_full_reread(plan2)

    # ---- 5: rewritten history (amend) removes replaced commit from the new plan --------
    def test_amended_commit_drops_replaced_revision(self):
        old_head = self.git("rev-parse", "HEAD")
        _, state1, _, _, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")

        self.write("ci.yml", "steps: [test, lint]\n")
        self.git("add", "--all")
        self.git("commit", "--amend", "-m", "ci: add pipeline with lint")
        new_head = self.git("rev-parse", "HEAD")
        self.assertNotEqual(old_head, new_head)

        _, state2, plan2, reads2, entries2 = self.sync_and_run()
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [new_head])
        frozen2 = self.plan_frozen_entry(entries2)
        self.assertEqual((frozen2["commits"], frozen2["commits_read"], frozen2["commits_reused"]), (3, 1, 2))
        revisions_in_plan = {e["revision"] for e in plan2["evidence"]}
        self.assertNotIn(old_head, revisions_in_plan)
        self.assertIn(new_head, revisions_in_plan)
        self.assert_matches_full_reread(plan2)

    # ---- 6: root, empty, rename, binary, truncated, skipped, non-ASCII paths -----------
    def test_special_commit_and_file_kinds_match_full_reread(self):
        # Empty commit (no file changes).
        self.git("commit", "--allow-empty", "-m", "chore: empty marker commit")
        # Rename.
        (self.repo / "app.py").rename(self.repo / "main_app.py")
        self.git("add", "--all")
        self.git("commit", "-m", "refactor: rename entry point")
        # Binary file.
        self.commit_file("data/model.bin", b"\x00\x01\x02\xff\xfe", "chore: add binary file")
        # Truncated diff (exceeds max_diff_lines=5).
        self.commit_file("long.txt", "".join(f"line {i}\n" for i in range(30)), "docs: long file")
        # Skipped diff (*.lock / package-lock.json).
        self.commit_file("package-lock.json", '{"lockfileVersion": 3}\n', "chore: lockfile")
        # Non-ASCII path.
        self.commit_file("docs/技术 选择.md", "决策说明\n", "docs: unicode path")

        cfg = replace(self.config, max_diff_lines=5)
        svc = RuntimeTaskService(self.engine, cfg)
        wrk = Worker(self.engine, cfg, CountingProvider())
        _, state1, plan1, reads1, _ = self.sync_and_run(wrk, svc)
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(reads1), 9)
        self.assert_matches_full_reread(plan1, cfg)

        # Add one more commit so every special commit (including root) is reused.
        tail = self.commit_file("tail.txt", "ok\n", "chore: tail")
        _, state2, plan2, reads2, entries2 = self.sync_and_run(wrk, svc)
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [tail])
        frozen2 = self.plan_frozen_entry(entries2)
        self.assertEqual((frozen2["commits"], frozen2["commits_read"], frozen2["commits_reused"]), (10, 1, 9))
        self.assert_matches_full_reread(plan2, cfg)

    # ---- 7: changing max_diff_lines, repo_id, branch or synthetic forces full reread ---
    def test_incompatibility_changes_force_full_reread(self):
        _, state1, _, reads1, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(reads1), 3)

        # max_diff_lines changed.
        cfg_diff = replace(self.config, max_diff_lines=100)
        svc_diff = RuntimeTaskService(self.engine, cfg_diff)
        wrk_diff = Worker(self.engine, cfg_diff, CountingProvider())
        _, state_d, plan_d, reads_d, _ = self.sync_and_run(wrk_diff, svc_diff)
        self.assertEqual(state_d, "Completed")
        self.assertEqual(len(reads_d), 3)
        self.assert_matches_full_reread(plan_d, cfg_diff)

        # repo_id changed.
        cfg_repo = replace(self.config, config_reference="w1-repo-2", repo_id="other-repo")
        svc_repo = RuntimeTaskService(self.engine, cfg_repo)
        wrk_repo = Worker(self.engine, cfg_repo, CountingProvider())
        _, state_r, plan_r, reads_r, _ = self.sync_and_run(wrk_repo, svc_repo)
        self.assertEqual(state_r, "Completed")
        self.assertEqual(len(reads_r), 3)
        self.assert_matches_full_reread(plan_r, cfg_repo)

        # branch changed (create a second branch pointing to the exact same commit).
        self.git("branch", "release")
        cfg_branch = replace(self.config, config_reference="w1-branch-2", branch="release")
        svc_branch = RuntimeTaskService(self.engine, cfg_branch)
        wrk_branch = Worker(self.engine, cfg_branch, CountingProvider())
        _, state_b, plan_b, reads_b, _ = self.sync_and_run(wrk_branch, svc_branch)
        self.assertEqual(state_b, "Completed")
        self.assertEqual(len(reads_b), 3)
        self.assert_matches_full_reread(plan_b, cfg_branch)

        # synthetic changed (scripted -> ollama): freeze plan on a fresh task and verify 0 reused.
        cfg_real = replace(self.config, config_reference="w1-real", provider="ollama")
        svc_real = RuntimeTaskService(self.engine, cfg_real)
        wrk_real = Worker(self.engine, cfg_real, CountingProvider())
        queued = svc_real.sync(SyncInput(mutation_id=self.next_mutation(), configuration_reference="w1-real"))
        tid, fence, _number = wrk_real.claim()
        self.assertEqual(tid, queued["task_id"])
        reads_s = []
        orig = extract_commits.extract_commit
        with mock.patch.object(extract_commits, "extract_commit",
                               side_effect=lambda *a: (reads_s.append(a[1]), orig(*a))[1]):
            plan_s = wrk_real._freeze_plan(tid, fence)
        self.assertEqual(len(reads_s), 3)
        self.assert_matches_full_reread(plan_s, cfg_real, wrk_real.provider)

    # ---- 8: changing SOURCE_CONFIG_ID or num_ctx still reuses --------------------------
    def test_config_id_or_num_ctx_change_still_reuses(self):
        _, state1, _, reads1, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(reads1), 3)

        cfg_other_id = replace(self.config, config_reference="w1-renamed-id", num_ctx=16384)
        svc_other = RuntimeTaskService(self.engine, cfg_other_id)
        wrk_other = Worker(self.engine, cfg_other_id, CountingProvider())
        _, state2, plan2, reads2, entries2 = self.sync_and_run(wrk_other, svc_other)
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [])
        frozen2 = self.plan_frozen_entry(entries2)
        self.assertEqual((frozen2["commits"], frozen2["commits_read"], frozen2["commits_reused"]), (3, 0, 3))
        self.assert_matches_full_reread(plan2, cfg_other_id)

    # ---- 9: legacy plan without reuse_version reads once, then reuses ------------------
    def test_plan_without_reuse_version_reads_once_then_reuses(self):
        task1_id, state1, plan1, _, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")
        legacy_plan = copy.deepcopy(plan1)
        legacy_plan.pop("reuse_version")
        with self.worker.sessions.begin() as session:
            session.execute(update(Task).where(Task.id == task1_id).values(plan=legacy_plan))

        # Next task reads everything once and writes reuse_version.
        _, state2, plan2, reads2, _ = self.sync_and_run()
        self.assertEqual(state2, "Completed")
        self.assertEqual(len(reads2), 3)
        self.assertEqual(plan2["reuse_version"], bridge.PLAN_REUSE_VERSION)

        # Following task reuses all commits.
        _, state3, plan3, reads3, _ = self.sync_and_run()
        self.assertEqual(state3, "Completed")
        self.assertEqual(reads3, [])
        self.assert_matches_full_reread(plan3)

    # ---- 10: corrupted plan or corrupted commit evidence still succeeds ----------------
    def test_corrupted_previous_plan_falls_back_cleanly(self):
        task1_id, state1, plan1, _, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")

        # Case 10a: whole plan is malformed.
        with self.worker.sessions.begin() as session:
            session.execute(update(Task).where(Task.id == task1_id).values(plan={"broken": True}))
        task2_id, state2, plan2, reads2, entries2 = self.sync_and_run()
        self.assertEqual(state2, "Completed")
        self.assertEqual(len(reads2), 3)
        self.assertTrue(any(e["level"] == "WARNING" and e["event"] == "plan_reuse_skipped" for e in entries2))
        self.assert_matches_full_reread(plan2)

        # Case 10b: single commit's diff_base and content tampered -> only affected commits re-read.
        tampered = copy.deepcopy(plan2)
        bad_commits = set()
        for rec in tampered["evidence"]:
            if rec["kind"] == "commit_message" and len(bad_commits) == 0:
                rec["content"] = "tampered message"
                bad_commits.add(rec["revision"])
            elif rec["kind"] == "diff" and rec["revision"] not in bad_commits and len(bad_commits) == 1:
                rec["locator"]["diff_base"] = "0" * 40
                bad_commits.add(rec["revision"])
        self.assertEqual(len(bad_commits), 2)
        with self.worker.sessions.begin() as session:
            session.execute(update(Task).where(Task.id == task2_id).values(plan=tampered))

        _, state3, plan3, reads3, entries3 = self.sync_and_run()
        self.assertEqual(state3, "Completed")
        self.assertEqual(set(reads3), bad_commits)
        self.assertEqual(len(reads3), 2)
        self.assertTrue(any(e["level"] == "WARNING" and e["event"] == "plan_commit_reread" for e in entries3))
        self.assert_matches_full_reread(plan3)

    # ---- 11: failed previous task still has a reusable plan ----------------------------
    def test_failed_previous_task_plan_is_reusable(self):
        failing_worker = Worker(self.engine, self.config, CountingProvider(fail_messages={"feat: add entry point"}))
        _, state1, _, reads1, _ = self.sync_and_run(failing_worker)
        self.assertEqual(state1, "Failed")
        self.assertEqual(len(reads1), 3)

        # Change config_reference (or settings) so a new task can queue and reuse the failed task's plan.
        next_cfg = replace(self.config, config_reference="w1-after-fail")
        next_svc = RuntimeTaskService(self.engine, next_cfg)
        next_wrk = Worker(self.engine, next_cfg, CountingProvider())
        _, state2, plan2, reads2, _ = self.sync_and_run(next_wrk, next_svc)
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [])
        self.assert_matches_full_reread(plan2, next_cfg)

    # ---- 12: brand-new Worker object (simulated restart) still reuses ------------------
    def test_new_worker_instance_reuses_plan_from_database(self):
        _, state1, _, reads1, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(reads1), 3)

        new_sha = self.commit_file("restart.py", "R = 1\n", "feat: after restart")
        restarted_worker = Worker(self.engine, self.config, CountingProvider())
        _, state2, plan2, reads2, _ = self.sync_and_run(restarted_worker)
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [new_sha])
        self.assert_matches_full_reread(plan2)

    # ---- 13: SOURCE_DOCUMENTS enabled (unchanged and modified document) ----------------
    def test_selected_documents_unchanged_and_modified(self):
        self.commit_file(
            "docs/ADR.md",
            "# ADR\n\nWe chose PostgreSQL because we need transactions.\n",
            "docs: add ADR",
        )
        cfg = replace(self.config, documents=("docs/ADR.md",))
        svc = RuntimeTaskService(self.engine, cfg)
        wrk = Worker(self.engine, cfg, CountingProvider())
        _, state1, plan1, reads1, _ = self.sync_and_run(wrk, svc)
        self.assertEqual(state1, "Completed")
        self.assertEqual(len(reads1), 4)
        self.assert_matches_full_reread(plan1, cfg)

        # Unrelated commit (document unchanged): only 1 commit read; document evidence not confused with commit evidence.
        unrelated = self.commit_file("other.txt", "hello\n", "chore: unrelated")
        _, state2, plan2, reads2, _ = self.sync_and_run(wrk, svc)
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [unrelated])
        self.assert_matches_full_reread(plan2, cfg)

        # Document modified: only 1 commit read, new document content reflected.
        doc_edit = self.commit_file(
            "docs/ADR.md",
            "# ADR\n\nWe chose PostgreSQL 17 because we need strict concurrency.\n",
            "docs: update ADR",
        )
        _, state3, plan3, reads3, _ = self.sync_and_run(wrk, svc)
        self.assertEqual(state3, "Completed")
        self.assertEqual(reads3, [doc_edit])
        self.assert_matches_full_reread(plan3, cfg)
        doc_ev = [e for e in plan3["evidence"] if e["kind"] == "document"]
        self.assertEqual(len(doc_ev), 1)
        self.assertIn("PostgreSQL 17", doc_ev[0]["content"])

    # ---- 14: heartbeat refreshes per commit read, ages when a single commit hangs ------
    def test_heartbeat_updates_during_extraction_and_ages_when_commit_stalls(self):
        beat = self.tmp / "heartbeat"
        cfg = replace(self.config, heartbeat_path=str(beat), heartbeat_interval=0.02)
        wrk = Worker(self.engine, cfg, CountingProvider())
        svc = RuntimeTaskService(self.engine, cfg)

        beat_observations = []
        stall_observation = []
        original_extract = extract_commits.extract_commit

        def watched_extract(repo, sha, index, max_lines, skip_patterns):
            if index == 1:
                beat.write_text("stale", encoding="utf-8")
            elif index == 2:
                # Commit 1 finished and should have updated the heartbeat.
                text = beat.read_text(encoding="utf-8")
                beat_observations.append(text != "stale")
                # Now simulate a stalled git command inside commit 2 while heartbeat thread runs.
                beat.write_text("stale", encoding="utf-8")
                time.sleep(0.15)
                stall_observation.append(beat.read_text(encoding="utf-8"))
            return original_extract(repo, sha, index, max_lines, skip_patterns)

        stop = wrk.start_heartbeat()
        try:
            svc.sync(SyncInput(mutation_id=self.next_mutation(), configuration_reference=cfg.config_reference))
            with mock.patch.object(extract_commits, "extract_commit", side_effect=watched_extract):
                self.assertEqual(wrk.run_once(), "Completed")
        finally:
            stop()

        self.assertEqual(beat_observations, [True])
        self.assertEqual(stall_observation, ["stale"])
        # Final heartbeat is a valid recent timestamp.
        stamp = datetime.fromisoformat(beat.read_text(encoding="utf-8"))
        self.assertLessEqual((datetime.now(timezone.utc) - stamp).total_seconds(), 10)

    # ---- 15: approved edited decision survives incremental update ----------------------
    def test_approved_edited_decision_survives_incremental_update(self):
        _, state1, _, _, _ = self.sync_and_run()
        self.assertEqual(state1, "Completed")

        store = Store(self.engine)
        cand = store.list_candidates()["items"][0]
        content = dict(store.candidate(cand["id"])["current_content"])
        content["reason"] = {k: v for k, v in content["reason"].items() if k != "status"}
        content["title"] = "Human edited decision title"
        store.review(
            cand["id"],
            ReviewInput(expected_version=1, mutation_id="rev-1", action="approve", content=content),
            "fixture-reviewer",
            "Fixture reviewer",
        )

        new_sha = self.commit_file("extra.py", "E = 1\n", "feat: new feature")
        calls_before = self.provider.group_calls
        _, state2, plan2, reads2, _ = self.sync_and_run()
        self.assertEqual(state2, "Completed")
        self.assertEqual(reads2, [new_sha])
        self.assertEqual(self.provider.group_calls, calls_before + 1)
        self.assert_matches_full_reread(plan2)

        saved = store.candidate(cand["id"])
        self.assertEqual(saved["review_state"], "approved")
        self.assertEqual(saved["current_content"]["title"], "Human edited decision title")


if __name__ == "__main__":
    unittest.main()
