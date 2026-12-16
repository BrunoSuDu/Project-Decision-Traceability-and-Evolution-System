"""
A's approved-history answer provider (A-06, FR-06): answer one question with citations.

B's Web/API calls HistoryAnswerer.answer(question, context), where context is B's bounded
snapshot of approved decisions only (review_app.projections.approved_context). This module:

  1. picks the few approved decisions most related to the question (at most
     MAX_DECISIONS, with shortened evidence text) that fit the model's context window;
     a small model answers better from a short prompt than from the whole history;
  2. labels each decision D1, D2, ... and each evidence record E1, E2, ... so a small
     model never has to copy hashes or identifiers;
  3. asks the model for claims that name their labels;
  4. turns each label back into B's exact citation (candidate id/version, review id,
     evidence id, revision, content digest), dropping unknown labels and any claim left
     without a source;
  5. asks the model once more to compare each remaining claim with the same records, and
     drops the claims it does not find there or that answer something else.

If no claim keeps a valid source the result is "insufficient_evidence", never an
unsupported answer. B validates the output again and rejects citations outside its
snapshot. The answer is generated text, not evidence; it covers only the approved
records supplied, not the latest source or deployed state.

Requires only the Python standard library and, for real use, a reachable Ollama server.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_units import OllamaProvider  # noqa: E402

ANSWER_PROMPT_VERSION = "a-answer-prompts-v5"
# v4 let the model think before answering. On 2026-12-15 it used the whole 1500-token cap for
# thinking in 4 of 4 questions, so no answer was ever produced; a cap of 8000 took 48 to 102 s and
# still failed once. Without thinking the 4B model refused every question while "status" came first
# in the schema, because it had to judge before writing anything. Claims now come first, and the
# separate check below replaces the thinking.
ANSWER_THINK = False
ANSWER_MAX_TOKENS = 1500  # per call; an answer that reaches it fails visibly
MAX_CLAIMS = 20
MAX_CITATIONS = 100
EVIDENCE_CHARS = 1200          # per evidence record
DECISION_EVIDENCE_CHARS = 2400  # per decision, all its evidence together
MAX_DECISIONS = 8
TEXT_AVAILABILITY = {"available", "truncated"}
# limitation = "<the model's short caveat>\n\nAbout this answer: <how it was made>".
# B's AnswerOutput has only one free-text field, so the Web page splits on this marker to
# show the caveat and fold the process notes away; without the marker it shows everything.
ABOUT_MARKER = "About this answer:"

ANSWER_SYSTEM_PROMPT = (
    "You answer questions about the approved decision history of a software project. "
    "Use only the decisions and evidence you are given. Never guess a reason, date or person "
    "that the text does not state. Answer with JSON only.")

# The order matters: Ollama generates the fields in this order.
ANSWER_SCHEMA = {
    "type": "object", "required": ["claims", "limitation", "status"],
    "properties": {
        "claims": {"type": "array", "items": {
            "type": "object", "required": ["text", "sources"],
            "properties": {"text": {"type": "string"},
                           "sources": {"type": "array", "items": {"type": "string"}}}}},
        "limitation": {"type": ["string", "null"]},
        "status": {"enum": ["answered", "insufficient_evidence"]}}}

SUPPORTED = "answers_the_question"
CHECK_SCHEMA = {
    "type": "object", "required": ["checks"],
    "properties": {"checks": {"type": "array", "items": {
        "type": "object", "required": ["claim", "quote", "verdict"],
        "properties": {"claim": {"type": "integer"}, "quote": {"type": "string"},
                       "verdict": {"enum": [SUPPORTED, "true_but_does_not_answer", "not_stated"]}}}}}}

STOPWORDS = set("""a an and are as at be by did do does for from had has have how i in is it its
of on or that the their them they this to was were what when where which who why will with
we our you your there been into about after before over than then also not no yes can could
should would decision decisions project""".split())
WORD = re.compile(r"[a-z0-9]+")
LABEL = re.compile(r"\b([DE])(\d+)\b")


class AnswerFailure(Exception):
    """The model's reply could not be read; B reports the answer service as unavailable."""


def _stem(word):
    """Very light stemming so 'parts'/'part' and 'packages'/'package' match."""
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _words(text):
    return {_stem(word) for word in WORD.findall((text or "").lower())
            if len(word) > 2 and word not in STOPWORDS}


def _reason(entry):
    reason = (entry.get("current_content") or {}).get("reason") or {}
    status = reason.get("status") or entry.get("reason_status") or "unknown"
    return status, reason.get("text")


def _summary_text(entry):
    content = entry.get("current_content") or {}
    return " ".join(part for part in (entry.get("title"), content.get("description"), _reason(entry)[1]) if part)


def _evidence_text(entry):
    parts = []
    for evidence in entry.get("evidence", []):
        parts.append(json.dumps(evidence.get("locator") or {}, ensure_ascii=False))
        if evidence.get("availability") in TEXT_AVAILABILITY:
            parts.append(evidence.get("content"))
    return " ".join(part for part in parts if part)


