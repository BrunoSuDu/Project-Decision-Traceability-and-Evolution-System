"""
Score an analysis run against a hand-written ground truth (an evaluation aid, not evidence).

Compares the candidates in analyses.json with the decisions a person listed in a
ground-truth file (format "a-ground-truth"). It reports:
  found             ground-truth decisions matched by a candidate
                    ("partial" if the candidate's change set holds only some of its commits)
  missed            decisions no candidate matched (or whose change sets failed to analyse)
  wrong candidates  candidates that match no decision
  duplicates        extra candidates for a decision that is already matched
  invented reasons  candidates that call a reason "documented" where the ground truth says
                    it is unknown, or that sit on no decision at all
  reasons missed    candidates that say "unknown" where the ground truth has a documented reason

A candidate matches a decision when its change set shares at least one commit with it.
Each decision takes at most one candidate (largest commit overlap first). The match does
not check that the candidate describes the same thing, so read the pairs in the report.

Usage:
    python score_analysis.py analyses.json ground_truth.json [--units units.json] [--json score.json]

Requires only Python 3.8+.
"""

import argparse
import json
import sys
from pathlib import Path

GROUND_TRUTH_FORMAT = "a-ground-truth"
REASONS = ("documented", "unknown")


class ScoreError(Exception):
    """The inputs cannot be scored (wrong source, unknown commits, bad ground truth)."""


def resolve(prefix, revisions):
    """Map a short or full SHA to the single analysed revision it names."""
    prefix = prefix.strip().lower()
    if len(prefix) < 7:
        raise ScoreError(f"commit {prefix!r}: use at least 7 characters of the SHA")
    matches = [r for r in revisions if r.startswith(prefix)]
    if len(matches) != 1:
        raise ScoreError(f"commit {prefix!r} matches {len(matches)} analysed commits")
    return matches[0]


def load_decisions(ground_truth, revisions):
    """Validate the non-example decisions and resolve their commits."""
    if ground_truth.get("format") != GROUND_TRUTH_FORMAT:
        raise ScoreError(f"ground truth format must be {GROUND_TRUTH_FORMAT!r}")
    decisions, seen = [], set()
    for entry in ground_truth.get("decisions", []):
        if entry.get("example"):
            continue
        ident = entry.get("id")
        if not ident or ident in seen:
            raise ScoreError(f"decision id {ident!r} is missing or repeated")
        seen.add(ident)
        if entry.get("reason") not in REASONS:
            raise ScoreError(f"decision {ident}: reason must be one of {REASONS}")
        if not entry.get("commits"):
            raise ScoreError(f"decision {ident}: list at least one commit")
        commits = {resolve(c, revisions) for c in entry["commits"]}
        decisions.append({"id": ident, "title": entry.get("title", ""), "reason": entry["reason"],
                          "commits": commits})
    return decisions


