#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/home/keyan/TYY/thesis-experiments/live-e2e-repairable-20261207/code:/home/keyan/TYY/thesis-experiments/optimization-20261207/code:/home/keyan/TYY/thesis-experiments/full-analysis-code
/home/keyan/TYY/.venv/bin/python -u /home/keyan/TYY/thesis-experiments/live-e2e-repairable-20261207/code/live_e2e_run.py /home/keyan/TYY/thesis-experiments/live-e2e-repairable-20261207 /home/keyan/TYY/thesis-experiments/redesign-20261207 /home/keyan/TYY/thesis-experiments/full-suite-combined
