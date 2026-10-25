# Local operation

Status: extractor available in the current working tree; full three-part PoC startup is pending implementation. Recorded 2026-10-23.

## Available extractor

Prerequisites: Python 3.8+ and Git on PATH. No extra Python package is needed. From the repository root:

~~~sh
python -B -m unittest discover -s tests -v
~~~

The checks use disposable local repositories and fixture commits, with cleanup restricted to those temporary directories. They do not commit to the project. A restricted environment may require permission to create temporary .git metadata.

For real input, use an existing local source repository and an existing output directory. Replace all example paths and the ref:

~~~sh
python -B pipeline/extract_commits.py /path/to/source-repository --branch main --output /path/to/results/commits.json
~~~

This command writes a JSON result, so it is not a read-only task as a whole. Keep the output outside the analysed repository, preserve the source, and inspect the selected source/ref before running it. This example was not executed against a user's real repository during setup; CLI behavior was checked on synthetic fixtures.

The tool reads commits reachable from the ref, compares each commit with its first parent (root with the empty tree), and records file metadata/diffs. Added/deleted paths are observations; documented reasons and decision extraction require later processing.

Next, build evidence records and change sets from the export:

~~~sh
python -B pipeline/build_units.py /path/to/results/commits.json --repo-id <source-id> --output /path/to/results/units.json
~~~

Add `--github-repo owner/name` so that `owner/name#12` is treated as the same reference as `#12`. The builder reads only the export and writes one JSON file. On 2026-10-25 both commands were run against the demonstration repository `git-CI-tutorial-LAIA` (main, 0c2d008), with output written outside the project; see the [session](../memory/sessions/2026-10-25-a-evidence-units.md).

The [Dockerfile](../../pipeline/Dockerfile) now packages the whole Part A pipeline. It is built and run through [compose.analysis.yaml](../../compose.analysis.yaml), with the source mounted read-only and output written to a separate folder. See the [Part A Docker runbook](A_ANALYSIS_DOCKER.md) for commands and verification status.

## Full PoC runbook to complete

The current [architecture](../architecture/ARCHITECTURE.md) calls for Web/API, one worker and an independent database on one host. There is no full application start command yet.

Before declaring NFR-07 satisfied, add and actually verify:

1. Supported runtime/dependency versions and package/artifact identity.
2. Configuration for the demonstration repository/branch, polling interval, AI service and database; an example with placeholders and no secrets.
3. Persistent data locations and startup order/health conditions for the three runtime parts.
4. Actual start, health inspection, controlled stop and restart commands.
5. Initial import, candidate review, timeline, cited question and update detection walkthrough.
6. Failure diagnosis and retry; worker startup recovery for leftover Running tasks.
7. AI-unavailable browsing/review and database persistence across runtime restarts.
8. Backup/restore and release-recovery procedures appropriate to the chosen implementation.
9. Reproduction by another member, with actual version/configuration and observed results.

Use the [acceptance plan](../validation/ACCEPTANCE.md) to attach evidence. Do not substitute the separate course LAB application for this project's implementation.
