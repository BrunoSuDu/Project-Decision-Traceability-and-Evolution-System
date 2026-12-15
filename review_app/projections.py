"""Approved-only timeline and graph, and a bounded, immutable input snapshot for A."""

import base64
import json
import math

from sqlalchemy import and_, func, or_, select

from .database import AnalysisRun, Candidate, ChangeSet, Evidence, Review, now
from .storage import DomainError, digest


def approved_query():
    return (select(Candidate, AnalysisRun, ChangeSet, Review).select_from(Candidate)
            .join(AnalysisRun, Candidate.analysis_run_id == AnalysisRun.id)
            .join(ChangeSet, AnalysisRun.change_set_id == ChangeSet.id)
            .join(Review, Candidate.latest_review_id == Review.id)
            .where(Candidate.review_state == "approved"))


def timeline(store, limit=25, cursor=None):
    query = approved_query()
    if cursor:
        try:
            key = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
            if (set(key) != {"view", "time", "id"} or key["view"] != "timeline-v1"
                    or not isinstance(key["id"], str) or not key["id"]
                    or key["time"] is not None and not isinstance(key["time"], str)):
                raise ValueError()
        except (ValueError, TypeError, UnicodeError) as exc:
            raise DomainError("invalid_cursor", "The page cursor does not match the timeline") from exc
        if key["time"] is None:
            query = query.where(ChangeSet.source_time.is_(None), Candidate.id > key["id"])
        else:
            query = query.where(or_(ChangeSet.source_time > key["time"], ChangeSet.source_time.is_(None),
                                    and_(ChangeSet.source_time == key["time"], Candidate.id > key["id"])))
    with store.read_snapshot() as session:
        rows = session.execute(query.order_by(ChangeSet.source_time.asc().nulls_last(), Candidate.id).limit(limit + 1)).all()
        items = [{**store._brief(c, r, s), "reviewed_at": v.event["reviewed_at"],
                  "time_basis": "earliest_linked_commit" if s.source_time else "unknown"}
                 for c, r, s, v in rows[:limit]]
    next_cursor = None
    if len(rows) > limit:
        next_cursor = base64.urlsafe_b64encode(json.dumps({"view": "timeline-v1", "time": items[-1]["source_time"],
                                                         "id": items[-1]["id"]}).encode()).decode()
    return {"items": items, "next_cursor": next_cursor,
            "time_notice": "Source time is the earliest linked commit time, not a verified decision date; undated records appear last."}


GRAPH_DEFAULT_LIMIT, GRAPH_MAX_LIMIT = 100, 200
COMMON_FILE_SHARE, COMMON_FILE_MIN_DECISIONS = 0.8, 3
LINK_NOTICE = ("A link means the two decisions' change-set evidence names at least one same file. It does not show "
               "that one decision caused, refined or replaced the other. Files linked to most decisions are not used for links.")


def _evidence_paths(session, evidence_ids):
    """Repository paths named by diff/document evidence; external exports have no path."""
    paths, ids = {}, sorted(set(evidence_ids))
    for start in range(0, len(ids), 500):
        for item in session.scalars(select(Evidence).where(Evidence.id.in_(ids[start:start + 500]))):
            snapshot, found = item.snapshot, set()
            if snapshot.get("kind") in ("diff", "document"):
                locator = snapshot.get("locator") or {}
                found = {locator[key] for key in ("path", "old_path") if isinstance(locator.get(key), str) and locator[key]}
            paths[item.id] = found
    return paths


