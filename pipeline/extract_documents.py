"""
Step 1b of the decision-traceability pipeline: extract explicitly selected documents.

Reads repository-relative document paths from a frozen Git revision only (never the
working tree and never mutating the source repository). Each path uses at most three
Git calls (`ls-tree`, `log -1`, `show`) with `-c safe.directory=*`.

Documents that cannot be imported are reported in `not_imported` with one of the fixed
reasons (`not_found`, `not_a_regular_file`, `not_text`, `empty`, `too_large`) instead of
failing the task. Git execution failures raise `GitError`.

Requires only the Python standard library and `git` on PATH.
"""

import re
import subprocess
from pathlib import Path

SPLITTER_NAME = "markdown-sections-v1"
CHUNK_MAX_CHARS = 1200
MAX_DOCUMENT_CHARS = 60000
REGULAR_FILE_MODES = frozenset({"100644", "100755"})
GIT_TIMEOUT_SECONDS = 30

FULL_REVISION = re.compile(r"^[a-f0-9]{40}$|^[a-f0-9]{64}$")
_LINE_RE = re.compile(r"[^\r\n]+(?:\r\n|\n|\r)?|(?:\r\n|\n|\r)")
_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|[ \t]*)$")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


class GitError(Exception):
    """Git failed while reading a frozen revision from the source repository."""


def describe_splitter(max_chunk_chars=CHUNK_MAX_CHARS, max_document_chars=MAX_DOCUMENT_CHARS):
    """Canonical splitter description included in document unit IDs."""
    return {
        "name": SPLITTER_NAME,
        "max_chunk_chars": max_chunk_chars,
        "max_document_chars": max_document_chars,
    }


def split_lines(text):
    """Split text into lines preserving exact line endings (only LF, CRLF, CR)."""
    if not text:
        return []
    return _LINE_RE.findall(text)


def fence_open(line):
    """Return (char, length) if `line` (without line ending) opens a fenced code block."""
    match = _FENCE_OPEN_RE.match(line)
    if not match:
        return None
    marker, info = match.group(1), match.group(2)
    if marker[0] == "`" and "`" in info:
        return None
    return marker[0], len(marker)


def is_fence_close(line, fence_char, fence_len):
    """Return True if `line` (without line ending) closes an open fenced code block."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3:
        return False
    count = 0
    while count < len(stripped) and stripped[count] == fence_char:
        count += 1
    if count < fence_len:
        return False
    return stripped[count:].strip(" \t") == ""


def parse_heading(line):
    """Return heading text (possibly empty string) for a Markdown ATX heading, or None."""
    match = _HEADING_RE.match(line)
    if not match:
        return None
    body = (match.group(2) or "").strip()
    body = re.sub(r"[ \t]+#+$", "", body).strip()
    return body


def is_heading(line):
    """Return True if `line` (without line ending) is a Markdown ATX heading (# to ######)."""
    return parse_heading(line) is not None


def split_document(text, max_chunk_chars=CHUNK_MAX_CHARS):
    """Split a document into contiguous chunks at Markdown headings and line boundaries.

    Returns a list of dicts: {"heading": str | None, "lines": [start, end], "content": str}.
    Lines are 1-based inclusive. Joining `content` across all chunks equals `text` exactly.
    """
    raw_lines = split_lines(text)
    if not raw_lines:
        return []

    sections = []
    fence = None
    current = None
    for line_no, raw_line in enumerate(raw_lines, start=1):
        clean = raw_line.rstrip("\r\n")
        if fence is not None:
            if is_fence_close(clean, fence[0], fence[1]):
                fence = None
        else:
            opened = fence_open(clean)
            if opened is not None:
                fence = opened
            else:
                parsed = parse_heading(clean)
                if parsed is not None:
                    if current is not None:
                        sections.append(current)
                    current = {"heading": parsed or None, "start": line_no, "lines": [raw_line]}
                    continue
        if current is None:
            current = {"heading": None, "start": line_no, "lines": [raw_line]}
        else:
            current["lines"].append(raw_line)
    if current is not None:
        sections.append(current)

    # Split oversized sections at line boundaries; keep a single oversized line intact.
    pieces = []
    for sec in sections:
        piece_lines = []
        piece_start = sec["start"]
        piece_len = 0
        for offset, raw_line in enumerate(sec["lines"]):
            line_no = sec["start"] + offset
            if piece_lines and piece_len + len(raw_line) > max_chunk_chars:
                pieces.append({
                    "heading": sec["heading"],
                    "start": piece_start,
                    "end": line_no - 1,
                    "lines": piece_lines,
                    "length": piece_len,
                })
                piece_lines = [raw_line]
                piece_start = line_no
                piece_len = len(raw_line)
            else:
                piece_lines.append(raw_line)
                piece_len += len(raw_line)
        if piece_lines:
            pieces.append({
                "heading": sec["heading"],
                "start": piece_start,
                "end": sec["start"] + len(sec["lines"]) - 1,
                "lines": piece_lines,
                "length": piece_len,
            })

    # Merge adjacent small pieces while staying within max_chunk_chars.
    merged = []
    for piece in pieces:
        if merged and merged[-1]["length"] + piece["length"] <= max_chunk_chars:
            prev = merged[-1]
            prev["lines"].extend(piece["lines"])
            prev["end"] = piece["end"]
            prev["length"] += piece["length"]
            if prev["heading"] is None and piece["heading"] is not None:
                prev["heading"] = piece["heading"]
        else:
            merged.append({
                "heading": piece["heading"],
                "start": piece["start"],
                "end": piece["end"],
                "lines": list(piece["lines"]),
                "length": piece["length"],
            })

    # Merge any blank-only chunk into an adjacent chunk so every chunk carries content.
    chunks = []
    pending_blank = None
    for item in merged:
        content = "".join(item["lines"])
        if not content.strip():
            if chunks:
                chunks[-1]["content"] += content
                chunks[-1]["lines"][1] = item["end"]
            elif pending_blank is None:
                pending_blank = {"start": item["start"], "end": item["end"], "content": content}
            else:
                pending_blank["content"] += content
                pending_blank["end"] = item["end"]
        else:
            if pending_blank is not None:
                content = pending_blank["content"] + content
                start = pending_blank["start"]
                pending_blank = None
            else:
                start = item["start"]
            chunks.append({
                "heading": item["heading"],
                "lines": [start, item["end"]],
                "content": content,
            })
    if pending_blank is not None:
        chunks.append({
            "heading": None,
            "lines": [pending_blank["start"], pending_blank["end"]],
            "content": pending_blank["content"],
        })
    return chunks


def _git_bytes(repo, *args, timeout=GIT_TIMEOUT_SECONDS):
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "-c", "safe.directory=*", *args],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"Git could not run {args[0]} on the source repository.") from exc
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(f"git {args[0]} failed: {stderr or f'exit {result.returncode}'}")
    return result.stdout


