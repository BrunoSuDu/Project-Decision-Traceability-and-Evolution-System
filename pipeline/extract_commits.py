"""
Step 1 of the decision-traceability pipeline: extract commit history.

Walks a Git repository's commits from oldest to newest and saves, for each one:
  - metadata (sha, author, date, message, parents)
  - every changed file with its status (added / modified / deleted / renamed)
  - whether the file is binary (e.g. a model file)
  - the isolated diff for that file only, trimmed to a maximum number of lines

It also reports "file lifecycles": files that were added and later deleted.
These are observations, not proof that a decision was reversed or why it changed.

Usage:
    python extract_commits.py /path/to/repo -o commits.json
    python extract_commits.py /path/to/repo -o commits.json --max-diff-lines 150

Requires only Python 3.8+ and git on the PATH. No extra packages.
"""

import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

# Git's well-known hash for the empty tree: lets the first commit be
# compared against "nothing", so its diff is simply "these files were added".
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

# Files whose diffs are noise for understanding decisions.
# Their status (added/modified/deleted) is still recorded; only the diff is skipped.
DEFAULT_SKIP_DIFF = [
    "*.lock", "package-lock.json", "poetry.lock", "uv.lock",
    "*.min.js", "*.min.css", "*.map",
]

STATUS_NAMES = {"A": "added", "M": "modified", "D": "deleted",
                "R": "renamed", "C": "copied", "T": "type_changed"}


def git(repo, *args):
    """Run a git command in `repo` and return its stdout as text."""
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout


def list_commits_with_parents(repo, branch):
    """All (sha, parents) reachable from `branch`, oldest first, in one git call."""
    out = git(repo, "rev-list", "--reverse", "--parents", branch)
    result = []
    for line in out.splitlines():
        if not line:
            continue
        parts = line.split()
        result.append((parts[0], parts[1:]))
    return result


def list_commits(repo, branch):
    """All commits reachable from `branch`, oldest first."""
    return [sha for sha, _ in list_commits_with_parents(repo, branch)]


def commit_metadata(repo, sha):
    # \x1f separates fields; the full message comes last so it may contain anything.
    fmt = "%H%x1f%P%x1f%an%x1f%aI%x1f%B"
    raw = git(repo, "show", "-s", f"--format={fmt}", sha)
    full_sha, parents, author, date, message = raw.split("\x1f", 4)
    return {
        "sha": full_sha,
        "short_sha": full_sha[:7],
        "parents": parents.split(),
        "author": author,
        "date": date,
        "message": message.strip(),
    }


def changed_files(repo, base, sha):
    """List of (status, old_path, new_path) between base and sha, with rename detection."""
    # NUL delimiters preserve Unicode paths instead of Git's quoted notation.
    out = git(repo, "diff", "-M", "--name-status", "-z", base, sha)
    fields = iter(out.rstrip("\0").split("\0") if out else [])
    files = []
    for status in fields:
        code = status[0]  # R100 -> R
        old_path = next(fields)
        if code in ("R", "C"):
            files.append((code, old_path, next(fields)))
        else:
            files.append((code, old_path, old_path))
    return files


def file_diff(repo, base, sha, old_path, new_path, max_lines):
    """The isolated diff of one file, trimmed, plus line counts and a binary flag."""
    paths = [old_path] if old_path == new_path else [old_path, new_path]
    raw = git(repo, "diff", "-M", "--unified=3", base, sha, "--", *paths)
    lines = raw.splitlines()

    binary = any(l.startswith("Binary files") for l in lines)
    # Drop the header lines (diff --git, index, ---, +++); keep hunks only.
    body = [l for l in lines if not l.startswith(("diff --git", "index ", "--- ", "+++ ",
                                                   "similarity index", "rename from",
                                                   "rename to", "new file mode",
                                                   "deleted file mode"))]
    additions = sum(1 for l in body if l.startswith("+"))
    deletions = sum(1 for l in body if l.startswith("-"))

    truncated = len(body) > max_lines
    if truncated:
        body = body[:max_lines] + [f"... [{len(body) - max_lines} more lines truncated]"]

    return {
        "binary": binary,
        "additions": additions,
        "deletions": deletions,
        "truncated": truncated,
        "diff": None if binary else "\n".join(body),
    }


def should_skip_diff(path, patterns):
    name = Path(path).name
    return any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(path, p) for p in patterns)


