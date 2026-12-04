#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "${1:?Usage: run_public_pilot.sh TYY_ROOT RUN_DIRECTORY}" && pwd)"
run="$(cd -- "${2:?Run directory must contain validation.jsonl and roster.jsonl}" && pwd)"
code="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$base/env.sh"
export HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

exec 9>"$run/.analysis.lock"
flock -n 9
python "$code/public_pilot.py" consolidate "$run"
input="$run/evaluation_manifest.jsonl"
test -s "$input"
(
    date --iso-8601=seconds
    git -C "$code" rev-parse HEAD
    uname -srm
    java -version 2>&1
    nvidia-smi --query-gpu=index,name,driver_version,memory.free --format=csv,noheader
    sha256sum "$input" "$run/evaluation_roster.jsonl" "$code/"{public_pilot,prepare,evaluate}.py
    sha256sum "$base/models/"*/download-manifest.json
    python -m pip freeze
) > "$run/runtime.txt"

if [[ ! -s "$run/features.npz" || ! -s "$run/features.npz.json" ]]; then
    temporary="$(mktemp -d "$run/.features.XXXXXXXX")"
    models="$base/models"
    encoder=(python "$code/prepare.py" encode "$input" "$temporary/features.npz"
        --encoder "$models/unixcoder-base" --encoder-revision local
        --decoders "$models/Qwen2.5-Coder-1.5B" "$models/Qwen2.5-Coder-7B" "$models/Qwen2.5-Coder-0.5B"
        --decoder-revisions local local local --context 1024)
    if [[ -n "${TYY_PILOT_GPU_PAIR:-}" ]]; then
        export CUDA_VISIBLE_DEVICES="$TYY_PILOT_GPU_PAIR"
        encoder+=(--device cuda --max-memory-gib 9)
    else
        encoder+=(--device cpu)
    fi
    printf 'Feature extraction started %s\n' "$(date --iso-8601=seconds)"
    "${encoder[@]}"
    mv -- "$temporary/features.npz" "$temporary/features.npz.json" "$run/"
    rmdir "$temporary"
fi

if [[ ! -s "$run/results/settings.json" ]]; then
    temporary="$(mktemp -d "$run/.evaluation.XXXXXXXX")"
    printf 'Scoring and replay started %s\n' "$(date --iso-8601=seconds)"
    python "$code/evaluate.py" "$input" "$run/features.npz" "$temporary/results" \
        --roster "$run/evaluation_roster.jsonl" --extended-studies --order-baseline source_order \
        --backend paper --device cpu --train-on all --seeds 11 23 37 53 71 \
        --budgets 30 60 120 240 480 --reward 0.25 --threshold 0.5 --k 10
    mv -- "$temporary/results" "$run/results"
    rmdir "$temporary"
fi

python "$code/report.py" "$run/results"
printf 'PUBLIC_PILOT_COMPLETE %s\n' "$(date --iso-8601=seconds)"
