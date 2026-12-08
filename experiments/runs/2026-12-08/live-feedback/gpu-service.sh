#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/home/keyan/TYY/thesis-experiments/live-feedback-20261208/code:/home/keyan/TYY/thesis-experiments/optimization-20261207/code:/home/keyan/TYY/thesis-experiments/full-analysis-code
cd /home/keyan/TYY/thesis-experiments/live-feedback-20261208
export CUDA_VISIBLE_DEVICES=1,5
exec /home/keyan/TYY/.venv/bin/python -u code/live_e2e_features.py /home/keyan/TYY/thesis-experiments/live-feedback-20261208 /home/keyan/TYY/thesis-experiments/optimization-20261207 /home/keyan/TYY/models --gpu 1
