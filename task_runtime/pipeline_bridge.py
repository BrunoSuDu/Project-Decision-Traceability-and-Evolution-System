"""Calls member A's pipeline from the worker. The source repository is only read."""

import copy
import json
import logging
import re
import subprocess
import sys
import time
from pathlib import Path

from .logging_setup import attach_context_filter

PIPELINE = Path(__file__).resolve().parent.parent / "pipeline"
if str(PIPELINE) not in sys.path:
    sys.path.insert(0, str(PIPELINE))

import analyze_units  # noqa: E402
import build_units  # noqa: E402
import extract_commits  # noqa: E402
import extract_documents  # noqa: E402

log = logging.getLogger("task_runtime.pipeline_bridge")
attach_context_filter(log)

FULL_REVISION = re.compile(r"^[a-f0-9]{40}$|^[a-f0-9]{64}$")
PLAN_REUSE_VERSION = "1"
ANALYSIS_MAX_OUTPUT_TOKENS = 4096
ProviderTimeout = analyze_units.ProviderTimeout
OutputLimitReached = analyze_units.OutputLimitReached
EVIDENCE_FIELDS = frozenset({
    "id", "repo_id", "branch", "kind", "revision", "locator",
    "content", "availability", "limitation", "source_time", "synthetic",
})


class SourceError(Exception):
    """The configured source could not be read; message is safe to show."""


