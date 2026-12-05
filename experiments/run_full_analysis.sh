#!/usr/bin/env bash
set -euo pipefail

base=$(cd -- "${1:?Usage: run_full_analysis.sh TYY_ROOT public|public-core|public-cached|overflow|reconstruction|injection}" && pwd)
stage=${2:?Specify the experiment stage}
code=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$base/env.sh"
export HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=6 MKL_NUM_THREADS=6 OPENBLAS_NUM_THREADS=6
export PYTHONPATH="$code${PYTHONPATH:+:$PYTHONPATH}"
root="$base/thesis-experiments"
main="$root/full-suite-01"
lang="$root/full-suite-lang25"
overflow="$root/full-suite-overflow"
combined="$root/full-suite-combined"
public="$root/public-expanded-01"
models="$base/models"
generator="$models/Qwen2.5-Coder-7B-Instruct"
budgets=(30 60 120 240 480)
seeds=(11 23 37 53 71)

await_file() {
    local artifact=$1 pid_file=$2
    until [[ -s "$artifact" ]]; do
        if [[ ! -s "$pid_file" ]] || ! kill -0 "$(cat "$pid_file")" 2>/dev/null; then
            echo "Missing $artifact after the producer stopped. Inspect the run logs and resume the producer." >&2
            return 1
        fi
        sleep 30
    done
}

extract_features() {
    local manifest=$1 output=$2
    [[ ! -s "$output" || ! -s "$output.json" ]] || return 0
    python "$code/encode_resumable.py" "$manifest" "$output" "$models" --context 1024 --shard-size 32
}

has_classes() {
    python - "$1" "$2" <<'PY'
import sys
from collections import defaultdict
from pathlib import Path
from public_pilot import read_rows

rows = read_rows(Path(sys.argv[1]))
labels = defaultdict(set)
for row in rows:
    if sys.argv[2] == "all" or row["passed"] or row["split"] == "test":
        labels[row["split"]].add(row["correct"])
print("Label eligibility", dict(labels))
sys.exit(int(labels["train"] != {0, 1} or labels["cal"] != {0, 1} or not labels["test"]))
PY
}

run_assessment() {
    local manifest=$1 cache=$2 roster=$3 out=$4 order=$5 scope=$6
    if ! has_classes "$manifest" "$scope"; then
        printf '%s\n' 'Training or calibration lacks one label or the test cohort has no eligible candidates.' >"$out.blocked.txt"
        return 0
    fi
    local temp
    if [[ ! -s "$out/settings.json" ]]; then
        temp=$(mktemp -d "$(dirname "$out")/.assessment.XXXXXXXX")
        python "$code/evaluate.py" "$manifest" "$cache" "$temp/results" --roster "$roster" \
            --backend paper --device cpu --train-on "$scope" --order-baseline "$order" \
            --seeds "${seeds[@]}" --budgets "${budgets[@]}" --reward .25 --threshold .5 --k 10 \
            --select-fixed --manuscript-schedule --extended-studies
        mv "$temp/results" "$out"
        rmdir "$temp"
    fi
    python "$code/report.py" "$out"
}

public_analysis() {
    local out="$public/analysis" manifest roster jar
    await_file "$public/evaluation_manifest.jsonl" "$public/run.pid"
    mkdir -p "$out"
    exec 9>"$out/.lock"
    flock -n 9
    manifest="$public/evaluation_manifest.jsonl"
    roster="$public/evaluation_roster.jsonl"
    extract_features "$manifest" "$out/features.npz"
    jar="$base/tools/ods-coming/coming-5.2.0-jar-with-dependencies.jar"
    if [[ -s "$jar" ]] && python -c 'import xgboost' 2>/dev/null; then
        python "$code/full_analysis.py" "$public" "$out" ods-sources --workers 4
        if [[ $(wc -l <"$out/ods-input.jsonl") -eq $(wc -l <"$manifest") ]] &&
            { [[ -s "$out/ods-scores.jsonl" ]] || python "$code/ods.py" "$out/ods-input.jsonl" "$jar" "$out/ods-scores.jsonl.tmp"; }; then
            if [[ ! -s "$out/ods-scores.jsonl" ]]; then
                mv "$out/ods-scores.jsonl.tmp" "$out/ods-scores.jsonl"
                mv "$out/ods-scores.jsonl.tmp.settings.json" "$out/ods-scores.jsonl.settings.json"
            fi
            manifest="$out/ods-scores.jsonl"
        else
            printf '%s\n' 'ODS extraction failed or did not cover every scored candidate.' >"$out/ods.blocked.txt"
        fi
    fi
    run_assessment "$manifest" "$out/features.npz" "$roster" "$out/labelled-plausible" source_order plausible
    run_assessment "$manifest" "$out/features.npz" "$roster" "$out/labelled-all" source_order all
    if python "$code/full_analysis.py" "$public" "$out/alternate-dataset" alternate --seed 731; then
        run_assessment "$out/alternate-dataset/manifest.jsonl" "$out/features.npz" \
            "$out/alternate-dataset/roster.jsonl" "$out/alternate-calibration" source_order plausible
    fi
    date --iso-8601=seconds >"$out/complete.txt"
}