def relevance(asked, entry):
    """Shared words; a match in the reviewed title/description/reason counts double."""
    return 2 * len(asked & _words(_summary_text(entry))) + len(asked & _words(_evidence_text(entry)))


def rank_entries(question, entries):
    """Most related first, then the original order; nothing is dropped here."""
    asked = _words(question)
    scored = [(-relevance(asked, entry), index, entry) for index, entry in enumerate(entries)]
    return [entry for _, _, entry in sorted(scored, key=lambda item: item[:2])]


def _reason_line(entry):
    status, text = _reason(entry)
    if status == "documented":
        return f"Reason (documented in the source): {text}"
    if status == "unknown" or not text:
        return "Reason: unknown (the sources do not state why)"
    return f"Reason (written by a human reviewer, not found in the source): {text}"


def _evidence_block(label, evidence):
    locator = evidence.get("locator") or {}
    where = locator.get("path") or locator.get("subject") or evidence.get("kind")
    head = f"[{label}] {evidence.get('kind')} at revision {(evidence.get('revision') or 'unknown')[:12]}"
    if where and where != evidence.get("kind"):
        head += f", {where}"
    if evidence.get("availability") not in TEXT_AVAILABILITY:
        return f"{head}\n(no text captured: {evidence.get('availability')})"
    text = evidence.get("content") or ""
    if len(text) > EVIDENCE_CHARS:
        text = text[:EVIDENCE_CHARS] + "\n[... shortened ...]"
    return f"{head}\n{text}"


def _decision_block(d_label, entry, evidence_labels):
    content = entry.get("current_content") or {}
    lines = [f"[{d_label}] {entry.get('title')}",
             f"Description: {content.get('description') or entry.get('description')}",
             _reason_line(entry),
             f"Source time (commit time, not a verified decision date): {entry.get('source_time') or 'unknown'}",
             f"Approved by review at: {entry.get('reviewed_at') or 'unknown'}",
             f"Evidence: {', '.join(evidence_labels) or 'none'}"]
    return "\n".join(lines)


def build_prompt(question, context, budget):
    """Returns (prompt, labels, included, total). labels maps 'D1'/'E1' to citation lists."""
    entries = rank_entries(question, context.get("entries", []))
    header = ["Question: " + question, "",
              "Answer the question using only the approved decisions below. Rules:",
              "- Each claim is one or two plain sentences and lists in sources the labels it relies on "
              "(evidence labels like E3, or decision labels like D1).",
              "- Do not repeat in every claim what is missing; say it once in limitation.",
              "- Say a reason is unknown when the decision says so. Say when a reason came from a human reviewer.",
              "- Source times are commit times, not verified decision dates.",
              "- If the decisions answer only part of the question, answer that part and say what is missing in limitation.",
              "- Use status insufficient_evidence with no claims only when nothing below helps answer the question.",
              "- Put any caveat (for example missing coverage) in limitation, otherwise null.", ""]
    blocks, labels, used = [], {}, len("\n".join(header))
    e_number = 0
    for entry in entries:
        if len(blocks) == MAX_DECISIONS:
            break
        d_label = f"D{len(blocks) + 1}"
        evidence_parts, evidence_labels, entry_labels, shown, chars = [], [], {}, [], 0
        items = entry.get("evidence", [])
        for evidence in items:
            text = _evidence_block(f"E{e_number + len(evidence_labels) + 1}", evidence)
            if evidence_parts and chars + len(text) > DECISION_EVIDENCE_CHARS:
                break
            e_label = f"E{e_number + len(evidence_labels) + 1}"
            evidence_labels.append(e_label)
            evidence_parts.append(text)
            entry_labels[e_label] = [_citation(entry, evidence)]
            shown.append(evidence)
            chars += len(text)
        if len(shown) < len(items):
            evidence_parts.append(f"({len(items) - len(shown)} more evidence record(s) of {d_label} not shown)")
        block = _decision_block(d_label, entry, evidence_labels) + "\n" + "\n".join(evidence_parts) + "\n"
        if used + len(block) > budget:
            continue  # a smaller, less related decision may still fit
        blocks.append(block)
        used += len(block)
        e_number += len(evidence_labels)
        # A decision label cites only the evidence the model was actually shown.
        entry_labels[d_label] = [_citation(entry, evidence) for evidence in shown]
        labels.update(entry_labels)
    return "\n".join(header + blocks), labels, len(blocks), len(entries)


def _citation(entry, evidence):
    return {"candidate_id": entry["id"], "candidate_version": entry["version"],
            "review_id": entry["latest_review_id"], "evidence_id": evidence["id"],
            "revision": evidence.get("revision"), "content_digest": evidence["content_digest"]}


