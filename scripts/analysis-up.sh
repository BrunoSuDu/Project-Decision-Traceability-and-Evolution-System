#!/usr/bin/env sh
# Linux/macOS shortcut for the Part A analysis: picks an Ollama profile for this
# machine, starts it, downloads the model once and runs the pipeline.
# Override the detection with ANALYSIS_PROFILE=nvidia|amd|cpu.
# Windows: use the docker compose commands in docs/runbooks/A_ANALYSIS_DOCKER.md.
set -eu

cd "$(dirname "$0")/.."
compose="docker compose -f compose.analysis.yaml"

detect_profile() {
    if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
        if docker info 2>/dev/null | grep -qi nvidia || [ -e /etc/cdi/nvidia.yaml ] || [ -e /var/run/cdi/nvidia.yaml ]; then
            echo nvidia
            return
        fi
        echo "NVIDIA GPU found, but Docker has no NVIDIA runtime (nvidia-container-toolkit); using cpu." >&2
    fi
    if [ -e /dev/kfd ] && command -v lspci >/dev/null 2>&1 \
            && lspci | grep -iE 'vga|3d|display' | grep -qiE 'amd|ati'; then
        echo amd
        return
    fi
    echo cpu
}

profile="${ANALYSIS_PROFILE:-$(detect_profile)}"
case "$profile" in
    nvidia|amd|cpu) ;;
    *) echo "ANALYSIS_PROFILE must be nvidia, amd or cpu, not '$profile'." >&2; exit 2 ;;
esac
echo "Ollama profile: $profile"
[ "$profile" = amd ] && echo "Note: the AMD profile is provided but has not been verified." >&2

# Run the analyzer as the current user so the output files stay theirs.
HOST_UID="$(id -u)"
HOST_GID="$(id -g)"
OUTPUT_DIR="${OUTPUT_DIR:-./.local/analysis}"
export HOST_UID HOST_GID OUTPUT_DIR
mkdir -p "$OUTPUT_DIR"

$compose --profile "$profile" up -d --build --wait "ollama-$profile"
$compose run --rm --build analyzer pull
$compose run --rm analyzer run
echo "Results are in $OUTPUT_DIR (commits.json, units.json, analyses.json, run.json)."
echo "Stop Ollama with: $compose --profile $profile down   (the model volume is kept)"
