#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
/home/keyan/TYY/.venv/bin/python -u /home/keyan/TYY/thesis-experiments/optimization-20261207/code/optimization_evaluate.py /home/keyan/TYY/thesis-experiments/redesign-20261207 /home/keyan/TYY/thesis-experiments/optimization-20261207/hard-negative-evaluation /home/keyan/TYY/thesis-experiments/optimization-20261207/hard-negative-scores
