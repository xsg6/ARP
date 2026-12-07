#!/usr/bin/env bash
set -euo pipefail
source /home/keyan/TYY/env.sh
root=/home/keyan/TYY/thesis-experiments
run=$root/optimization-20261207
python=/home/keyan/TYY/.venv/bin/python
export PYTHONPATH="$run/code:$root/redesign-20261207/code:$root/full-analysis-code"
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2
"$python" -u "$run/code/build_reference_supervision.py" "$root/full-suite-combined" "$root/redesign-20261207/pool-v2" /home/keyan/TYY/models "$run/references-verified"
"$python" -u "$run/code/reference_reconcile.py" prepare "$run/references/encoding-manifest.jsonl" "$run/references-verified/encoding-manifest.jsonl" "$run/reference-supplement.jsonl"
while [[ ! -s "$run/reference-features.npz" ]]; do
 if ! kill -0 3819088 2>/dev/null; then echo "Initial encoder stopped before completion"; exit 1; fi
 sleep 10
done
CUDA_VISIBLE_DEVICES=5 "$python" -u "$run/code/optimization_encode.py" "$run/reference-supplement.jsonl" "$run/reference-supplement-features.npz" /home/keyan/TYY/models --gpu-memory 10GiB --batch-size 1
"$python" -u "$run/code/reference_reconcile.py" merge "$run/references/encoding-manifest.jsonl" "$run/references-verified/encoding-manifest.jsonl" "$run/reference-features-verified.npz" --first "$run/reference-features.npz" --second "$run/reference-supplement-features.npz"
CUDA_VISIBLE_DEVICES=5 "$python" -u "$run/code/optimization_score.py" "$root/redesign-20261207" "$run/references-verified" "$run/reference-features-verified.npz" "$run/scores" > "$run/scoring.log" 2>&1
date -Is > "$run/scoring-complete.txt"
