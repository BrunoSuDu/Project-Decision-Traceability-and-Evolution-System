"""
Step 3 of the decision-traceability pipeline: propose decision candidates with an LLM.

Works in small steps so that a small local model (about 4 GB VRAM) can cope:
  1. file step:   a short summary of each text diff, plus any sentence in it that
                  states a reason; binary/skipped/missing files get a fixed note and
                  are never sent to the model
  2. commit step: a summary of each commit from its message and file summaries
  3. group step:  zero or more decision candidates for the whole change set

Summaries are generated working material, never evidence. Candidates may cite only
the change set's captured text evidence, and a "documented" reason must quote text that
appears verbatim in a cited text evidence record. Anything else fails the unit.

Successful units become AnalysisInput records (B's proposed contract 0.1). Failed
units are reported with an error code and the raw model output, never as an empty
result; an empty candidate list is a valid, successful zero result.

Usage:
    python analyze_units.py units.json -o analyses.json
    python analyze_units.py units.json --model qwen3.5:4b-q4_K_M --ollama-url http://localhost:11434

Requires only Python 3.8+ and, for real use, a reachable Ollama server.
"""

import argparse
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_units import KEY_ALGORITHM, canonical_digest, input_digest  # noqa: E402
from extract_documents import (  # noqa: E402
    CHUNK_MAX_CHARS,
    SPLITTER_NAME,
    fence_open,
    is_fence_close,
    is_heading,
    split_lines,
)

PROMPT_VERSION = "a-prompts-v1.1"
ANALYSER_VERSION = "a-analyser-0.2"
DOCUMENT_GROUPING_NAME = "selected-document"
DOCUMENT_PROMPT_VERSION = "a-document-prompts-v1"
DOCUMENT_ANALYSER_VERSION = "a-document-analyser-0.1"
DOCUMENT_PART_MAX_CHARS = 12000
DEFAULT_MODEL = "qwen3.5:4b-q4_K_M"
MIN_QUOTE_CHARS = 12
TEXT_AVAILABILITY = {"available", "truncated"}