public_core_analysis() {
    local cache="$public/analysis/features.npz" out="$public/core-analysis" seed cohort
    await_file "$cache" "$public/analysis-stage.pid"
    await_file "$cache.json" "$public/analysis-stage.pid"
    mkdir -p "$out"
    exec 9>"$out/.lock"
    flock -n 9
    run_assessment "$public/evaluation_manifest.jsonl" "$cache" "$public/evaluation_roster.jsonl" \
        "$out/original-all" source_order all
    for seed in 57 731; do
        cohort="$out/split-$seed"
        if python "$code/full_analysis.py" "$public" "$cohort" alternate --seed "$seed"; then
            run_assessment "$cohort/manifest.jsonl" "$cache" "$cohort/roster.jsonl" \
                "$out/calibrated-plausible-$seed" source_order plausible
        fi
    done
    date --iso-8601=seconds >"$out/complete.txt"
}

public_cached_analysis() {
    local cache="$public/analysis/features.npz" out="$public/core-analysis" seed cohort
    await_file "$out/complete.txt" "$public/core-stage.pid"
    await_file "$public/ods-independent/complete.txt" "$public/ods-independent/resume-01.pid"
    exec 9>"$out/.cached.lock"
    flock -n 9
    run_assessment "$public/evaluation_manifest.jsonl" "$cache" "$public/evaluation_roster.jsonl" \
        "$out/original-all-cached" source_order all
    for seed in 57 731; do
        cohort="$out/split-$seed"
        run_assessment "$cohort/manifest.jsonl" "$cache" "$cohort/roster.jsonl" \
            "$out/calibrated-plausible-$seed-cached" source_order plausible
    done
    run_assessment "$public/ods-independent/ods-scores.jsonl" "$cache" "$public/evaluation_roster.jsonl" \
        "$out/original-all-with-ods-cached" source_order all
    date --iso-8601=seconds >"$out/cached-complete.txt"
}

overflow_analysis() {
    await_file "$main/generation-complete.json" "$main/generation.pid"
    await_file "$lang/generation-complete.json" "$lang/run.pid"
    python "$code/full_analysis.py" "$main" "$overflow" overflow-inputs
    if [[ -s "$overflow/roster.jsonl" ]]; then
        export CUDA_VISIBLE_DEVICES="${TYY_RQ5_GPUS:-2,5}"
        for attempt in 1 2 3; do
            if python "$code/full_suite.py" "$overflow" generate "$generator" --max-input-tokens 8192 --batch-size 2; then break; fi
            echo "Overflow generation failed on attempt $attempt" >&2
            sleep 45
        done
        test -s "$overflow/generation-complete.json"
        python "$code/full_suite.py" "$overflow" validate --follow --workers 6
    fi
    date --iso-8601=seconds >"$overflow/complete.txt"
}

