"""Explicit, synthetic examples. These are not an AI or source-repository test."""

import json

from sqlalchemy import select

from .contracts import AnalysisInput
from .database import AnalysisRun
from .storage import DomainError, digest


SAMPLES = [
    ("01", "Run repository imports in a background worker",
     "Repository imports move from the web request into a separate worker entry point.",
     None, "diff", "pipeline/import.py",
     "- result = import_repository(source)\n- return result\n+ task = queue_import(source)\n+ return {\"task_id\": task.id}\n",
     "2026-09-18T09:20:00+00:00"),
    ("02", "Keep approved decisions in persistent storage",
     "Approved decisions and their review information are written to persistent storage.",
     "The design document explicitly requires approved history to survive application restarts.",
     "document", "docs/storage-notes.md",
     "# Storage notes\n\nApproved decision history must survive application and worker restarts.\nPreserve the original proposal alongside the reviewer's changes.\n",
     "2026-09-19T14:05:00+00:00"),
    ("03", "Keep source repositories read-only",
     "The importer reads source commits while review changes are stored only in the internal database.",
     "The source policy explicitly reserves changes for internal records to preserve original evidence.",
     "document", "docs/source-policy.md",
     "# Source policy\n\nSource repositories are read-only evidence.\nReview edits update internal records only, preserving original source material.\n",
     None),
]


def sample_analyses():
    config = {"provider": "synthetic_fixture", "requested_model": "not-used",
              "actual_model": None, "prompt_version": "synthetic-v1", "analyser_version": "demo-v1"}
    results = []
    for number, title, description, reason, kind, path, text, source_time in SAMPLES:
        revision = str(int(number)) * 40
        evidence_id = f"demo-evidence-{number}"
        evidence = {"id": evidence_id, "repo_id": "sample-project", "branch": "main",
                    "kind": kind, "revision": revision, "locator": {"path": path},
                    "content": text, "availability": "available", "source_time": source_time,
                    "synthetic": True}
        proposal = {"title": title, "description": description,
                    "reason": {"text": reason, "status": "documented" if reason else "unknown",
                               "evidence_ids": [evidence_id] if reason else []},
                    "evidence_ids": [evidence_id]}
        change = {"id": f"demo-change-set-{number}", "repo_id": "sample-project", "branch": "main",
                  "commits": [{"revision": revision, "source_time": source_time}],
                  "explicit_references": [], "evidence_ids": [evidence_id],
                  "input_digest": digest(evidence), "synthetic": True}
        results.append(AnalysisInput.model_validate({
            "id": f"demo-run-{number}", "analysis_key": digest({"input": change["input_digest"], "config": config}),
            "key_algorithm": "synthetic-demo-v1", "config_digest": digest(config),
            "analysed_revision": revision, "analysed_at": "2026-10-01T10:00:00+00:00",
            "analysis_config": config, "change_set": change, "evidence": [evidence],
            "candidates": [proposal], "original_ai_output": json.dumps({"candidates": [proposal]}),
            "synthetic": True,
        }))
    empty = results[0].model_dump()
    empty.update(id="demo-run-04", analysis_key=digest("synthetic-empty-analysis-v1"),
                 candidates=[], original_ai_output='{"candidates": []}')
    empty["change_set"] = {**empty["change_set"], "id": "demo-change-set-04", "input_digest": digest("formatting-only-v1")}
    empty["evidence"][0] = {**empty["evidence"][0], "id": "demo-evidence-04", "content": "-value=1\n+value = 1\n"}
    empty["change_set"]["evidence_ids"] = ["demo-evidence-04"]
    results.append(AnalysisInput.model_validate(empty))
    return results


def seed_demo(store):
    with store.sessions() as session:
        if any(not run.snapshot["synthetic"] for run in session.scalars(select(AnalysisRun))):
            raise DomainError("real_data_present", "Use a separate database for synthetic demo data", 409)
    return [store.store_analysis(item) for item in sample_analyses()]
