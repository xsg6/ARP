#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/home/keyan/TYY/thesis-experiments/live-e2e-20261207/code:/home/keyan/TYY/thesis-experiments/optimization-20261207/code:/home/keyan/TYY/thesis-experiments/full-analysis-code
exec /home/keyan/TYY/.venv/bin/python -u /home/keyan/TYY/thesis-experiments/stage-cost-20261207/code/stage_cost_diagnostic.py /home/keyan/TYY/thesis-experiments/redesign-20261207 /home/keyan/TYY/thesis-experiments/optimization-20261207 /home/keyan/TYY/thesis-experiments/stage-cost-20261207/results
