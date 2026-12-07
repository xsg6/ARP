#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/home/keyan/TYY/thesis-experiments/live-e2e-20261207/code:/home/keyan/TYY/thesis-experiments/optimization-20261207/code:/home/keyan/TYY/thesis-experiments/full-analysis-code
export CUDA_VISIBLE_DEVICES=1
exec /home/keyan/TYY/.venv/bin/python -u /home/keyan/TYY/thesis-experiments/live-e2e-20261207/code/live_e2e_features.py /home/keyan/TYY/thesis-experiments/live-e2e-20261207 /home/keyan/TYY/thesis-experiments/optimization-20261207 /home/keyan/TYY/models --gpu 1
