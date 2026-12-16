# Part A analysis in Docker

Runs member A's standalone pipeline (extract commits -> build evidence and change sets -> LLM analysis), producing JSON files with Ollama in a container. Defined in [compose.analysis.yaml](../../compose.analysis.yaml). Operation reviewed 2026-10-29. To run real analysis directly into B's Review inbox through C, use [the integrated runtime](C_RUNTIME.md) instead; this standalone command does not import its JSON into B.

## Services

| Service | Profile | What it does |
| --- | --- | --- |
| `ollama-nvidia` | `nvidia` | `ollama/ollama:0.40.3` with the NVIDIA GPU |
| `ollama-amd` | `amd` | `ollama/ollama:0.40.3-rocm` with `/dev/kfd` and `/dev/dri`. **Provided but unverified**: no AMD GPU was available |
| `ollama-cpu` | `cpu` | `ollama/ollama:0.40.3` on the CPU only (slow) |
| `analyzer` | `tools` | The pipeline. Demo repo mounted read-only at `/repo`, output folder at `/data` |
| `tests` | `test` | The standard-library tests with scripted providers; needs no GPU and no Ollama |

Start exactly one Ollama profile. All three answer as `ollama` on the Compose network and share the named volume `iacd-analysis_ollama_models`, also used by `compose.poc.yaml`. Stop the other stack's Ollama before switching; run only one instance against that cache/GPU at a time. No port is published to the host.

**Native Ollama:** a natively installed Ollama does not conflict with the container on ports, but it competes for GPU memory while it has a model loaded. Check it with `ollama ps`. If a model is listed, stop the native service before the run (Linux: `sudo systemctl stop ollama`; start it again afterwards with `sudo systemctl start ollama`).

## Prerequisites

- Docker Engine with Compose v2, or Docker Desktop.
- NVIDIA profile on Linux: NVIDIA driver plus nvidia-container-toolkit. On Windows: Docker Desktop with the WSL 2 backend and NVIDIA GPU access; the later integrated runtime was exercised with an RTX 3070 Ti Laptop GPU (8 GiB).
- AMD profile: Linux only, with a ROCm-supported GPU; some cards need `HSA_OVERRIDE_GFX_VERSION`. Unverified.
- A's historical disk observation: about 3.8 GB download / 9.4 GB unpacked for Ollama, 3.3 GB for `qwen3.5:4b-q4_K_M` and 0.3 GB for the analyzer image. Leave room for unpacking and runtime data; these are measurements of one setup. See the README hardware table.

## Select an existing source