reconstruction_analysis() {
    await_file "$main/generation-complete.json" "$main/generation.pid"
    await_file "$lang/generation-complete.json" "$lang/run.pid"
    await_file "$overflow/complete.txt" "$root/full-suite-overflow.pid"
    for name in "$main" "$lang"; do
        for pid_file in "$name/validation.pid" "$name/controls.pid"; do
            while [[ -s "$pid_file" ]] && kill -0 "$(cat "$pid_file")" 2>/dev/null; do sleep 30; done
        done
        # Existing completed checkpoints are skipped. Transient validation failures retain both attempt logs.
        python "$code/full_suite.py" "$name" validate --follow --workers 8
        python "$code/full_suite.py" "$name" validate --controls --workers 4
    done
    python "$code/full_analysis.py" "$main" "$combined" assemble "$lang" --overflow "$overflow"
    local out="$combined/analysis"
    local review=()
    if [[ -s "$combined/independent-verdicts.jsonl" ]]; then review+=(--verdicts "$combined/independent-verdicts.jsonl"); fi
    local jar="$base/tools/asm/asm-9.7.1.jar"
    if [[ -s "$jar" ]] && python "$code/audit_bytecode.py" "$combined" "$combined/bytecode-audit" "$jar" "${review[@]}"; then
        if [[ -s "$combined/bytecode-audit/verdicts.jsonl" ]]; then review+=(--verdicts "$combined/bytecode-audit/verdicts.jsonl"); fi
    else
        printf '%s\n' 'Compiled output adjudication could not complete. See the experiment log.' >"$combined/bytecode-audit.blocked.txt"
    fi
    python "$code/full_analysis.py" "$combined" "$out" manifest --split-seed 57 "${review[@]}"
    python "$code/full_analysis.py" "$combined" "$out/alternate-dataset" manifest --split-seed 731 "${review[@]}"
    if has_classes "$out/manifest.jsonl" all; then
        extract_features "$out/manifest.jsonl" "$out/features.npz"
        run_assessment "$out/manifest.jsonl" "$out/features.npz" "$out/roster.jsonl" "$out/adjudicated-all" generation all
        run_assessment "$out/manifest.jsonl" "$out/features.npz" "$out/roster.jsonl" "$out/adjudicated-plausible" generation plausible
        run_assessment "$out/alternate-dataset/manifest.jsonl" "$out/features.npz" "$out/alternate-dataset/roster.jsonl" \
            "$out/adjudicated-alternate" generation all
    else
        printf '%s\n' 'Reconstructed candidate labels do not support a fitted and calibrated ranking evaluation.' >"$out/ranking.blocked.txt"
    fi
    date --iso-8601=seconds >"$out/complete.txt"
}

injection_analysis() {
    local run="$root/rq5-full-injection" out="$combined/analysis" arm path
    local cache="${TYY_RQ5_FEATURE_CACHE:-$out/features.npz}"
    local ready="${TYY_RQ5_ASSESSMENT_COMPLETE:-$out/complete.txt}"
    local producer="${TYY_RQ5_ASSESSMENT_PID:-$root/full-suite-analysis.pid}"
    await_file "$ready" "$producer"
    mkdir -p "$run"
    exec 9>"$run/.lock"
    flock -n 9
    export CUDA_VISIBLE_DEVICES="${TYY_RQ5_GPUS:-2,5}"
    python "$code/full_analysis.py" "$combined" "$run" injection-inputs
    if [[ ! -s "$run/adapter.pt" ]]; then
        if [[ ! -s "$cache" && -z "${TYY_RQ5_FEATURE_CACHE:-}" ]]; then extract_features "$out/manifest.jsonl" "$cache"; fi
        test -s "$cache"
        printf 'RQ5 feature cache %s\n' "$cache"
        python "$code/injection.py" train "$out/manifest.jsonl" "$cache" "$run/adapter.pt.tmp" \
            --model "$generator" --revision local --device cuda --max-memory-gib 9 --epochs 1 --lr .001 --seed 11
        mv "$run/adapter.pt.tmp" "$run/adapter.pt"
    fi
    for arm in baseline injected; do
        path="$run/$arm"
        local adapter=()
        if [[ "$arm" == injected ]]; then adapter+=(--adapter "$run/adapter.pt"); fi
        python "$code/full_suite.py" "$path" generate "$generator" --draws 50 --batch-size 5 --max-input-tokens 8192 --seed 11 "${adapter[@]}"
        python "$code/full_suite.py" "$path" validate --follow --workers 8
        python "$code/full_analysis.py" "$path" "$path/analysis" manifest --split-seed 57
    done
    python "$code/full_analysis.py" "$run/baseline" "$run" injection-bounds "$run/injected"
    date --iso-8601=seconds >"$run/complete.txt"
}

case "$stage" in
    public) public_analysis ;;
    public-core) public_core_analysis ;;
    public-cached) public_cached_analysis ;;
    overflow) overflow_analysis ;;
    reconstruction) reconstruction_analysis ;;
    injection) injection_analysis ;;
    *) exit 2 ;;
esac
