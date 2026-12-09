#!/bin/bash
set -e
source /home/keyan/TYY/env.sh
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
cd /home/keyan/TYY/thesis-experiments/full-target-timing-20261209
exec /home/keyan/TYY/.venv/bin/python -u runner.py
