#!/usr/bin/env bash
set -euo pipefail
source /home/keyan/TYY/env.sh
root=/home/keyan/TYY/thesis-experiments
run=$root/optimization-20261207
export PYTHONPATH="$run/code:$root/full-analysis-code"
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2
while [[ ! -s "$run/scores/complete.json" ]]; do
 if ! kill -0 3858297 2>/dev/null; then echo "Scoring pipeline stopped before completion"; exit 1; fi
 sleep 10
done
/home/keyan/TYY/.venv/bin/python -u "$run/code/optimization_evaluate.py" "$root/redesign-20261207" "$run/development-evaluation" "$run/scores" "$run/calibration-ablation"
date -Is > "$run/development-evaluation-complete.txt"