def parse_reply(text, labels):
    """Map the model's labels back to B citations; unsupported claims are dropped, never kept."""
    try:
        reply = json.loads(text or "")
    except ValueError as error:
        raise AnswerFailure("The model reply is not JSON") from error
    if not isinstance(reply, dict) or not isinstance(reply.get("claims", []), list):
        raise AnswerFailure("The model reply does not have the expected shape")
    claims, dropped = [], 0
    for claim in reply.get("claims") or []:
        if not isinstance(claim, dict) or not str(claim.get("text") or "").strip():
            dropped += 1
            continue
        citations, seen = [], set()
        sources = claim.get("sources") if isinstance(claim.get("sources"), list) else []
        found = [f"{kind}{number}" for source in sources for kind, number in LABEL.findall(str(source))]
        for label in found:
            for citation in labels.get(label, []):
                key = (citation["candidate_id"], citation["evidence_id"])
                if key not in seen and len(citations) < MAX_CITATIONS:
                    seen.add(key)
                    citations.append(citation)
        if not citations:
            dropped += 1
            continue
        text_out = LABEL.sub(lambda match: "", str(claim["text"])).replace("[]", "").replace("()", "")
        text_out = re.sub(r"\s+([.,;:!?])", r"\1", " ".join(text_out.split()))
        claims.append({"text": text_out[:12000], "citations": citations})
        if len(claims) == MAX_CLAIMS:
            break
    limitation = reply.get("limitation") if isinstance(reply.get("limitation"), str) else None
    return claims, dropped, (limitation or "").strip() or None


def build_check_prompt(question, prompt, claims):
    """The same records the answer was written from, the question and the numbered claims."""
    records = prompt[prompt.index("[D1]"):]
    numbered = "\n".join(f"{number}. {claim['text']}" for number, claim in enumerate(claims, 1))
    return (f"Records:\n{records}\n\nQuestion: {question}\n\nProposed claims:\n{numbered}\n\n"
            "For every claim, copy into quote the words of the records that state it (empty when no record "
            "states it). Then give the verdict. Be strict:\n"
            f"- {SUPPORTED}: the records state the claim, and the claim gives what the question asks for;\n"
            "- true_but_does_not_answer: the records state it, but it is about something else than the question asks;\n"
            "- not_stated: the records do not state it, or it names something from the question that the records "
            "never mention.")


def parse_check(text, claims):
    """Keep only claims the check confirmed; a claim it did not mention is not confirmed."""
    try:
        checks = json.loads(text or "")["checks"]
        verdicts = {check["claim"]: check["verdict"] for check in checks}
    except (ValueError, KeyError, TypeError) as error:
        raise AnswerFailure("The check of the answer could not be read") from error
    return [claim for number, claim in enumerate(claims, 1) if verdicts.get(number) == SUPPORTED]


class HistoryAnswerer:
    """B's AnswerProvider port: answer(question, context) -> AnswerOutput-shaped dict."""

    def __init__(self, provider):
        self.provider = provider

    def _budget(self):
        num_ctx = getattr(self.provider, "num_ctx", None)
        if not num_ctx:
            return 20000
        # Same estimate as OllamaProvider (about 3 characters per token, 80% of the window),
        # less the system prompt and room for the claims that the check repeats.
        return max(2000, int(num_ctx * 0.8 * 3) - len(ANSWER_SYSTEM_PROMPT) - 6000)

    def answer(self, question, context):
        prompt, labels, included, total = build_prompt(question, context, self._budget())
        notes = []
        if included == 0:
            return {"status": "insufficient_evidence", "claims": [],
                    "limitation": f"{ABOUT_MARKER} No approved decision fitted in the model's context window, "
                                  "so the model was not asked."}
        text, model = self.provider.generate("answer", prompt, ANSWER_SCHEMA)
        claims, dropped, model_note = parse_reply(text, labels)
        unconfirmed = 0
        if claims:
            checked, _ = self.provider.generate("answer_check", build_check_prompt(question, prompt, claims), CHECK_SCHEMA)
            confirmed = parse_check(checked, claims)
            unconfirmed, claims = len(claims) - len(confirmed), confirmed
        if included < total:
            notes.append(f"The model was given the {included} most related of the {total} supplied approved "
                         "decisions, chosen by shared words.")
        if dropped:
            notes.append(f"{dropped} generated statement(s) named no supplied source and were removed.")
        if unconfirmed:
            notes.append(f"{unconfirmed} generated statement(s) were removed because a second check did not find "
                         "them in the records or found that they answer something else.")
        describe = self.provider.describe() if hasattr(self.provider, "describe") else {}
        notes.append(f"Generated by {model or describe.get('requested_model', 'an unnamed model')} "
                     f"({ANSWER_PROMPT_VERSION}) from approved records only; it is not evidence and does not "
                     "show the latest source or deployed state.")
        status = "answered" if claims else "insufficient_evidence"
        about = f"{ABOUT_MARKER} " + " ".join(notes)
        limitation = f"{model_note[:1500]}\n\n{about}" if model_note else about
        return {"status": status, "claims": claims, "limitation": limitation[:4000]}


def make_ollama_answerer(model, base_url, timeout=300, num_ctx=8192, keep_alive=None):
    provider = OllamaProvider(model, base_url, timeout, num_ctx, system_prompt=ANSWER_SYSTEM_PROMPT,
                              think=ANSWER_THINK, num_predict=ANSWER_MAX_TOKENS, keep_alive=keep_alive)
    return HistoryAnswerer(provider)
