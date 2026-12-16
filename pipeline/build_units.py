"""
Step 2 of the decision-traceability pipeline: turn extracted history into analysis units.

Reads the JSON written by extract_commits.py and produces, without any AI:
  - evidence records: one per commit message and one per changed file, each with
    an exact revision, a structured locator and an explicit availability marker
  - change sets: groups of explicitly related commits, formed by pluggable
    grouping strategies applied in order (the last one must claim everything left)

Record shapes follow B's proposed AnalysisInput contract v0.1 (EvidenceInput and
ChangeSetInput). Grouping only says which commits belong together; it never decides
whether they contain a decision or why. A change set may later yield zero candidates.

Usage:
    python build_units.py commits.json --repo-id my-repo -o units.json
    python build_units.py commits.json --repo-id my-repo --github-repo owner/name -o units.json

Requires only Python 3.8+. No extra packages.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

FORMAT_VERSION = "0.1"
# B's proposed canonical identity, reimplemented here; adoption by A/B/C is still pending.
KEY_ALGORITHM = "b-canonical-json-v1"
# Git's empty tree: the diff base of a root commit (same constant as extract_commits.py).
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
TRUNCATION_MARKER = re.compile(r"^\.\.\. \[(\d+) more lines truncated\]$")


def canonical_digest(value):
    """SHA-256 of UTF-8 JSON with sorted keys, compact separators and array order kept."""
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def input_digest(change_set, evidence):
    """Fingerprint of a unit's membership plus its selected evidence and availability markers."""
    change = {k: v for k, v in change_set.items() if k != "input_digest"}
    selected = sorted(evidence, key=lambda item: item["id"])
    ids = change_set["evidence_ids"]
    if len(set(ids)) != len(ids) or sorted(ids) != [e["id"] for e in selected]:
        raise ValueError("Every selected evidence identity must occur exactly once")
    return canonical_digest({"algorithm": KEY_ALGORITHM, "change_set": change, "evidence": selected})


# --- Explicit references -----------------------------------------------------------

class ReferenceParser:
    """Finds PR/issue references written in commit messages.

    Recognises "#12", "GH-12", "owner/repo#12" and GitHub pull/issue URLs. GitHub shares
    one number space for PRs and issues, so all become "#12" or "owner/repo#12".
    A bare "#12" in prose (e.g. "step #2") is a known false positive; the captured
    reference text stays visible to the reviewer.
    """

    URL = re.compile(r"https?://github\.com/([\w.-]+/[\w.-]+)/(?:pull|issues)/(\d+)\b", re.IGNORECASE)
    QUALIFIED = re.compile(r"(?<![\w/.-])([\w.-]+/[\w.-]+)#(\d+)\b")
    LOCAL = re.compile(r"(?<![\w/&#])(?:#|GH-)(\d+)\b")

    def __init__(self, github_repo=None):
        # When the source's own owner/name is known, "owner/name#12" equals "#12".
        self.github_repo = github_repo.lower() if github_repo else None

    def _qualified(self, slug, number):
        slug = slug.lower()
        return f"#{number}" if slug == self.github_repo else f"{slug}#{number}"

    def references(self, message):
        found = set()
        rest = message
        for pattern in (self.URL, self.QUALIFIED):
            for slug, number in pattern.findall(rest):
                found.add(self._qualified(slug, number))
            rest = pattern.sub(" ", rest)
        found.update(f"#{number}" for number in self.LOCAL.findall(rest))
        return sorted(found)

    def describe(self):
        return {"name": "github-references", "version": "1", "github_repo": self.github_repo}


# --- Grouping strategies -------------------------------------------------------------
#
# A strategy receives the commits not yet grouped (traversal order) and returns
# (groups, remaining). Each group is a list of commits. Strategies run in order, so a
# similarity-based strategy can later be inserted before the single-commit fallback.

class ExplicitReferenceGrouping:
    """Commits sharing a PR/issue reference form one group (transitively)."""

    name, version = "explicit-reference", "1"

    def __init__(self, parser):
        self.parser = parser

    def group(self, commits):
        parent = {}

        def find(key):
            while parent[key] != key:
                parent[key] = parent[parent[key]]
                key = parent[key]
            return key

        referenced = []
        for commit in commits:
            refs = self.parser.references(commit["message"])
            if not refs:
                continue
            referenced.append(commit)
            nodes = [("commit", commit["sha"])] + [("ref", r) for r in refs]
            for node in nodes:
                parent.setdefault(node, node)
            for node in nodes[1:]:
                parent[find(node)] = find(nodes[0])

        groups = {}
        for commit in referenced:
            groups.setdefault(find(("commit", commit["sha"])), []).append(commit)
        claimed = {c["sha"] for c in referenced}
        return list(groups.values()), [c for c in commits if c["sha"] not in claimed]

    def describe(self):
        return {"name": self.name, "version": self.version}


