#!/usr/bin/env bash
set -euo pipefail
source /home/keyan/TYY/env.sh
root=/home/keyan/TYY/thesis-experiments
run=$root/optimization-20261207
export PYTHONPATH="$run/code:$root/full-analysis-code"
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2
/home/keyan/TYY/.venv/bin/python -u "$run/code/build_reference_supervision.py" "$root/full-suite-combined" "$root/redesign-20261207/pool-v2" /home/keyan/TYY/models "$run/references"
CUDA_VISIBLE_DEVICES=5 /home/keyan/TYY/.venv/bin/python -u "$run/code/optimization_encode.py" "$run/references/encoding-manifest.jsonl" "$run/reference-features.npz" /home/keyan/TYY/models --gpu-memory 10GiB --batch-size 1
date -Is > "$run/reference-complete.txt"