def extract_commit(repo, sha, index, max_lines, skip_patterns):
    """Extract metadata and per-file diffs for one commit."""
    meta = commit_metadata(repo, sha)
    # Compare with the first parent; the root commit is compared with the empty tree.
    base = meta["parents"][0] if meta["parents"] else EMPTY_TREE

    files = []
    for code, old_path, new_path in changed_files(repo, base, sha):
        entry = {
            "path": new_path,
            "status": STATUS_NAMES.get(code, code),
        }
        if old_path != new_path:
            entry["old_path"] = old_path
        if should_skip_diff(new_path, skip_patterns):
            entry.update({"binary": False, "diff": None, "diff_skipped": True})
        else:
            entry.update(file_diff(repo, base, sha, old_path, new_path, max_lines))
        files.append(entry)

    return {"index": index, **meta, "is_root": not meta["parents"],
            "is_merge": len(meta["parents"]) > 1, "files": files}


def extract(repo, branch, max_lines, skip_patterns, on_commit=None):
    commits = []
    for index, (sha, _parents) in enumerate(list_commits_with_parents(repo, branch), start=1):
        commit = extract_commit(repo, sha, index, max_lines, skip_patterns)
        commits.append(commit)
        if on_commit is not None:
            on_commit(commit)
    return commits


def file_lifecycles(commits):
    """Files that were added in one commit and deleted in a later one."""
    added_at, events = {}, []
    for c in commits:
        for f in c["files"]:
            if f["status"] == "added":
                added_at[f["path"]] = c
            elif f["status"] == "deleted" and f["path"] in added_at:
                a = added_at.pop(f["path"])
                events.append({
                    "path": f["path"],
                    "binary": f.get("binary", False),
                    "added_in": {"index": a["index"], "sha": a["short_sha"], "message": a["message"]},
                    "deleted_in": {"index": c["index"], "sha": c["short_sha"], "message": c["message"]},
                })
    return events


def extraction_settings(max_lines, skip_patterns):
    """Settings dict that shaped the captured diffs."""
    return {"max_diff_lines": max_lines, "skip_diff_patterns": list(skip_patterns),
            "diff_base": "first_parent", "source_time": "author_date"}


def export_document(repo, branch, commits, max_lines, skip_patterns):
    """The JSON export, including the settings that shaped the captured diffs."""
    return {"repo": str(repo), "branch": branch,
            "head_revision": commits[-1]["sha"] if commits else None,
            "settings": extraction_settings(max_lines, skip_patterns),
            "commit_count": len(commits),
            "added_then_deleted": file_lifecycles(commits),
            "commits": commits}


def main():
    parser = argparse.ArgumentParser(description="Extract commit history for decision analysis.")
    parser.add_argument("repo", help="path to a local git repository (clone it first)")
    parser.add_argument("-o", "--output", default="commits.json", help="output JSON file")
    parser.add_argument("-b", "--branch", default="HEAD", help="branch or ref to walk (default: HEAD)")
    parser.add_argument("--max-diff-lines", type=int, default=200,
                        help="maximum diff lines kept per file (default: 200)")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    commits = extract(repo, args.branch, args.max_diff_lines, DEFAULT_SKIP_DIFF)
    output = export_document(repo, args.branch, commits, args.max_diff_lines, DEFAULT_SKIP_DIFF)
    lifecycles = output["added_then_deleted"]
    Path(args.output).write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    # Short human-readable summary
    print(f"Extracted {len(commits)} commits -> {args.output}\n")
    for c in commits:
        counts = {}
        for f in c["files"]:
            counts[f["status"]] = counts.get(f["status"], 0) + 1
        summary = ", ".join(f"{n} {s}" for s, n in counts.items()) or "no file changes"
        first_line = c["message"].splitlines()[0] if c["message"] else ""
        print(f"{c['index']:>3}  {c['short_sha']}  {first_line[:55]:<55}  [{summary}]")

    if lifecycles:
        print("\nFile lifecycle observations (reasons require source evidence):")
        for e in lifecycles:
            kind = " (binary)" if e["binary"] else ""
            print(f"  {e['path']}{kind}: added in #{e['added_in']['index']} {e['added_in']['sha']}, "
                  f"deleted in #{e['deleted_in']['index']} {e['deleted_in']['sha']} "
                  f"(\"{e['deleted_in']['message'].splitlines()[0]}\")")


if __name__ == "__main__":
    main()