class SingleCommitGrouping:
    """Fallback: every remaining commit becomes its own change set."""

    name, version = "single-commit", "1"

    def group(self, commits):
        return [[commit] for commit in commits], []

    def describe(self):
        return {"name": self.name, "version": self.version}


def default_strategies(parser):
    return [ExplicitReferenceGrouping(parser), SingleCommitGrouping()]


def group_commits(commits, strategies):
    """Apply strategies in order; every commit must end up in exactly one group."""
    remaining, result = list(commits), []
    for strategy in strategies:
        offered = {c["sha"] for c in remaining}
        groups, left = strategy.group(remaining)
        claimed = [c["sha"] for group in groups for c in group]
        if any(not group for group in groups) or len(claimed) != len(set(claimed)) \
                or set(claimed) | {c["sha"] for c in left} != offered \
                or set(claimed) & {c["sha"] for c in left}:
            raise ValueError(f"Grouping strategy {strategy.name} must partition the commits it was given")
        result.extend((strategy, sorted(group, key=lambda c: c["index"])) for group in groups)
        remaining = left
    if remaining:
        raise ValueError("The last grouping strategy must claim every remaining commit")
    return sorted(result, key=lambda item: item[1][0]["index"])


# --- Evidence ----------------------------------------------------------------------------

def _with_id(prefix, revision, record):
    # Identity covers context, revision, locator, kind and captured content/availability.
    return {"id": f"ev-{prefix}-{revision[:12]}-{canonical_digest(record)[:16]}", **record}


def commit_evidence(commit, repo_id, branch, settings, synthetic):
    """The message evidence and one diff evidence per changed file for a commit."""
    sha = commit["sha"]
    common = {"repo_id": repo_id, "branch": branch, "revision": sha,
              "source_time": commit.get("date"), "synthetic": synthetic}
    records = [_with_id("msg", sha, {
        **common, "kind": "commit_message", "locator": {"commit": sha, "field": "message"},
        "content": commit["message"], "availability": "available", "limitation": None})]

    base = commit["parents"][0] if commit["parents"] else EMPTY_TREE
    for change in commit["files"]:
        locator = {"commit": sha, "diff_base": base, "path": change["path"], "status": change["status"]}
        if "old_path" in change:
            locator["old_path"] = change["old_path"]
        content, availability, limitation = change.get("diff"), "available", None
        if change.get("diff_skipped"):
            availability = "skipped"
            limitation = "Diff not captured: path matches the extractor's skip-diff patterns; status retained."
        elif change.get("binary"):
            content, availability = None, "binary"
            limitation = "Binary content: no text diff captured; status retained."
        elif change.get("truncated"):
            lines = content.split("\n")
            match = TRUNCATION_MARKER.match(lines[-1]) if lines else None
            if match:  # the marker was written by the extractor, not the source
                lines = lines[:-1]
            kept = len(lines)
            total = f"{kept + int(match.group(1))}" if match else "an unknown number of"
            content, availability = "\n".join(lines), "truncated"
            limitation = (f"Diff truncated by the extractor: first {kept} of {total} lines captured"
                          f" (max_diff_lines={settings.get('max_diff_lines', 'unknown')}).")
        elif content is None:
            availability, limitation = "missing", "The extractor supplied no diff for this file."
        records.append(_with_id("diff", sha, {
            **common, "kind": "diff", "locator": locator,
            "content": content, "availability": availability, "limitation": limitation}))
    return records


def document_units(documents, repo_id, branch, synthetic):
    """Build B-shaped evidence and one change set per imported document."""
    units = []
    all_evidence = []
    splitter = documents["splitter"]
    for doc in documents.get("imported", []):
        revision = doc["revision"]
        source_time = doc["source_time"]
        path = doc["path"]
        evidence = []
        for chunk in doc["chunks"]:
            evidence.append(_with_id("doc", revision, {
                "repo_id": repo_id,
                "branch": branch,
                "revision": revision,
                "source_time": source_time,
                "synthetic": synthetic,
                "kind": "document",
                "locator": {
                    "commit": revision,
                    "path": path,
                    "heading": chunk["heading"],
                    "lines": list(chunk["lines"]),
                },
                "content": chunk["content"],
                "availability": "available",
                "limitation": None,
            }))
        change_set = {
            "id": "cs-" + canonical_digest({
                "kind": "document",
                "repo_id": repo_id,
                "branch": branch,
                "path": path,
                "revision": revision,
                "splitter": splitter,
                "synthetic": synthetic,
            })[:24],
            "repo_id": repo_id,
            "branch": branch,
            "commits": [{"revision": revision, "source_time": source_time}],
            "explicit_references": [],
            "evidence_ids": [e["id"] for e in evidence],
            "synthetic": synthetic,
        }
        change_set["input_digest"] = input_digest(change_set, evidence)
        units.append({"change_set": change_set, "grouping": {"name": "selected-document", "version": "1"}})
        all_evidence.extend(evidence)
    return units, all_evidence


