#!/usr/bin/env bash
set -euo pipefail
source /home/keyan/TYY/env.sh
root=/home/keyan/TYY/thesis-experiments
run=$root/optimization-20261207
export PYTHONPATH="$run/code:$root/redesign-20261207/code:$root/full-analysis-code"
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2
while [[ ! -s "$run/reference-features.npz" ]]; do
  if ! kill -0 3816274 2>/dev/null; then echo "Reference feature process stopped before cache completion"; exit 1; fi
  sleep 15
done
CUDA_VISIBLE_DEVICES=5 /home/keyan/TYY/.venv/bin/python -u "$run/code/optimization_score.py" "$root/redesign-20261207" "$run/references" "$run/reference-features.npz" "$run/scores" > "$run/scoring.log" 2>&1
date -Is > "$run/scoring-complete.txt"
