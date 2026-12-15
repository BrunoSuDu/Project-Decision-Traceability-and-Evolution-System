"""Calls member A's pipeline (unchanged) from the worker. The source repository is only read."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

PIPELINE = Path(__file__).resolve().parent.parent / "pipeline"
if str(PIPELINE) not in sys.path:
    sys.path.insert(0, str(PIPELINE))

import analyze_units  # noqa: E402
import build_units  # noqa: E402
import extract_commits  # noqa: E402
import extract_documents  # noqa: E402

FULL_REVISION = re.compile(r"^[a-f0-9]{40}$|^[a-f0-9]{64}$")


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


def build_plan(config, target_revision):
    """Extract + group at a frozen revision. The result is stored with the task (frozen manifest)."""
    try:
        commits = extract_commits.extract(Path(config.repo_path), target_revision, config.max_diff_lines,
                                          extract_commits.DEFAULT_SKIP_DIFF)
    except (Exception, SystemExit) as exc:  # A's git() helper calls sys.exit() on a git failure
        raise SourceError("The source history could not be extracted at the frozen revision.") from exc
    exported = extract_commits.export_document(config.repo_id, config.branch, commits, config.max_diff_lines,
                                               extract_commits.DEFAULT_SKIP_DIFF)
    if exported["head_revision"] != target_revision:
        raise SourceError("The extracted history does not end at the frozen revision.")
    documents = None
    if config.documents:
        try:
            documents = extract_documents.extract_documents(Path(config.repo_path), target_revision,
                                                            config.documents)
        except extract_documents.GitError as exc:
            raise SourceError("Selected documents could not be extracted at the frozen revision.") from exc
    return build_units.build_units(exported, config.repo_id,
                                   parser=build_units.ReferenceParser(config.github_repo),
                                   synthetic=config.synthetic, documents=documents)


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
        return analyze_units.OllamaProvider(config.model, config.ollama_url, config.timeout, config.num_ctx)
    return ScriptedDemoProvider(config.scripted_delay)
