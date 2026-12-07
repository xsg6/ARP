#!/usr/bin/env bash
set -euo pipefail
source /home/keyan/TYY/env.sh
e=/home/keyan/TYY/thesis-experiments
n=$e/redesign-20261207
export PYTHONPATH="$n/code:$e/full-analysis-code" CUDA_VISIBLE_DEVICES=0 HF_HUB_OFFLINE=1
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2
while [[ ! -s "$n/features-batched.npz" ]]; do
    if ! kill -0 1487948 2>/dev/null; then exit 1; fi
    sleep 15
done
/home/keyan/TYY/.venv/bin/python -u "$n/code/redesign_injection.py" "$n/pool-v2/manifest.jsonl" "$n/features-batched.npz" \
    "$e/full-suite-combined/roster.jsonl" /home/keyan/TYY/models/Qwen2.5-Coder-7B-Instruct \
    "$e/rq5-full-injection/adapter.pt" "$n/residual-injection"

