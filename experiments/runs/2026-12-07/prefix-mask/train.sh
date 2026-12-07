#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/home/keyan/TYY/thesis-experiments/prefix-mask-20261207/code:/home/keyan/TYY/thesis-experiments/optimization-20261207/code:/home/keyan/TYY/thesis-experiments/full-analysis-code
exec /home/keyan/TYY/.venv/bin/python -u /home/keyan/TYY/thesis-experiments/prefix-mask-20261207/code/optimization_score_masked.py /home/keyan/TYY/thesis-experiments/redesign-20261207 /home/keyan/TYY/thesis-experiments/optimization-20261207/references-verified /home/keyan/TYY/thesis-experiments/optimization-20261207/reference-features-verified.npz /home/keyan/TYY/thesis-experiments/prefix-mask-20261207/scores