class AnalysisFailure(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class ProviderUnavailable(Exception):
    """No usable response: connection refused, timeout or server-side error."""


class ProviderTimeout(ProviderUnavailable):
    """Timed out waiting for the provider to answer (eligible for a single worker retry)."""


class ProviderError(Exception):
    """The provider answered with an error, e.g. an unknown model."""


class PromptTooLarge(ProviderError):
    """The prompt would not fit the configured context window."""


class OutputLimitReached(ProviderError):
    """The provider stopped because it reached the output token limit (done_reason == 'length')."""


# --- Providers ------------------------------------------------------------------------
#
# A provider has describe() -> configuration dict (strings only, used in the config
# digest) and generate(step, prompt, schema) -> (text or None, actual model or None).

SYSTEM_PROMPT = ("You analyse the history of a software repository for a decision-traceability tool. "
                 "Use only the text you are given. Never guess why something was done. "
                 "Answer with JSON only.")


class FakeProvider:
    """Scripted provider for tests: answer(step, prompt) returns text, None or an exception."""

    name = "fake"

    def __init__(self, answer, model="fake-model"):
        self.answer, self.model, self.calls = answer, model, []

    def describe(self):
        return {"provider": self.name, "requested_model": self.model, "options": {}}

    def generate(self, step, prompt, schema):
        self.calls.append((step, prompt))
        result = self.answer(step, prompt)
        if isinstance(result, Exception):
            raise result
        return result, self.model


def http_post_json(url, body, timeout):
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        detail = error.read(500).decode("utf-8", "replace")
        if error.code >= 500:
            raise ProviderUnavailable(f"HTTP {error.code}: {detail}") from error
        raise ProviderError(f"HTTP {error.code}: {detail}") from error
    except (socket.timeout, TimeoutError) as error:
        raise ProviderTimeout(f"Timed out waiting for {url} after {timeout}s: {error}") from error
    except urllib.error.URLError as error:
        if isinstance(error.reason, (socket.timeout, TimeoutError)):
            raise ProviderTimeout(f"Timed out waiting for {url} after {timeout}s: {error.reason}") from error
        raise ProviderUnavailable(f"No response from {url}: {error}") from error
    except ConnectionError as error:
        raise ProviderUnavailable(f"No response from {url}: {error}") from error
    try:
        return json.loads(raw)
    except ValueError as error:
        raise ProviderError("The provider returned a body that is not JSON") from error


class OllamaProvider:
    """Ollama /api/chat with a JSON schema as the output format, temperature 0 and a fixed seed."""

    name = "ollama"

    def __init__(self, model=DEFAULT_MODEL, base_url="http://localhost:11434", timeout=300,
                 num_ctx=8192, seed=42, transport=http_post_json, system_prompt=SYSTEM_PROMPT,
                 think=False, num_predict=None, keep_alive=None, max_output_tokens=None):
        self.model, self.base_url, self.timeout = model, base_url.rstrip("/"), timeout
        self.num_ctx, self.seed, self.transport = num_ctx, seed, transport
        self.system_prompt, self.think, self.num_predict = system_prompt, think, num_predict
        self.keep_alive, self.max_output_tokens = keep_alive, max_output_tokens

    def describe(self):
        # Numbers are strings so the configuration digest does not depend on float formatting.
        # Operational guards (timeout, keep_alive, max_output_tokens) are deliberately excluded:
        # they control whether a call finishes, not the result of a completed call (any output
        # truncated at max_output_tokens raises OutputLimitReached and is never saved).
        options = {"temperature": "0", "seed": str(self.seed),
                   "num_ctx": str(self.num_ctx), "think": "true" if self.think else "false"}
        if self.num_predict:  # only answers set it, so analysis config digests are unchanged
            options["num_predict"] = str(self.num_predict)
        return {"provider": self.name, "requested_model": self.model, "options": options}

    def generate(self, step, prompt, schema):
        # Ollama silently drops text beyond num_ctx; refuse instead (about 3 characters per token).
        if (len(self.system_prompt) + len(prompt)) / 3 > self.num_ctx * 0.8:
            raise PromptTooLarge(f"A {len(prompt)}-character {step} prompt may not fit num_ctx={self.num_ctx}")
        predict = self.num_predict if self.num_predict is not None else self.max_output_tokens
        options = {"temperature": 0, "seed": self.seed, "num_ctx": self.num_ctx}
        if predict:
            options["num_predict"] = predict
        body = {"model": self.model, "stream": False, "think": self.think, "format": schema,
                "messages": [{"role": "system", "content": self.system_prompt},
                             {"role": "user", "content": prompt}],
                "options": options}
        if self.keep_alive is not None:
            body["keep_alive"] = self.keep_alive
        reply = self.transport(f"{self.base_url}/api/chat", body, self.timeout)
        if reply.get("error"):
            raise ProviderError(str(reply["error"]))
        if reply.get("done_reason") == "length":
            raise OutputLimitReached(
                f"The {step} step reached the output token limit (done_reason=length); truncated output was discarded"
            )
        return (reply.get("message") or {}).get("content"), reply.get("model")


# --- Prompts and output schemas ------------------------------------------------------------

FILE_SCHEMA = {"type": "object", "required": ["summary", "stated_reasons"],
               "properties": {"summary": {"type": "string"},
                              "stated_reasons": {"type": "array", "items": {"type": "string"}}}}
COMMIT_SCHEMA = {"type": "object", "required": ["summary"], "properties": {"summary": {"type": "string"}}}
REASON_SCHEMA = {"type": "object", "required": ["status", "text", "quote", "evidence_ids"],
                 "properties": {"status": {"enum": ["documented", "unknown"]},
                                "text": {"type": ["string", "null"]},
                                "quote": {"type": ["string", "null"]},
                                "evidence_ids": {"type": "array", "items": {"type": "string"}}}}
GROUP_SCHEMA = {"type": "object", "required": ["candidates"], "properties": {"candidates": {
    "type": "array", "items": {"type": "object", "required": ["title", "description", "evidence_ids", "reason"],
                               "properties": {"title": {"type": "string"},
                                              "description": {"type": "string"},
                                              "evidence_ids": {"type": "array", "items": {"type": "string"}},
                                              "reason": REASON_SCHEMA}}}}}


def file_prompt(record):
    locator = record["locator"]
    lines = [f"Summarise this change to one file in one or two plain sentences: what changed, not why.",
             "Also copy into stated_reasons any sentence from the diff that explicitly says why "
             "(for example with 'because', 'so that', 'to avoid'), word for word. Usually there is none: use [].",
             "", f"File: {locator['path']} ({locator['status']})"]
    if record["availability"] == "truncated":
        lines.append(f"Note: {record['limitation']}")
    lines += ["Diff (lines starting with + were added, - were removed):", record["content"]]
    return "\n".join(lines)


def commit_prompt(message, notes):
    lines = ["Summarise this commit in two or three plain sentences: what changed. "
             "Mention why only if the commit message says why.", "",
             f"Commit message [{message['id']}]:", message["content"] or "(empty)", "", "File changes:"]
    lines += [f"- [{evidence_id}] {text}" for evidence_id, text in notes] or ["- (no file changes)"]
    return "\n".join(lines)


def group_prompt(evidence, messages, commit_summaries, quotes):
    lines = [
        "Decide whether this change set records any project decisions.",
        "A decision is a deliberate choice about the project's design, tools, structure or behaviour, "
        "such as adopting a library, changing the architecture or adding a CI step. Typo fixes, "
        "formatting and small corrections are usually not decisions. Returning no candidates is fine.",
        "",
        "For each candidate give a title, a plain description of what was decided, the evidence_ids "
        "that show the change, and a reason:",
        "- status \"documented\" only if the source text below states why. Copy the exact words into "
        "\"quote\", put a short explanation in \"text\" and list the evidence_ids that contain the quote.",
        "- otherwise status \"unknown\" with text null, quote null and evidence_ids [].",
        "Words such as 'fix' or 'corrected mistake' say what happened, not why. Never infer a reason "
        "from what the change does.",
        "",
        "Evidence you may cite:",
    ]
    for record in evidence:
        if not citable_text(record):
            continue
        if record["kind"] == "commit_message":
            lines.append(f"- {record['id']}: commit message of {record['revision'][:7]}")
        else:
            lines.append(f"- {record['id']}: diff of {record['locator']['path']} "
                         f"({record['locator']['status']}, {record['availability']})")
    lines += ["Unavailable files remain part of the change set, but their evidence IDs "
              "cannot be cited. For a binary, skipped or missing file, cite an original "
              "commit message that supports the candidate, or return no candidate."]
    lines += ["", "Source text of the commit messages:"]
    for record in messages:
        lines += [f"[{record['id']}]", record["content"] or "(empty)"]
    if quotes:
        lines += ["", "Sentences quoted word for word from the diffs:"]
        lines += [f"- [{evidence_id}] \"{quote}\"" for evidence_id, quote in quotes]
    lines += ["", "Generated commit summaries (help only; not evidence, never quote them):"]
    lines += [f"- {revision[:7]}: {summary}" for revision, summary in commit_summaries]
    return "\n".join(lines)


def document_part_schema(selectable_lines):
    line_item = {"type": "integer", "enum": list(selectable_lines)}
    return {
        "type": "object",
        "required": ["candidates"],
        "properties": {
            "candidates": {
                "type": "array",
                "maxItems": 8,
                "items": {
                    "type": "object",
                    "required": ["title", "description", "decision_lines", "reason_lines"],
                    "properties": {
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                        "decision_lines": {
                            "type": "array",
                            "minItems": 1,
                            "maxItems": 6,
                            "items": line_item,
                        },
                        "reason_lines": {
                            "type": "array",
                            "minItems": 0,
                            "maxItems": 4,
                            "items": line_item,
                        },
                    },
                },
            }
        },
    }


def document_part_prompt(path, rendered_lines):
    body = "\n".join(rendered_lines)
    return (
        "Find the project decisions that this document records as made.\n"
        "A decision is a deliberate choice about the project's design, tools, structure or behaviour "
        "that the document says was taken. These are not decisions: instructions, steps, templates, "
        "test results, status notes, open questions, and alternatives that were only considered or "
        "rejected. Returning no candidates is fine.\n"
        "Lines you may select start with [number]. Headings, tables, code and blank lines are context "
        "only and have no number. For each candidate give:\n"
        "- title: short, naming the choice; description: what was decided, in plain words\n"
        "- decision_lines: numbers of the lines that state the choice\n"
        "- reason_lines: numbers of the lines that explicitly say why that choice was made, or [] if "
        "no line says why. A line that says why another option was rejected is not a reason. Never "
        "infer a reason.\n"
        "Merge lines about the same choice into one candidate.\n\n"
        f"Document: {path}\n\n"
        f"{body}"
    )


# --- Validation ------------------------------------------------------------------------------

def citable_text(record):
    """Only captured text can support a citation accepted by B's storage service."""
    return record["availability"] in TEXT_AVAILABILITY and isinstance(record["content"], str)


def _normalise(text):
    return " ".join(text.split()).casefold()


def _searchable(record):
    """Normalised content, also with diff +/- prefixes removed so quoted lines still match."""
    content = record["content"] or ""
    unprefixed = "\n".join(line[1:] if line[:1] in "+- " else line for line in content.split("\n"))
    return _normalise(content), _normalise(unprefixed)


def quote_supported(quote, records):
    if not isinstance(quote, str) or len(quote.strip()) < MIN_QUOTE_CHARS:
        return False
    wanted = _normalise(quote)
    return any(wanted in variant for r in records if r["availability"] in TEXT_AVAILABILITY
               for variant in _searchable(r))


def parse_json_object(text, step):
    if text is None or not text.strip():
        raise AnalysisFailure("no_output", f"The {step} step returned no output")
    try:
        value = json.loads(text)
    except ValueError:
        raise AnalysisFailure("invalid_output", f"The {step} step did not return valid JSON") from None
    if not isinstance(value, dict):
        raise AnalysisFailure("invalid_output", f"The {step} step did not return a JSON object")
    return value


def _string(value, field, limit, step):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise AnalysisFailure("invalid_output", f"The {step} step gave an empty or oversized {field}")
    return value.strip()


def _ids(value, field, allowed):
    if not isinstance(value, list) or not all(isinstance(i, str) for i in value) or len(value) > 100:
        raise AnalysisFailure("invalid_output", f"{field} must be a list of evidence IDs")
    unknown = [i for i in value if i not in allowed]
    if unknown:
        raise AnalysisFailure("invalid_citation", f"{field} cites evidence outside this change set: {unknown}")
    return list(dict.fromkeys(value))


def validate_candidates(data, evidence_by_id):
    """Check the group step's answer and return candidates in B's Proposal shape."""
    candidates = data.get("candidates")
    if not isinstance(candidates, list):
        raise AnalysisFailure("invalid_output", "The group step did not return a candidates list")
    proposals = []
    for number, item in enumerate(candidates, start=1):
        reason = item.get("reason") if isinstance(item, dict) else None
        if not isinstance(reason, dict):
            raise AnalysisFailure("invalid_output", f"Candidate {number} has no reason object")
        evidence_ids = _ids(item.get("evidence_ids"), f"Candidate {number} evidence_ids", evidence_by_id)
        if not evidence_ids:
            raise AnalysisFailure("invalid_citation", f"Candidate {number} cites no evidence")
        reason_ids = _ids(reason.get("evidence_ids", []), f"Candidate {number} reason evidence_ids",
                          evidence_by_id)
        unavailable = [i for i in evidence_ids + reason_ids if not citable_text(evidence_by_id[i])]
        if unavailable:
            raise AnalysisFailure("unavailable_citation", f"Candidate {number} cites evidence without "
                                  f"captured available text: {sorted(set(unavailable))}")
        text = reason.get("text")
        text = text.strip() or None if isinstance(text, str) else text
        status = reason.get("status")
        if status == "unknown":
            if text is not None:
                raise AnalysisFailure("invalid_output", f"Candidate {number}: an unknown reason must have no text")
        elif status == "documented":
            text = _string(text, "reason text", 20000, "group")
            cited = [evidence_by_id[i] for i in reason_ids]
            if not quote_supported(reason.get("quote"), cited):
                raise AnalysisFailure("unsupported_reason", f"Candidate {number}: the documented reason's quote "
                                      "does not appear in the text of the evidence it cites")
        else:
            raise AnalysisFailure("invalid_output", f"Candidate {number}: reason status must be documented or unknown")
        proposals.append({
            "title": _string(item.get("title"), "title", 240, "group"),
            "description": _string(item.get("description"), "description", 20000, "group"),
            "reason": {"text": text, "evidence_ids": reason_ids, "status": status},
            "evidence_ids": evidence_ids,
        })
    return proposals


# --- Analysis --------------------------------------------------------------------------------

def is_document_unit(unit):
    """Return True when `unit` represents an explicitly selected document."""
    return isinstance(unit, dict) and (unit.get("grouping") or {}).get("name") == DOCUMENT_GROUPING_NAME


def requested_configuration(provider, units_doc, unit=None):
    """Requested analysis configuration shared by analyse_unit() and pipeline_bridge."""
    if is_document_unit(unit):
        return {
            **provider.describe(),
            "actual_model": None,
            "prompt_version": DOCUMENT_PROMPT_VERSION,
            "analyser_version": DOCUMENT_ANALYSER_VERSION,
            "grouping": unit["grouping"],
            "extraction_settings": {
                "splitter": SPLITTER_NAME,
                "max_chunk_chars": CHUNK_MAX_CHARS,
                "max_part_chars": DOCUMENT_PART_MAX_CHARS,
            },
        }
    return {
        **provider.describe(),
        "actual_model": None,
        "prompt_version": PROMPT_VERSION,
        "analyser_version": ANALYSER_VERSION,
        "grouping": units_doc.get("grouping"),
        "extraction_settings": units_doc.get("extraction_settings"),
    }


def _line_numbers(value, field, allowed, require_nonempty=False):
    if not isinstance(value, list):
        raise AnalysisFailure("invalid_output", f"{field} must be a list of line numbers")
    invalid = [n for n in value if isinstance(n, bool) or not isinstance(n, int) or n not in allowed]
    if invalid:
        raise AnalysisFailure("invalid_citation", f"{field} cites invalid or unselectable line(s): {invalid}")
    deduped = list(dict.fromkeys(value))
    if require_nonempty and not deduped:
        raise AnalysisFailure("invalid_citation", f"{field} must cite at least one selectable line")
    return deduped


def _document_parts(evidence, max_part_chars=DOCUMENT_PART_MAX_CHARS):
    """Annotate lines across chunks (tracking code fences) and group into parts."""
    annotated_chunks = []
    fence = None
    for record in evidence:
        if not citable_text(record):
            raise AnalysisFailure("unavailable_citation", f"Document evidence {record['id']} has no captured text")
        locator = record.get("locator") or {}
        line_range = locator.get("lines")
        if not isinstance(line_range, list) or len(line_range) != 2:
            raise AnalysisFailure("input_mismatch", f"Document evidence {record['id']} is missing line numbers")
        start_line, end_line = line_range
        raw_lines = split_lines(record["content"])
        if len(raw_lines) != end_line - start_line + 1:
            raise AnalysisFailure("input_mismatch",
                                  f"Document evidence {record['id']} line count does not match locator")
        entries = []
        for offset, raw_line in enumerate(raw_lines):
            line_no = start_line + offset
            text = raw_line.rstrip("\r\n")
            if fence is not None:
                selectable = False
                if is_fence_close(text, fence[0], fence[1]):
                    fence = None
            else:
                opened = fence_open(text)
                if opened is not None:
                    fence = opened
                    selectable = False
                elif not text.strip() or is_heading(text) or text.lstrip().startswith("|"):
                    selectable = False
                else:
                    selectable = True
            entries.append({
                "line_no": line_no,
                "text": text,
                "selectable": selectable,
                "evidence_id": record["id"],
            })
        annotated_chunks.append({
            "record": record,
            "path": locator.get("path") or record["id"],
            "start": start_line,
            "end": end_line,
            "chars": len(record["content"]),
            "entries": entries,
        })

    parts = []
    current = []
    current_chars = 0
    for chunk in annotated_chunks:
        if current and current_chars + chunk["chars"] > max_part_chars:
            parts.append(current)
            current = [chunk]
            current_chars = chunk["chars"]
        else:
            current.append(chunk)
            current_chars += chunk["chars"]
    if current:
        parts.append(current)
    return parts


def analysis_identity(change_set, evidence, configuration):
    """Input, configuration and analysis keys (b-canonical-json-v1; provisional)."""
    digest = input_digest(change_set, evidence)
    if digest != change_set["input_digest"]:
        raise AnalysisFailure("input_mismatch", "The change set's input_digest does not match its evidence")
    config_digest = canonical_digest({"algorithm": KEY_ALGORITHM, "configuration":
                                      {k: v for k, v in configuration.items() if k != "actual_model"}})
    return {"key_algorithm": KEY_ALGORITHM, "input_digest": digest, "config_digest": config_digest,
            "analysis_key": canonical_digest({"algorithm": KEY_ALGORITHM, "input_digest": digest,
                                              "config_digest": config_digest})}


class UnitAnalysis:
    """Runs the three steps for one change set, logging every raw model answer."""

    def __init__(self, provider, unit, evidence):
        self.provider, self.unit, self.evidence = provider, unit, evidence
        self.steps, self.models = [], set()

    def ask(self, step, target, prompt, schema):
        try:
            text, model = self.provider.generate(step, prompt, schema)
        except PromptTooLarge as error:
            raise AnalysisFailure("input_too_large", str(error)) from None
        except OutputLimitReached as error:
            raise AnalysisFailure("output_limit", str(error)) from None
        except ProviderUnavailable as error:
            raise AnalysisFailure("provider_unavailable", str(error)) from None
        except ProviderError as error:
            raise AnalysisFailure("provider_error", str(error)) from None
        if model:
            self.models.add(model)
        entry = {"step": step, "target": target, "raw": text}
        self.steps.append(entry)
        return parse_json_object(text, step), entry

    def file_note(self, record):
        locator = record["locator"]
        if record["availability"] not in TEXT_AVAILABILITY:
            return f"{locator['path']} {locator['status']} ({record['availability']}, no text)", []
        data, entry = self.ask("file", record["id"], file_prompt(record), FILE_SCHEMA)
        summary = _string(data.get("summary"), "summary", 2000, "file")
        stated = data.get("stated_reasons", [])
        if not isinstance(stated, list):
            raise AnalysisFailure("invalid_output", "stated_reasons must be a list")
        # Intermediate material: unverifiable quotes are dropped here and kept in the log.
        kept = [q for q in stated if quote_supported(q, [record])]
        entry["rejected_quotes"] = [q for q in stated if q not in kept]
        return summary, kept

    def run(self):
        by_commit = {}
        for record in self.evidence:
            by_commit.setdefault(record["revision"], []).append(record)
        messages, summaries, quotes = [], [], []
        for commit in self.unit["change_set"]["commits"]:
            records = by_commit[commit["revision"]]
            message = next(r for r in records if r["kind"] == "commit_message")
            notes = []
            for record in records:
                if record["kind"] == "diff":
                    summary, kept = self.file_note(record)
                    notes.append((record["id"], summary))
                    quotes.extend((record["id"], q) for q in kept)
            data, _ = self.ask("commit", commit["revision"], commit_prompt(message, notes), COMMIT_SCHEMA)
            summaries.append((commit["revision"], _string(data.get("summary"), "summary", 4000, "commit")))
            messages.append(message)
        data, _ = self.ask("group", self.unit["change_set"]["id"],
                           group_prompt(self.evidence, messages, summaries, quotes), GROUP_SCHEMA)
        return validate_candidates(data, {r["id"]: r for r in self.evidence})

    def run_document(self):
        evidence_by_id = {r["id"]: r for r in self.evidence}
        parts = _document_parts(self.evidence)
        proposals = []
        used_decision_lines = set()
        for part in parts:
            path = part[0]["path"]
            start_line = part[0]["start"]
            end_line = part[-1]["end"]
            rendered = []
            line_info = {}
            selectable = []
            for chunk in part:
                for item in chunk["entries"]:
                    line_no = item["line_no"]
                    line_info[line_no] = item
                    if item["selectable"]:
                        selectable.append(line_no)
                        rendered.append(f"[{line_no}] {item['text']}")
                    else:
                        rendered.append(item["text"])
            if not selectable:
                continue
            selectable_set = set(selectable)
            target = f"{path}:{start_line}-{end_line}"
            prompt = document_part_prompt(path, rendered)
            schema = document_part_schema(selectable)
            data, entry = self.ask("document_part", target, prompt, schema)
            raw_candidates = data.get("candidates")
            if not isinstance(raw_candidates, list):
                raise AnalysisFailure("invalid_output", "The document_part step did not return a candidates list")
            converted = []
            dropped = []
            for number, item in enumerate(raw_candidates, start=1):
                if not isinstance(item, dict):
                    raise AnalysisFailure("invalid_output", f"Candidate {number} must be a JSON object")
                decision_lines = _line_numbers(
                    item.get("decision_lines"), f"Candidate {number} decision_lines",
                    selectable_set, require_nonempty=True,
                )
                reason_lines = _line_numbers(
                    item.get("reason_lines"), f"Candidate {number} reason_lines",
                    selectable_set, require_nonempty=False,
                )
                if set(decision_lines).issubset(used_decision_lines):
                    dropped.append(item)
                    continue
                used_decision_lines.update(decision_lines)
                evidence_ids = list(dict.fromkeys(line_info[n]["evidence_id"] for n in decision_lines))
                reason_texts = [line_info[n]["text"] for n in reason_lines]
                if any(len(line.strip()) >= MIN_QUOTE_CHARS for line in reason_texts):
                    longest = max(reason_texts, key=lambda line: len(line.strip()))
                    reason_ids = list(dict.fromkeys(line_info[n]["evidence_id"] for n in reason_lines))
                    reason = {
                        "status": "documented",
                        "text": "\n".join(reason_texts),
                        "quote": longest,
                        "evidence_ids": reason_ids,
                    }
                else:
                    reason = {
                        "status": "unknown",
                        "text": None,
                        "quote": None,
                        "evidence_ids": [],
                    }
                converted.append({
                    "title": item.get("title"),
                    "description": item.get("description"),
                    "evidence_ids": evidence_ids,
                    "reason": reason,
                })
            entry["dropped_candidates"] = dropped
            proposals.extend(validate_candidates({"candidates": converted}, evidence_by_id))
        return proposals


def analyse_unit(provider, units_doc, unit, now=None):
    """Return a completed AnalysisInput result or a failure record for one change set."""
    now = now or (lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    evidence_by_id = {e["id"]: e for e in units_doc["evidence"]}
    change_set = unit["change_set"]
    evidence = [evidence_by_id[i] for i in change_set["evidence_ids"]]
    configuration = requested_configuration(provider, units_doc, unit)
    analysis = UnitAnalysis(provider, unit, evidence)
    try:
        if not units_doc.get("head_revision"):
            raise AnalysisFailure("input_mismatch", "The units file has no analysed head revision")
        keys = analysis_identity(change_set, evidence, configuration)
        candidates = analysis.run_document() if is_document_unit(unit) else analysis.run()
    except AnalysisFailure as failure:
        return {"unit_id": change_set["id"], "status": "failed", "analysed_at": now(),
                "error": {"code": failure.code, "message": str(failure)},
                "analysis_config": configuration, "steps": analysis.steps}
    models = sorted(analysis.models)
    configuration["actual_model"] = models[0] if len(models) == 1 else (models or None)
    return {"unit_id": change_set["id"], "status": "completed", "analysis": {
        "contract_version": "0.1",
        "id": "run-" + keys["analysis_key"][:24],
        "analysis_key": keys["analysis_key"],
        "key_algorithm": keys["key_algorithm"],
        "config_digest": keys["config_digest"],
        "analysed_revision": units_doc["head_revision"],
        "analysed_at": now(),
        "analysis_config": configuration,
        "change_set": change_set,
        "evidence": evidence,
        "candidates": candidates,
        "original_ai_output": json.dumps({"steps": analysis.steps}, ensure_ascii=False),
        "synthetic": units_doc.get("synthetic", False),
    }}


def main():
    parser = argparse.ArgumentParser(description="Propose decision candidates for each change set with Ollama.")
    parser.add_argument("units", help="JSON written by build_units.py")
    parser.add_argument("-o", "--output", default="analyses.json", help="output JSON file")
    parser.add_argument("--model", default=os.environ.get("ANALYZER_MODEL", DEFAULT_MODEL))
    parser.add_argument("--ollama-url", default=os.environ.get("ANALYZER_OLLAMA_URL", "http://localhost:11434"))
    parser.add_argument("--num-ctx", type=int, default=8192, help="context window requested from Ollama")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--timeout", type=int, default=300, help="seconds to wait for each model answer")
    parser.add_argument("--unit", action="append", help="analyse only this change-set ID (repeatable)")
    args = parser.parse_args()

    units_doc = json.loads(Path(args.units).read_text(encoding="utf-8"))
    provider = OllamaProvider(args.model, args.ollama_url, args.timeout, args.num_ctx, args.seed)
    selected = [u for u in units_doc["units"] if not args.unit or u["change_set"]["id"] in args.unit]
    output = analyse_all(provider, units_doc, selected, Path(args.output))
    return 1 if any(r["status"] == "failed" for r in output["results"]) else 0


def analyse_all(provider, units_doc, selected, output_path):
    """Analyse the selected units in order, rewriting output_path after each one."""
    output = {"format": "a-analysis-results", "format_version": "0.1", "repo_id": units_doc["repo_id"],
              "branch": units_doc["branch"], "head_revision": units_doc.get("head_revision"), "results": []}
    for number, unit in enumerate(selected, start=1):
        started = time.monotonic()
        result = analyse_unit(provider, units_doc, unit)
        # Run metadata for this tool; not part of the AnalysisInput record.
        result["elapsed_seconds"] = round(time.monotonic() - started, 1)
        output["results"].append(result)
        # Rewrite after every unit so an interrupted run keeps finished work.
        output_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
        if result["status"] == "completed":
            outcome = f"{len(result['analysis']['candidates'])} candidate(s)"
        else:
            outcome = f"FAILED {result['error']['code']}: {result['error']['message']}"
        print(f"[{number}/{len(selected)}] {unit['change_set']['id']}  {result['elapsed_seconds']:>6}s  {outcome}",
              flush=True)
    failed = sum(r["status"] == "failed" for r in output["results"])
    print(f"\n{len(selected) - failed} completed, {failed} failed -> {output_path}")
    return output


if __name__ == "__main__":
    sys.exit(main())
