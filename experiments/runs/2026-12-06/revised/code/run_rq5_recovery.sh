#!/usr/bin/env bash
set -euo pipefail

base=${1:?Usage: run_rq5_recovery.sh TYY_ROOT RECOVERY_CODE_DIRECTORY}
code=${2:?missing recovery code directory}
source "$base/env.sh"
experiments="$base/thesis-experiments"
root="$experiments/rq5-full-injection"
staged="$experiments/full-analysis-code"
model="$base/models/Qwen2.5-Coder-7B-Instruct"
export HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1 PYTHONPATH="$staged"
mkdir -p "$root/recovery"
exec 9>"$root/.lock"
flock -n 9
test -s "$root/adapter.pt"
test -s "$root/baseline/analysis/coverage.json"
if [[ -s "$root/complete.txt" ]]; then
    printf 'RQ5 already finished at %s\n' "$(cat "$root/complete.txt")"
    exit 0
fi

prepare_arm() {
    local arm=$1
    mkdir -p "$arm" "$arm/work"
    for item in roster.jsonl controls references; do
        if [[ ! -e "$arm/$item" ]]; then
            ln -s "$root/injected/$item" "$arm/$item"
        fi
    done
}

run_arm() {
    local arm=$1 placement=$2 layers=$3 logfile
    logfile=$(mktemp "$arm/generate.XXXXXXXX.log")
    printf '%s Running %s with resident layers %s; log %s\n' "$(date -Is)" "$placement" "$layers" "$logfile"
    if python "$code/full_suite.py" "$arm" generate "$model" --draws 50 --batch-size 5 \
            --max-input-tokens 8192 --seed 11 --adapter "$root/adapter.pt" \
            --inference-placement "$placement" --resident-layers "$layers" \
            --verify-baseline "$root/baseline" >"$logfile" 2>&1; then
        return 0
    fi
    tail -12 "$logfile" >&2
    if grep -qiE 'out of memory|cudaErrorMemoryAllocation' "$logfile"; then return 99; fi
    return 1
}

finish_validation() {
    local arm=$1
    python "$code/full_suite.py" "$arm" validate --follow --workers 8
    python "$staged/full_analysis.py" "$arm" "$arm/analysis" manifest --split-seed 57
    printf '%s\n' "$arm" >"$root/recovery/fully-validated-arm.txt"
    date -Is >"$arm/validation-complete.txt"
}

read -r gpu free < <(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits \
    | awk -F, '{print $1, $2+0}' | sort -k2,2nr | head -1)
if (( free >= 5000 )); then
    export CUDA_VISIBLE_DEVICES="$gpu"
    arm="$root/recovery/injected-cuda-$gpu"
    prepare_arm "$arm"
    printf 'Using GPU %s (%s MiB free) and offloading BF16 weights to system RAM.\n' "$gpu" "$free"
    layers=(2 0)
    if (( free >= 7000 )); then layers=(4 "${layers[@]}"); fi
    for n in "${layers[@]}"; do
        if run_arm "$arm" cuda-offload "$n"; then
            finish_validation "$arm"
            exit 0
        else
            status=$?
            if (( status != 99 )); then exit "$status"; fi
            printf 'CUDA allocation failed; reducing resident GPU weights immediately.\n' >&2
        fi
    done
fi

printf 'Starting a CPU run with the same BF16 model and adapter. GPU checkpoints remain available.\n'
export CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=12 MKL_NUM_THREADS=12
arm="$root/recovery/injected-cpu"
prepare_arm "$arm"
run_arm "$arm" cpu 0
finish_validation "$arm"
