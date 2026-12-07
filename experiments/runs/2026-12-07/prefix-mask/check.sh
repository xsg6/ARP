#!/bin/bash
set -euo pipefail
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/home/keyan/TYY/thesis-experiments/prefix-mask-20261207/code:/home/keyan/TYY/thesis-experiments/optimization-20261207/code:/home/keyan/TYY/thesis-experiments/full-analysis-code
/home/keyan/TYY/.venv/bin/python /home/keyan/TYY/thesis-experiments/prefix-mask-20261207/code/check_prefix_mask.py /home/keyan/TYY/thesis-experiments/prefix-mask-20261207/implementation-check.json
