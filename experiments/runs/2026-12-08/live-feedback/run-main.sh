#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/home/keyan/TYY/thesis-experiments/live-feedback-20261208/code:/home/keyan/TYY/thesis-experiments/optimization-20261207/code:/home/keyan/TYY/thesis-experiments/full-analysis-code
cd /home/keyan/TYY/thesis-experiments/live-feedback-20261208
/home/keyan/TYY/.venv/bin/python -u code/live_e2e_run.py /home/keyan/TYY/thesis-experiments/live-feedback-20261208 /home/keyan/TYY/thesis-experiments/redesign-20261207 /home/keyan/TYY/thesis-experiments/full-suite-combined
/home/keyan/TYY/.venv/bin/python -u analysis-code/live_e2e_analyze.py /home/keyan/TYY/thesis-experiments/live-feedback-20261208 /home/keyan/TYY/thesis-experiments/redesign-20261207