# --- Units ---------------------------------------------------------------------------------

def build_units(extraction, repo_id, strategies=None, parser=None, synthetic=False, documents=None,
                reused_evidence=None):
    """Build B-shaped evidence and change sets from an extract_commits.py export."""
    parser = parser or ReferenceParser()
    strategies = strategies if strategies is not None else default_strategies(parser)
    branch, settings = extraction["branch"], extraction.get("settings") or {}
    reused_evidence = reused_evidence or {}

    evidence_by_commit = {
        c["sha"]: (reused_evidence[c["sha"]] if c["sha"] in reused_evidence
                   else commit_evidence(c, repo_id, branch, settings, synthetic))
        for c in extraction["commits"]
    }
    units = []
    for strategy, members in group_commits(extraction["commits"], strategies):
        evidence = [e for c in members for e in evidence_by_commit[c["sha"]]]
        revisions = [c["sha"] for c in members]
        change_set = {
            "id": "cs-" + canonical_digest({"repo_id": repo_id, "branch": branch, "revisions": revisions})[:24],
            "repo_id": repo_id,
            "branch": branch,
            "commits": [{"revision": c["sha"], "source_time": c.get("date")} for c in members],
            "explicit_references": sorted({r for c in members for r in parser.references(c["message"])}),
            "evidence_ids": [e["id"] for e in evidence],
            "synthetic": synthetic,
        }
        change_set["input_digest"] = input_digest(change_set, evidence)
        units.append({"change_set": change_set, "grouping": strategy.describe()})

    all_evidence = [e for c in extraction["commits"] for e in evidence_by_commit[c["sha"]]]
    result = {
        "format": "a-analysis-units",
        "format_version": FORMAT_VERSION,
        "contract": "B AnalysisInput 0.1 (proposed): EvidenceInput and ChangeSetInput shapes",
        "key_algorithm": KEY_ALGORITHM,
        "key_algorithm_status": "provisional: B proposal, A/B/C adoption pending",
        "repo_id": repo_id,
        "branch": branch,
        "head_revision": extraction.get("head_revision"),
        "synthetic": synthetic,
        "source_time_basis": "Git author date; not a verified decision date",
        "extraction_settings": extraction.get("settings"),
        "grouping": {"references": parser.describe(), "strategies": [s.describe() for s in strategies]},
        "units": units,
        "evidence": all_evidence,
    }
    if documents is not None and documents.get("selected"):
        doc_units, doc_evidence = document_units(documents, repo_id, branch, synthetic)
        units.extend(doc_units)
        all_evidence.extend(doc_evidence)
        result["documents"] = {
            "selected": list(documents["selected"]),
            "not_imported": [{"path": item["path"], "reason": item["reason"]}
                             for item in documents.get("not_imported", [])],
        }
    return result


def main():
    parser = argparse.ArgumentParser(description="Build evidence and change sets from extracted commits.")
    parser.add_argument("commits", help="JSON written by extract_commits.py")
    parser.add_argument("--repo-id", required=True, help="configured source identifier (not a local path)")
    parser.add_argument("--github-repo", help="owner/name of the source, so owner/name#12 matches #12")
    parser.add_argument("--synthetic", action="store_true", help="label the output as synthetic fixture data")
    parser.add_argument("-o", "--output", default="units.json", help="output JSON file")
    args = parser.parse_args()

    extraction = json.loads(Path(args.commits).read_text(encoding="utf-8"))
    output = build_units(extraction, args.repo_id, parser=ReferenceParser(args.github_repo),
                         synthetic=args.synthetic)
    Path(args.output).write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    commits = {c["sha"]: c for c in extraction["commits"]}
    availability = {}
    for e in output["evidence"]:
        availability[e["availability"]] = availability.get(e["availability"], 0) + 1
    print(f"{len(commits)} commits -> {len(output['units'])} change sets, "
          f"{len(output['evidence'])} evidence records -> {args.output}")
    print("Evidence availability: " + ", ".join(f"{n} {k}" for k, n in sorted(availability.items())) + "\n")
    for unit in output["units"]:
        cs = unit["change_set"]
        refs = " ".join(cs["explicit_references"]) or "-"
        members = ", ".join(f"#{commits[m['revision']]['index']} {m['revision'][:7]}" for m in cs["commits"])
        print(f"{cs['id']}  {unit['grouping']['name']:<18}  refs: {refs:<8}  {members}")


if __name__ == "__main__":
    main()
