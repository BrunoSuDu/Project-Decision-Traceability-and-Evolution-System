"""
Container entry point for the analysis pipeline.

    run_analysis.py pull   download the configured model into Ollama (kept in its volume)
    run_analysis.py run    extract -> build units -> analyse, writing JSON files to the output folder

Configuration comes from environment variables, set by compose.analysis.yaml:
    SOURCE_REPO_PATH, SOURCE_REPO_ID, SOURCE_BRANCH, SOURCE_EXPECTED_HEAD, SOURCE_GITHUB_REPO,
    OUTPUT_PATH, MAX_DIFF_LINES, ANALYZER_MODEL, ANALYZER_OLLAMA_URL, ANALYZER_NUM_CTX,
    ANALYZER_TIMEOUT.

Output files: commits.json, units.json, analyses.json and run.json (stage timings and
configuration). Requires only Python 3.8+ and git.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_units  # noqa: E402
import build_units  # noqa: E402
import extract_commits  # noqa: E402


def setting(name, default=None):
    value = os.environ.get(name, "").strip()
    return value or default


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ollama(path, body=None, timeout=30):
    url = setting("ANALYZER_OLLAMA_URL", "http://ollama:11434").rstrip("/") + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(request, timeout=timeout)


def model_present(model):
    try:
        with ollama("/api/show", {"model": model}):
            return True
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def pull():
    model = setting("ANALYZER_MODEL", analyze_units.DEFAULT_MODEL)
    if model_present(model):
        print(f"{model} is already in the Ollama volume; nothing to download.")
        return 0
    print(f"Downloading {model} into the Ollama volume (once)...", flush=True)
    last = None
    with ollama("/api/pull", {"model": model, "stream": True}, timeout=600) as response:
        for line in response:
            event = json.loads(line)
            if event.get("error"):
                print(f"Pull failed: {event['error']}", file=sys.stderr)
                return 1
            status = event.get("status", "")
            if event.get("total"):
                status += f" {100 * event.get('completed', 0) // event['total']}%"
            if status != last:
                print(status, flush=True)
                last = status
    return 0


def run():
    repo = Path(setting("SOURCE_REPO_PATH", "/repo"))
    output = Path(setting("OUTPUT_PATH", "/data"))
    branch = setting("SOURCE_BRANCH", "main")
    repo_id = setting("SOURCE_REPO_ID", repo.name)
    max_lines = int(setting("MAX_DIFF_LINES", "200"))
    model = setting("ANALYZER_MODEL", analyze_units.DEFAULT_MODEL)
    run_info = {"started_at": now(), "source": {"repo_id": repo_id, "branch": branch},
                "model": model, "num_ctx": int(setting("ANALYZER_NUM_CTX", "8192")), "stages": {}}

    started = time.monotonic()
    commits = extract_commits.extract(repo, branch, max_lines, extract_commits.DEFAULT_SKIP_DIFF)
    exported = extract_commits.export_document(repo_id, branch, commits, max_lines,
                                               extract_commits.DEFAULT_SKIP_DIFF)
    expected = setting("SOURCE_EXPECTED_HEAD")
    if expected and not (exported["head_revision"] or "").startswith(expected):
        print(f"{branch} is at {exported['head_revision']}, not the expected {expected}. "
              "Check out the pinned revision or change SOURCE_EXPECTED_HEAD.", file=sys.stderr)
        return 1
    (output / "commits.json").write_text(json.dumps(exported, indent=2, ensure_ascii=False), encoding="utf-8")
    run_info["stages"]["extract_seconds"] = round(time.monotonic() - started, 1)

    started = time.monotonic()
    units_doc = build_units.build_units(exported, repo_id,
                                        parser=build_units.ReferenceParser(setting("SOURCE_GITHUB_REPO")))
    (output / "units.json").write_text(json.dumps(units_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    run_info["stages"]["build_seconds"] = round(time.monotonic() - started, 1)
    run_info["source"]["head_revision"] = units_doc["head_revision"]
    print(f"{len(commits)} commits -> {len(units_doc['units'])} change sets, "
          f"{len(units_doc['evidence'])} evidence records", flush=True)

    try:
        with ollama("/api/version") as response:
            run_info["ollama_version"] = json.load(response).get("version")
        if not model_present(model):
            print(f"{model} is not in the Ollama volume yet: run the pull command first.", file=sys.stderr)
            return 1
    except (urllib.error.URLError, OSError) as error:
        print(f"Ollama is not reachable ({error}). Start an Ollama profile first.", file=sys.stderr)
        return 1

    provider = analyze_units.OllamaProvider(model, setting("ANALYZER_OLLAMA_URL", "http://ollama:11434"),
                                            int(setting("ANALYZER_TIMEOUT", "300")), run_info["num_ctx"])
    started = time.monotonic()
    results = analyze_units.analyse_all(provider, units_doc, units_doc["units"], output / "analyses.json")
    run_info["stages"]["analyse_seconds"] = round(time.monotonic() - started, 1)
    run_info["finished_at"] = now()
    run_info["units"] = {"total": len(results["results"]),
                         "failed": sum(r["status"] == "failed" for r in results["results"])}
    (output / "run.json").write_text(json.dumps(run_info, indent=2), encoding="utf-8")
    return 1 if run_info["units"]["failed"] else 0


def main():
    parser = argparse.ArgumentParser(description="Run the analysis pipeline inside its container.")
    parser.add_argument("command", choices=["pull", "run"])
    command = parser.parse_args().command
    return pull() if command == "pull" else run()


if __name__ == "__main__":
    sys.exit(main())