def score(analyses, ground_truth, units_doc):
    """Return the score report as a dictionary."""
    for key in ("repo_id", "branch", "head_revision"):
        if ground_truth.get(key) != analyses.get(key):
            raise ScoreError(f"{key} differs: ground truth {ground_truth.get(key)!r}, "
                             f"analyses {analyses.get(key)!r}")
    unit_commits = {u["change_set"]["id"]: {c["revision"] for c in u["change_set"]["commits"]}
                    for u in units_doc["units"]}
    results = {r["unit_id"]: r for r in analyses["results"]}
    unknown_units = set(results) - set(unit_commits)
    if unknown_units:
        raise ScoreError(f"analyses name change sets missing from units: {sorted(unknown_units)}")
    analysed = {rev for uid in results for rev in unit_commits[uid]}
    failed = {rev for uid, r in results.items() if r["status"] != "completed" for rev in unit_commits[uid]}
    decisions = load_decisions(ground_truth, {rev for revs in unit_commits.values() for rev in revs})

    candidates = []
    for uid, result in results.items():
        if result["status"] != "completed":
            continue
        for index, cand in enumerate(result["analysis"]["candidates"]):
            candidates.append({"unit_id": uid, "index": index, "title": cand["title"],
                               "reason": cand["reason"]["status"], "commits": unit_commits[uid]})

    # One candidate per decision, best commit overlap first; ties keep file order.
    pairs = sorted(((len(c["commits"] & d["commits"]), -di, -ci, di, ci)
                    for di, d in enumerate(decisions) for ci, c in enumerate(candidates)
                    if c["commits"] & d["commits"]), reverse=True)
    match_of_decision, match_of_candidate = {}, {}
    for _, _, _, di, ci in pairs:
        if di not in match_of_decision and ci not in match_of_candidate:
            match_of_decision[di], match_of_candidate[ci] = ci, di

    found, missed = [], []
    for di, d in enumerate(decisions):
        label = {"id": d["id"], "title": d["title"]}
        if di in match_of_decision:
            cand = candidates[match_of_decision[di]]
            found.append({**label, "candidate": cand["title"], "unit_id": cand["unit_id"],
                          "partial": not d["commits"] <= cand["commits"],
                          "reason_expected": d["reason"], "reason_given": cand["reason"]})
        elif d["commits"] - analysed:
            missed.append({**label, "why": "some commits were not analysed"})
        elif d["commits"] <= failed:
            missed.append({**label, "why": "its change set failed to analyse"})
        else:
            missed.append({**label, "why": "no candidate"})

    wrong, duplicates = [], []
    for ci, cand in enumerate(candidates):
        if ci in match_of_candidate:
            continue
        entry = {"candidate": cand["title"], "unit_id": cand["unit_id"], "reason_given": cand["reason"]}
        overlapping = [decisions[di] for di in sorted(match_of_decision)
                       if cand["commits"] & decisions[di]["commits"]]
        if overlapping:
            entry["decisions"] = [d["id"] for d in overlapping]
            entry["reason_expected"] = ("documented" if any(d["reason"] == "documented" for d in overlapping)
                                        else "unknown")
            duplicates.append(entry)
        else:
            entry["reason_expected"] = None
            wrong.append(entry)

    # A documented reason is invented when the ground truth has none for that place in the history.
    invented = [x for x in found + duplicates + wrong
                if x["reason_given"] == "documented" and x["reason_expected"] != "documented"]
    reasons_missed = [f for f in found if f["reason_given"] == "unknown" and f["reason_expected"] == "documented"]

    def ratio(part, whole):
        return round(part / whole, 3) if whole else None

    return {
        "format": "a-analysis-score", "format_version": "0.1",
        "repo_id": analyses["repo_id"], "branch": analyses["branch"], "head_revision": analyses["head_revision"],
        "counts": {"decisions": len(decisions), "candidates": len(candidates), "found": len(found),
                   "found_partial": sum(f["partial"] for f in found), "missed": len(missed),
                   "wrong_candidates": len(wrong), "duplicates": len(duplicates),
                   "invented_reasons": len(invented), "reasons_missed": len(reasons_missed),
                   "failed_units": sum(r["status"] != "completed" for r in results.values())},
        "recall": ratio(len(found), len(decisions)),
        "precision": ratio(len(found), len(candidates)) if decisions else None,
        "found": found, "missed": missed, "wrong_candidates": wrong, "duplicates": duplicates,
        "invented_reasons": invented, "reasons_missed": reasons_missed,
    }


def render(report):
    """Plain-text summary for the terminal."""
    c = report["counts"]
    pct = lambda v: "n/a" if v is None else f"{v:.0%}"  # noqa: E731
    lines = [f"Decisions in ground truth: {c['decisions']}    Candidates proposed: {c['candidates']}"
             f"    Failed units: {c['failed_units']}",
             f"Found {c['found']} ({c['found_partial']} partial)   Missed {c['missed']}   "
             f"Wrong {c['wrong_candidates']}   Duplicates {c['duplicates']}",
             f"Invented reasons {c['invented_reasons']}   Reasons missed {c['reasons_missed']}",
             f"Recall {pct(report['recall'])} (decisions found)   "
             f"Precision {pct(report['precision'])} (candidates that are real decisions)", ""]
    for f in report["found"]:
        partial = " [partial: change set lacks some of its commits]" if f["partial"] else ""
        lines.append(f"  FOUND   {f['id']} {f['title']!r} <- {f['candidate']!r}{partial}"
                     f" (reason: expected {f['reason_expected']}, given {f['reason_given']})")
    for m in report["missed"]:
        lines.append(f"  MISSED  {m['id']} {m['title']!r}: {m['why']}")
    for w in report["wrong_candidates"]:
        lines.append(f"  WRONG   {w['candidate']!r} in {w['unit_id']}")
    for d in report["duplicates"]:
        lines.append(f"  EXTRA   {d['candidate']!r} in {d['unit_id']} (same decision as {', '.join(d['decisions'])})")
    for x in report["invented_reasons"]:
        lines.append(f"  INVENTED reason on {x['candidate']!r} in {x['unit_id']}")
    if not report["counts"]["decisions"]:
        lines.append("  The ground truth has no decisions yet (example entries are ignored).")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Score analyses.json against a hand-written ground truth.")
    parser.add_argument("analyses", help="JSON written by analyze_units.py or run_analysis.py")
    parser.add_argument("ground_truth", help="ground-truth JSON (format a-ground-truth)")
    parser.add_argument("--units", help="units.json of the same run (default: next to analyses)")
    parser.add_argument("--json", dest="json_out", help="also write the full report to this JSON file")
    args = parser.parse_args()

    analyses_path = Path(args.analyses)
    units_path = Path(args.units) if args.units else analyses_path.with_name("units.json")
    try:
        report = score(*(json.loads(Path(p).read_text(encoding="utf-8"))
                         for p in (analyses_path, args.ground_truth, units_path)))
    except ScoreError as error:
        print(f"cannot score: {error}", file=sys.stderr)
        return 2
    print(render(report))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
