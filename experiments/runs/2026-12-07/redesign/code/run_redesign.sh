#!/usr/bin/env bash
set -euo pipefail
source /home/keyan/TYY/env.sh
root=/home/keyan/TYY/thesis-experiments
run=$root/redesign-20261207
python=/home/keyan/TYY/.venv/bin/python
export PYTHONPATH="$run/code:$root/full-analysis-code"
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2 HF_HUB_OFFLINE=1
while [[ ! -s "$run/features-batched.npz" ]]; do
    if ! kill -0 1487948 2>/dev/null; then
        echo "Feature process exited before its final cache. Inspect features-batched.log."
        exit 1
    fi
    sleep 15
done
CUDA_VISIBLE_DEVICES=5 "$python" -u "$run/code/redesign_score.py" "$run/pool-v2/manifest.jsonl" \
    "$run/features-batched.npz" "$run/scores" --device cuda > "$run/scoring.log" 2>&1
"$python" -u "$run/code/redesign_replay.py" "$run/pool-v2" "$run/scores" "$run/replay" > "$run/replay.log" 2>&1
"$python" -u "$run/code/redesign_live.py" "$root/full-suite-combined" "$run/pool-v2" "$run/replay" "$run/live-60s" \
    --workers 8 --budget 60 > "$run/live-60s.log" 2>&1
date -Is > "$run/main-complete.txt"