def extract_document(repo, target_revision, path, max_chunk_chars=CHUNK_MAX_CHARS,
                     max_document_chars=MAX_DOCUMENT_CHARS):
    """Read and split one document at `target_revision`.

    Returns (imported_dict, None) on success, or (None, {"path": path, "reason": ...})
    when the document cannot be imported. Raises GitError on Git failures.
    """
    repo = Path(repo)
    tree_out = _git_bytes(repo, "ls-tree", "-z", target_revision, "--", path)
    entries = [entry for entry in tree_out.split(b"\0") if entry]
    if not entries:
        return None, {"path": path, "reason": "not_found"}
    if len(entries) != 1 or b"\t" not in entries[0]:
        return None, {"path": path, "reason": "not_a_regular_file"}
    meta_bytes, entry_path_bytes = entries[0].split(b"\t", 1)
    meta_parts = meta_bytes.decode("ascii", errors="replace").split(" ")
    if len(meta_parts) != 3:
        raise GitError(f"Unexpected git ls-tree output for {path}")
    mode, obj_type, _obj_hash = meta_parts
    if entry_path_bytes != path.encode("utf-8") or obj_type != "blob" or mode not in REGULAR_FILE_MODES:
        return None, {"path": path, "reason": "not_a_regular_file"}

    log_out = _git_bytes(repo, "log", "-1", "--format=%H%x1f%aI", target_revision, "--", f":(literal){path}")
    log_text = log_out.decode("utf-8", errors="strict").strip()
    if "\x1f" not in log_text:
        raise GitError(f"Could not determine last modifying commit for {path}")
    revision, source_time = log_text.split("\x1f", 1)
    if not FULL_REVISION.fullmatch(revision) or not source_time:
        raise GitError(f"Invalid commit metadata for {path}")

    raw = _git_bytes(repo, "show", f"{target_revision}:{path}")
    if b"\x00" in raw:
        return None, {"path": path, "reason": "not_text"}
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, {"path": path, "reason": "not_text"}

    if not text.strip():
        return None, {"path": path, "reason": "empty"}
    if len(text) > max_document_chars:
        return None, {"path": path, "reason": "too_large"}

    chunks = split_document(text, max_chunk_chars=max_chunk_chars)
    return {
        "path": path,
        "revision": revision,
        "source_time": source_time,
        "chunks": chunks,
    }, None


def extract_documents(repo, target_revision, paths, max_chunk_chars=CHUNK_MAX_CHARS,
                      max_document_chars=MAX_DOCUMENT_CHARS):
    """Extract all selected document paths at `target_revision`."""
    selected = list(paths)
    imported = []
    not_imported = []
    for path in selected:
        doc, skipped = extract_document(
            repo,
            target_revision,
            path,
            max_chunk_chars=max_chunk_chars,
            max_document_chars=max_document_chars,
        )
        if doc is not None:
            imported.append(doc)
        else:
            not_imported.append(skipped)
    return {
        "selected": selected,
        "splitter": describe_splitter(max_chunk_chars, max_document_chars),
        "imported": imported,
        "not_imported": not_imported,
    }