Run from an existing project checkout containing the A pipeline. The root `.env.example` selects the sample repository (`SOURCE_REPO=./sample-repo`, branch `main`; create it as described in the [quick start](../../README.md#quick-start-from-a-fresh-copy)), an empty `SOURCE_EXPECTED_HEAD` and context 16384. Copy it to `.env` only if that file does not already exist. Review the source values once; no temporary program/source clone is required. Shell environment values override `.env`.

The historical `git-CI-tutorial-LAIA` snapshot at `0c2d00869f78d4291e921abaa418f81433635527` is an optional source, not a required startup dependency; it was inaccessible during later reproduction. If that repository is available and deliberately selected, configure its local path/ref and optional expected revision explicitly. The Compose fallback pin still applies when `SOURCE_EXPECTED_HEAD` is unset; set `SOURCE_EXPECTED_HEAD=` in `.env` to analyse the chosen branch without that pin.

## Run (main instructions)

### Windows (PowerShell)

~~~powershell
New-Item -ItemType Directory -Force .local/analysis | Out-Null
docker compose -f compose.analysis.yaml --profile nvidia up -d --wait ollama-nvidia   # or: --profile cpu ... ollama-cpu
docker compose -f compose.analysis.yaml --profile nvidia run --rm --no-deps --build analyzer pull
docker compose -f compose.analysis.yaml --profile nvidia run --rm --no-deps analyzer run
docker compose -f compose.analysis.yaml --profile nvidia stop
~~~

### Linux / macOS (bash)

Pass your own user and group IDs, so that the output files belong to you:

~~~sh
export HOST_UID=$(id -u) HOST_GID=$(id -g)
mkdir -p .local/analysis
docker compose -f compose.analysis.yaml --profile nvidia up -d --wait ollama-nvidia   # or: amd / cpu
docker compose -f compose.analysis.yaml --profile nvidia run --rm --no-deps --build analyzer pull
docker compose -f compose.analysis.yaml --profile nvidia run --rm --no-deps analyzer run
docker compose -f compose.analysis.yaml --profile nvidia stop
~~~

Shortcut: `./scripts/analysis-up.sh` does the same. It detects an NVIDIA GPU (driver and Docker runtime), then an AMD GPU (`/dev/kfd`), and otherwise uses `cpu`. Force a profile with `ANALYSIS_PROFILE=cpu ./scripts/analysis-up.sh`. macOS Docker has no GPU access, so it always uses `cpu`.

Windows bind-mounted output was used without `HOST_UID`/`HOST_GID` in the later manual A run. macOS remains unverified. Without matching ownership on Linux, the default uid 10001 may be unable to write to the output folder.

## Tests without a GPU

~~~sh
docker compose -f compose.analysis.yaml --profile test run --rm --build tests
~~~

The test service explicitly selects the extractor, builder, analysis, scorer and answer modules
(`tests.test_extract_commits`, `tests.test_build_units`, `tests.test_analyze_units`,
`tests.test_score_analysis` and `tests.test_answer_questions`). They use only the standard library and scripted providers;
no Ollama container is started. Selecting these modules keeps A's image independent of
the Web/database dependencies required by B's tests after the branches are combined.

With Python and Git installed, run the same checks from the repository root without
loading installed third-party packages:

~~~sh
python -S -B -X utf8 -m unittest -v tests.test_extract_commits tests.test_build_units tests.test_analyze_units tests.test_score_analysis tests.test_answer_questions
~~~

For the complete merged development suite, install the root development dependencies
and follow the [local runbook](LOCAL_RUN.md). The A-only check does not validate B's
application or the complete PoC.

## Output

`.local/analysis/` (git-ignored):

| File | Content |
| --- | --- |
| `commits.json` | Extractor export with its settings and head revision |
| `units.json` | Evidence records and change sets (B's EvidenceInput/ChangeSetInput shapes) |
| `analyses.json` | One result per change set: `completed`, carrying an AnalysisInput record, or `failed` with an error code and the raw model output; plus `elapsed_seconds` |
| `run.json` | Stage timings, model, `num_ctx`, Ollama version and failure count |

The run writes `analyses.json` after every change set, so an interrupted run keeps the finished units. Exit code 1 means at least one change set failed; the failures are in the file.

## Configuration

Set these as environment variables before `docker compose`, or in `.env` next to the Compose file. The table lists code/Compose fallbacks when unset. The tracked `.env.example` overrides source/ref/context for the current project example; it does not change these runtime defaults.

| Variable | Default | Meaning |
| --- | --- | --- |
| `SOURCE_REPO` | `./git-CI-tutorial-LAIA` | Host path of the source repository (mounted read-only) |
| `SOURCE_REPO_ID` | `git-CI-tutorial-LAIA` | Configured source identifier written into the records |
| `SOURCE_BRANCH` | `main` | Branch to read |
| `SOURCE_EXPECTED_HEAD` | `0c2d008…5527` | Required head revision (prefix); empty disables the check |
| `SOURCE_GITHUB_REPO` | empty | `owner/name`, so `owner/name#12` counts as `#12` |
| `OUTPUT_DIR` | `./.local/analysis` | Host output folder; must exist |
| `ANALYZER_MODEL` | `qwen3.5:4b-q4_K_M` | Ollama model tag |
| `ANALYZER_NUM_CTX` | `8192` | Context window requested per call |
| `ANALYZER_TIMEOUT` | `300` | Seconds to wait for each model answer |
| `HOST_UID` / `HOST_GID` | `10001` | User/group the analyzer runs as (Linux: your own) |

## Troubleshooting

- `... is not in the Ollama volume yet`: run the `pull` command.
- `Ollama is not reachable`: start one Ollama profile first, and check `docker compose -f compose.analysis.yaml ps`.
- `main is at …, not the expected …`: verify the selected source/ref and pin. Select the intended existing revision, or deliberately clear/change `SOURCE_EXPECTED_HEAD`; do not reset a working branch just to satisfy an old demonstration pin.
- `input_too_large`: A's character-based prompt estimate exceeds the configured context budget. The current project example uses 16384 because 8192 refused long file prompts; larger contexts need more memory and automatic chunking is not implemented. For an integrated failed task, follow [C's configuration-change procedure](C_RUNTIME.md#context-changes-after-a-failure), not Retry under different settings.
- `Permission denied` writing `/data` on Linux: export `HOST_UID`/`HOST_GID` and create the output folder before the run.
- Is the GPU in use? Run `docker compose -f compose.analysis.yaml --profile nvidia exec ollama-nvidia ollama ps` during a run and look at the PROCESSOR column.
- Builds need no buildx/BuildKit; the classic builder works.

The corrected `a-prompts-v1.1` / `a-analyser-0.2` provider completed the later integrated 20-unit run on this project, as described in [C runtime verification](C_RUNTIME.md#verification-scope-and-remaining-limits). A's earlier Linux/demo-source timing and resource measurements retain their own scope. Source-quote existence checks do not establish a correct reason or decision; review unsupported adoption claims, maintenance noise, grouping dates and semantic duplicates separately.