def read_head(config):
    """Current revision of the configured branch, read-only (`git rev-parse`)."""
    repo = Path(config.repo_path)
    if not repo.exists():
        raise SourceError(f"The configured source path does not exist ({config.repo_id}).")
    try:
        out = subprocess.run(["git", "-C", str(repo), "-c", "safe.directory=*", "rev-parse", "--verify",
                              "--quiet", config.branch + "^{commit}"],
                             capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SourceError("Git could not read the configured source.") from exc
    head = out.stdout.strip()
    if out.returncode != 0 or not FULL_REVISION.fullmatch(head):
        raise SourceError(f"Branch '{config.branch}' was not found in the configured source.")
    return head


def current_extraction_settings(config):
    """Extraction settings dict matching extract_commits.export_document()."""
    return extract_commits.extraction_settings(config.max_diff_lines, extract_commits.DEFAULT_SKIP_DIFF)


def _index_previous_plan(previous_plan, config, expected_settings):
    """Group non-document commit evidence from a compatible previous plan by commit revision."""
    if previous_plan is None:
        return {}
    if not isinstance(previous_plan, dict):
        log.warning("Previous frozen plan is not a JSON object; reading full history",
                    extra={"event": "plan_reuse_skipped"})
        return {}
    if previous_plan.get("reuse_version") != PLAN_REUSE_VERSION:
        return {}
    if (previous_plan.get("repo_id") != config.repo_id
            or previous_plan.get("branch") != config.branch
            or previous_plan.get("synthetic") is not config.synthetic
            or previous_plan.get("extraction_settings") != expected_settings):
        return {}
    evidence = previous_plan.get("evidence")
    if not isinstance(evidence, list):
        log.warning("Previous frozen plan has invalid evidence list; reading full history",
                    extra={"event": "plan_reuse_skipped"})
        return {}
    by_commit = {}
    for record in evidence:
        if not isinstance(record, dict) or not isinstance(record.get("revision"), str) or not isinstance(record.get("kind"), str):
            log.warning("Previous frozen plan contains an unreadable evidence entry; reading full history",
                        extra={"event": "plan_reuse_skipped"})
            return {}
        if record["kind"] == "document":
            continue
        by_commit.setdefault(record["revision"], []).append(record)
    return by_commit


def _validated_commit_evidence(records, sha, parents, config):
    """Verify every cached evidence record for one commit before reusing it."""
    if not records:
        return None
    expected_base = parents[0] if parents else extract_commits.EMPTY_TREE
    seen_ids = set()
    msg_count = 0
    for idx, record in enumerate(records):
        if not isinstance(record, dict) or set(record.keys()) != EVIDENCE_FIELDS:
            return None
        if (record["repo_id"] != config.repo_id
                or record["branch"] != config.branch
                or record["revision"] != sha
                or record["synthetic"] is not config.synthetic):
            return None
        kind = record["kind"]
        if kind == "commit_message":
            msg_count += 1
            if idx != 0 or msg_count > 1:
                return None
            if (record["locator"] != {"commit": sha, "field": "message"}
                    or not isinstance(record["content"], str)
                    or record["availability"] != "available"
                    or record["limitation"] is not None
                    or (record["source_time"] is not None and not isinstance(record["source_time"], str))):
                return None
            prefix = "msg"
        elif kind == "diff":
            if idx == 0:
                return None
            locator = record["locator"]
            if (not isinstance(locator, dict)
                    or locator.get("commit") != sha
                    or locator.get("diff_base") != expected_base
                    or not isinstance(locator.get("path"), str)
                    or not isinstance(locator.get("status"), str)):
                return None
            if record["source_time"] != records[0]["source_time"]:
                return None
            prefix = "diff"
        else:
            return None
        rec_id = record["id"]
        if not isinstance(rec_id, str) or rec_id in seen_ids:
            return None
        body = {k: v for k, v in record.items() if k != "id"}
        try:
            expected_id = build_units._with_id(prefix, sha, body)["id"]
        except (TypeError, ValueError):
            return None
        if rec_id != expected_id:
            return None
        seen_ids.add(rec_id)
    if msg_count != 1:
        return None
    return copy.deepcopy(records)


def build_plan(config, target_revision, previous_plan=None, on_progress=None, stats=None):
    """Extract + group at a frozen revision. The result is stored with the task (frozen manifest)."""
    repo = Path(config.repo_path)
    expected_settings = current_extraction_settings(config)
    cached_by_commit = _index_previous_plan(previous_plan, config, expected_settings)
    commits = []
    reused_evidence = {}
    commits_read = 0
    commits_reused = 0
    try:
        commit_list = extract_commits.list_commits_with_parents(repo, target_revision)
        for index, (sha, parents) in enumerate(commit_list, start=1):
            cached = cached_by_commit.get(sha)
            valid = _validated_commit_evidence(cached, sha, parents, config) if cached is not None else None
            if valid is not None:
                reused_evidence[sha] = valid
                msg = valid[0]
                commits.append({
                    "index": index,
                    "sha": sha,
                    "short_sha": sha[:7],
                    "parents": parents,
                    "author": None,
                    "date": msg["source_time"],
                    "message": msg["content"],
                    "is_root": not parents,
                    "is_merge": len(parents) > 1,
                    "files": [],
                })
                commits_reused += 1
            else:
                if cached is not None:
                    log.warning("Cached evidence for commit %s failed validation; re-reading from Git",
                                sha[:12], extra={"event": "plan_commit_reread"})
                commit = extract_commits.extract_commit(
                    repo, sha, index, config.max_diff_lines, extract_commits.DEFAULT_SKIP_DIFF,
                )
                commits.append(commit)
                commits_read += 1
                if on_progress is not None:
                    on_progress()
    except (Exception, SystemExit) as exc:  # A's git() helper calls sys.exit() on a git failure
        raise SourceError("The source history could not be extracted at the frozen revision.") from exc
    exported = extract_commits.export_document(config.repo_id, config.branch, commits, config.max_diff_lines,
                                               extract_commits.DEFAULT_SKIP_DIFF)
    if exported["head_revision"] != target_revision:
        raise SourceError("The extracted history does not end at the frozen revision.")
    documents = None
    if config.documents:
        try:
            documents = extract_documents.extract_documents(repo, target_revision, config.documents)
        except extract_documents.GitError as exc:
            raise SourceError("Selected documents could not be extracted at the frozen revision.") from exc
    plan = build_units.build_units(exported, config.repo_id,
                                   parser=build_units.ReferenceParser(config.github_repo),
                                   synthetic=config.synthetic, documents=documents,
                                   reused_evidence=reused_evidence)
    # Top-level only: never put reuse_version inside extraction_settings or grouping,
    # because those two fields participate in analysis_key computation.
    plan["reuse_version"] = PLAN_REUSE_VERSION
    if stats is not None:
        stats["commits"] = len(commits)
        stats["commits_read"] = commits_read
        stats["commits_reused"] = commits_reused
    return plan


def requested_configuration(provider, units_doc, unit=None):
    """Same requested configuration A's analyse_unit() uses, so the analysis key can be checked first."""
    return analyze_units.requested_configuration(provider, units_doc, unit)


def unit_keys(provider, units_doc, unit):
    evidence_by_id = {e["id"]: e for e in units_doc["evidence"]}
    change_set = unit["change_set"]
    evidence = [evidence_by_id[i] for i in change_set["evidence_ids"]]
    return analyze_units.analysis_identity(change_set, evidence, requested_configuration(provider, units_doc, unit))


def analyse(provider, units_doc, unit):
    return analyze_units.analyse_unit(provider, units_doc, unit)


class ScriptedDemoProvider:
    """No model call. Proposes one clearly synthetic candidate per change set (reason unknown).

    Used for demonstrations/tests without a GPU; build_plan() labels all evidence synthetic
    in this mode so nothing it produces can be mistaken for real AI output.
    """

    name = "scripted-demo"
    MESSAGE = re.compile(r"^- (ev-msg-[A-Za-z0-9-]+): commit message", re.MULTILINE)
    DOCUMENT_LINE = re.compile(r"^\[(\d+)\] ", re.MULTILINE)

    def __init__(self, delay=0.0):
        self.delay = delay

    def describe(self):
        return {"provider": self.name, "requested_model": "none", "options": {}}

    def generate(self, step, prompt, schema):
        if self.delay:
            time.sleep(self.delay)
        if step == "file":
            return json.dumps({"summary": "Synthetic file summary; no model was called.", "stated_reasons": []}), None
        if step == "commit":
            return json.dumps({"summary": "Synthetic commit summary; no model was called."}), None
        if step == "document_part":
            allowed = (((((schema or {}).get("properties") or {}).get("candidates") or {})
                        .get("items") or {}).get("properties") or {}).get("decision_lines", {}).get("items", {}).get("enum")
            if allowed:
                first_line = allowed[0]
            else:
                match = self.DOCUMENT_LINE.search(prompt)
                first_line = int(match.group(1)) if match else None
            if first_line is None:
                return json.dumps({"candidates": []}), None
            return json.dumps({"candidates": [{
                "title": "Synthetic document candidate (scripted demo, no AI)",
                "description": ("Placeholder proposed from a selected document by the scripted demo provider "
                                "to exercise review; not an AI result."),
                "decision_lines": [first_line],
                "reason_lines": [],
            }]}), None
        message = self.MESSAGE.search(prompt)
        if not message:
            return json.dumps({"candidates": []}), None
        return json.dumps({"candidates": [{
            "title": "Synthetic candidate (scripted demo, no AI)",
            "description": "Placeholder proposed by the scripted demo provider to exercise review; not an AI result.",
            "evidence_ids": [message.group(1)],
            "reason": {"status": "unknown", "text": None, "quote": None, "evidence_ids": []}}]}), None


def make_provider(config):
    if config.provider == "ollama":
        return analyze_units.OllamaProvider(
            config.model, config.ollama_url, config.timeout, config.num_ctx,
            keep_alive=config.keep_alive, max_output_tokens=ANALYSIS_MAX_OUTPUT_TOKENS,
        )
    return ScriptedDemoProvider(config.scripted_delay)
