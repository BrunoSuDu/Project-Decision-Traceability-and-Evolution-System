# Part A analysis in Docker

Runs member A's pipeline (extract commits -> build evidence and change sets -> LLM analysis) against the demonstration repository, with Ollama in a container. Defined in [compose.analysis.yaml](../../compose.analysis.yaml). Recorded 2026-10-25.

## Services

| Service | Profile | What it does |
| --- | --- | --- |
| `ollama-nvidia` | `nvidia` | `ollama/ollama:0.40.3` with the NVIDIA GPU |
| `ollama-amd` | `amd` | `ollama/ollama:0.40.3-rocm` with `/dev/kfd` and `/dev/dri`. **Provided but unverified**: no AMD GPU was available |
| `ollama-cpu` | `cpu` | `ollama/ollama:0.40.3` on the CPU only (slow) |
| `analyzer` | `tools` | The pipeline. Demo repo mounted read-only at `/repo`, output folder at `/data` |
| `tests` | `test` | The standard-library tests with scripted providers; needs no GPU and no Ollama |

Start exactly one Ollama profile. All three answer as `ollama` on the Compose network and share the named volume `iacd-analysis_ollama_models`, so the model downloads once. No port is published to the host.

**Native Ollama:** a natively installed Ollama does not conflict with the container on ports, but it competes for GPU memory while it has a model loaded. Check it with `ollama ps`. If a model is listed, stop the native service before the run (Linux: `sudo systemctl stop ollama`; start it again afterwards with `sudo systemctl start ollama`).

## Prerequisites

- Docker Engine with Compose v2, or Docker Desktop.
- NVIDIA profile on Linux: NVIDIA driver plus nvidia-container-toolkit. On Windows: Docker Desktop with the WSL 2 backend and a current NVIDIA driver (not verified by the team).
- AMD profile: Linux only, with a ROCm-supported GPU; some cards need `HSA_OVERRIDE_GFX_VERSION`. Unverified.
- Disk: about 3.8 GB for the Ollama image, 3.3 GB for `qwen3.5:4b-q4_K_M` and about 0.2 GB for the analyzer image. See the README hardware table.

## Get the code and the pinned demo source

PowerShell or bash:

~~~sh
git clone https://github.com/BrunoSuDu/Project-Decision-Traceability-and-Evolution-System.git
cd Project-Decision-Traceability-and-Evolution-System
git switch feat/a-evidence-analysis
git clone https://github.com/BossCat9099/git-CI-tutorial-LAIA.git
git -C git-CI-tutorial-LAIA switch -C main 0c2d00869f78d4291e921abaa418f81433635527
~~~

The last command points the fresh clone's local `main` at the pinned demonstration snapshot. The analyzer refuses to run if `main` is anywhere else; set `SOURCE_EXPECTED_HEAD` to an empty value to analyse a different snapshot on purpose.

## Run (main instructions)

### Windows (PowerShell)

~~~powershell
New-Item -ItemType Directory -Force .local/analysis | Out-Null
docker compose -f compose.analysis.yaml --profile nvidia up -d --wait ollama-nvidia   # or: --profile cpu ... ollama-cpu
docker compose -f compose.analysis.yaml run --rm --build analyzer pull                 # first time only: downloads the model
docker compose -f compose.analysis.yaml run --rm analyzer run
docker compose -f compose.analysis.yaml --profile nvidia down                          # stops Ollama; the model volume is kept
~~~

### Linux / macOS (bash)

Pass your own user and group IDs, so that the output files belong to you:

~~~sh
export HOST_UID=$(id -u) HOST_GID=$(id -g)
mkdir -p .local/analysis
docker compose -f compose.analysis.yaml --profile nvidia up -d --wait ollama-nvidia   # or: amd / cpu
docker compose -f compose.analysis.yaml run --rm --build analyzer pull
docker compose -f compose.analysis.yaml run --rm analyzer run
docker compose -f compose.analysis.yaml --profile nvidia down
~~~

Shortcut: `./scripts/analysis-up.sh` does the same. It detects an NVIDIA GPU (driver and Docker runtime), then an AMD GPU (`/dev/kfd`), and otherwise uses `cpu`. Force a profile with `ANALYSIS_PROFILE=cpu ./scripts/analysis-up.sh`. macOS Docker has no GPU access, so it always uses `cpu`.

On Windows and macOS, Docker Desktop maps file ownership for bind mounts, so `HOST_UID`/`HOST_GID` are not needed (not verified by the team). Without them on Linux, the container runs as uid 10001 and cannot write to your output folder.

## Tests without a GPU

~~~sh
docker compose -f compose.analysis.yaml --profile test run --rm --build tests
~~~

The test service explicitly selects the extractor, builder, analysis and scorer modules
(`tests.test_extract_commits`, `tests.test_build_units`, `tests.test_analyze_units` and
`tests.test_score_analysis`). They use only the standard library and scripted providers;
no Ollama container is started. Selecting these modules keeps A's image independent of
the Web/database dependencies required by B's tests after the branches are combined.

With Python and Git installed, run the same checks from the repository root without
loading installed third-party packages:

~~~sh
python -S -B -X utf8 -m unittest -v tests.test_extract_commits tests.test_build_units tests.test_analyze_units tests.test_score_analysis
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

Set these as environment variables before `docker compose`, or in the `.env` file next to the compose file.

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
- `main is at …, not the expected …`: run the `git switch -C main <pinned>` step, or change `SOURCE_EXPECTED_HEAD`.
- `Permission denied` writing `/data` on Linux: export `HOST_UID`/`HOST_GID` and create the output folder before the run.
- Is the GPU in use? Run `docker compose -f compose.analysis.yaml --profile nvidia exec ollama-nvidia ollama ps` during a run and look at the PROCESSOR column.
- Builds need no buildx/BuildKit; the classic builder works.
