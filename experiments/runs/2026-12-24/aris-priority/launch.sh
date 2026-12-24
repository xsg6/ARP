#!/usr/bin/env bash
set -e
umask 077
cd "$(dirname "$0")"
base=$PWD
source ../../env.sh >/dev/null
cd "$base"
export CUDA_VISIBLE_DEVICES='' OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false PYTHONHASHSEED=0
set -u
exec 9>controller.lock
flock -n 9 || exit 75
exec taskset -c 34 ionice -c 3 nice -n 19 python -B -u batch.py "$1"
