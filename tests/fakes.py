"""Explicit synthetic A/C adapters for contract/browser checks; never auto-loaded."""

import copy

from sqlalchemy import func, select

from review_app.database import Candidate
from review_app.integrations import Services
from review_app.projections import unknown_coverage
from review_app.storage import DomainError


class SyntheticAnswerer:
    def __init__(self):
        self.calls = []

    def answer(self, question, context):
        self.calls.append((question, copy.deepcopy(context)))
        record = context["entries"][0]
        evidence = record["evidence"][0]
        return {"status": "answered", "limitation": "Synthetic adapter response; no AI was called.",
                "claims": [{"text": "Synthetic test answer: " + record["title"], "citations": [{
                    "candidate_id": record["id"], "candidate_version": record["version"],
                    "review_id": record["latest_review_id"], "evidence_id": evidence["id"],
                    "revision": evidence["revision"], "content_digest": evidence["content_digest"]}]}]}


class SyntheticTasks:
    def __init__(self):
        self.receipts = {}
        self.items = []
        self.history = {}
        for index, state in enumerate(["Failed", "Queued", "Running", "Completed"], 1):
            self.items.append({"id": f"synthetic-task-{index}", "kind": "Synthetic import", "state": state,
                "version": 1, "repo_id": "sample-project", "branch": "main", "target_revision": "1" * 40,
                "queued_at": "2026-09-18T10:00:00+00:00", "started_at": None if state == "Queued" else "2026-09-18T10:01:00+00:00",
                "finished_at": "2026-09-18T10:02:00+00:00" if state in {"Failed", "Completed"} else None,
                "completed_units": 1 if state == "Completed" else 0, "required_units": None if state == "Queued" else 1,
                "error": "Synthetic interruption; no real worker ran." if state == "Failed" else None, "synthetic": True})
            item = self.items[-1]
            self.history[item["id"]] = [] if state == "Queued" else [{"number": 1, "state": state,
                "started_at": item["started_at"], "finished_at": item["finished_at"], "error": item["error"]}]

    def list(self, limit, cursor):
        offset = int(cursor) if cursor else 0
        return {"items": copy.deepcopy(self.items[offset:offset+limit]),
                "next_cursor": str(offset + limit) if len(self.items) > offset + limit else None}

    def detail(self, task_id):
        item = next((item for item in self.items if item["id"] == task_id), None)
        if item is None:
            raise DomainError("task_not_found", "Task not found", 404)
        return {**copy.deepcopy(item), "manifest_id": None if item["required_units"] is None else "synthetic-manifest",
                "config_digest": "synthetic-config", "attempts": self.attempts(task_id, None)}

    def attempts(self, task_id, before):
        item = next((item for item in self.items if item["id"] == task_id), None)
        if item is None:
            raise DomainError("task_not_found", "Task not found", 404)
        attempts = copy.deepcopy(self.history[task_id])
        return {"items": [a for a in attempts if before is None or a["number"] < before], "next_before_number": None}

    def sync(self, command):
        key = ("sync", command.mutation_id)
        if key not in self.receipts:
            self.receipts[key] = {"outcome": "already_active", "task_id": "synthetic-task-2", "task_version": 1}
        return self.receipts[key]

    def retry(self, task_id, command):
        key = (task_id, command.mutation_id)
        if key in self.receipts:
            old, result = self.receipts[key]
            if old != command.model_dump():
                raise DomainError("mutation_conflict", "Retry request changed", 409)
            return result
        item = next((item for item in self.items if item["id"] == task_id), None)
        if item is None:
            raise DomainError("task_not_found", "Task not found", 404)
        if item["state"] != "Failed" or item["version"] != command.expected_version:
            raise DomainError("task_version_conflict", "Reload the failed task before retrying", 409)
        item["state"], item["version"] = "Queued", item["version"] + 1
        item["started_at"], item["finished_at"], item["error"] = None, None, None
        result = {"outcome": "queued", "task_id": task_id, "task_version": item["version"]}
        self.receipts[key] = (command.model_dump(), result)
        return result

    def coverage(self, session):
        result = unknown_coverage()
        pending = session.scalar(select(func.count()).select_from(Candidate).where(Candidate.review_state == "pending"))
        return {**result, "status": "unknown", "coverage_version": "synthetic-" + str(pending),
                "repo_id": "sample-project", "branch": "main", "pending_review_count": pending,
                "notices": ["Synthetic coverage fixture; no source detection or real manifest was executed."]}


def synthetic_services():
    return Services(SyntheticAnswerer(), SyntheticTasks(), "synthetic-source")