def timeline_graph(store, limit=GRAPH_DEFAULT_LIMIT):
    """Approved records in timeline order, their evidence files and file-sharing links."""
    with store.read_snapshot() as session:
        total = session.scalar(select(func.count()).select_from(Candidate).where(Candidate.review_state == "approved"))
        rows = session.execute(approved_query().order_by(ChangeSet.source_time.asc().nulls_last(), Candidate.id).limit(limit)).all()
        paths = _evidence_paths(session, [ref for _, _, change, _ in rows for ref in change.snapshot["evidence_ids"]])
        nodes = []
        for candidate, run, change, review in rows:
            files = sorted(set().union(*(paths.get(ref, set()) for ref in change.snapshot["evidence_ids"])))
            nodes.append({**store._brief(candidate, run, change), "reviewed_at": review.event["reviewed_at"],
                          "time_basis": "earliest_linked_commit" if change.source_time else "unknown",
                          "change_set_id": change.id, "commit_count": len(change.snapshot["commits"]), "files": files})
    holders = {}
    for index, item in enumerate(nodes):
        for path in item["files"]:
            holders.setdefault(path, []).append(index)
    threshold = max(COMMON_FILE_MIN_DECISIONS, math.ceil(COMMON_FILE_SHARE * len(nodes)))
    common = sorted(path for path, owners in holders.items() if len(owners) >= threshold)
    shared = {}
    for path, owners in holders.items():
        if path not in common:
            for position, first in enumerate(owners):
                for second in owners[position + 1:]:
                    shared.setdefault((first, second), []).append(path)
    for first, item in enumerate(nodes):
        for second in range(first + 1, len(nodes)):
            if item["change_set_id"] == nodes[second]["change_set_id"]:
                shared.setdefault((first, second), [])
    links = [{"source": nodes[first]["id"], "target": nodes[second]["id"], "shared_files": sorted(files),
              "same_change_set": nodes[first]["change_set_id"] == nodes[second]["change_set_id"]}
             for (first, second), files in sorted(shared.items())]
    return {"nodes": nodes, "links": links,
            "common_files": [{"path": path, "decision_count": len(holders[path])} for path in common],
            "common_file_rule": {"share": COMMON_FILE_SHARE, "minimum_decisions": COMMON_FILE_MIN_DECISIONS, "threshold": threshold},
            "approved_total": total, "truncated": len(nodes) < total, "limit": limit,
            "time_notice": "Source time is the earliest linked commit time, not a verified decision date; undated records appear last.",
            "link_notice": LINK_NOTICE}


def unknown_coverage():
    return {"status": "not_connected", "coverage_version": None, "repo_id": None, "branch": None,
            "observed_at": None, "detected_revision": None, "imported_revision": None,
            "analysis_coverage_revision": None, "manifest_id": None, "config_digest": None,
            "pending_analysis_count": None, "failed_unit_count": None, "pending_review_count": None,
            "notices": ["Source detection and manifest coverage are unavailable until C's service is connected."]}


def approved_context(store, coverage_reader=None, limit=50, character_budget=200000):
    """Coverage reader must use the supplied Session, never a separate transaction."""
    with store.read_snapshot() as session:
        total = session.scalar(select(func.count()).select_from(Candidate).where(Candidate.review_state == "approved"))
        rows = session.execute(approved_query().order_by(Candidate.id).limit(limit)).all()
        coverage = coverage_reader(session) if coverage_reader else unknown_coverage()
        entries, used = [], 0
        for candidate, run, change, review in rows:
            refs = sorted(set(candidate.current_content["evidence_ids"] + candidate.current_content["reason"]["evidence_ids"]))
            evidence = [store._evidence(session.get(Evidence, ref)) for ref in refs]
            entry = {**store._brief(candidate, run, change), "current_content": candidate.current_content,
                     "original_proposal": candidate.original_proposal, "field_origins": candidate.field_origins,
                     "reviewed_at": review.event["reviewed_at"], "evidence": evidence}
            size = len(json.dumps(entry, ensure_ascii=False))
            if used + size > character_budget:
                break
            entries.append(entry)
            used += size
        content = {"entries": entries, "coverage": coverage, "approved_total": total,
                   "truncated": len(entries) < total, "record_limit": limit, "character_budget": character_budget}
        return {**content, "snapshot_id": digest(content), "captured_at": now()}
