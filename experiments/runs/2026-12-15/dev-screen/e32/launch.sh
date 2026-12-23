#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
base="$PWD"
umask 077
source ../../../env.sh >/dev/null
cd "$base"
export CUDA_VISIBLE_DEVICES='' OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0
export TOKENIZERS_PARALLELISM=false
set -u
exec 9>driver.local
flock -n 9 || exit 75
case "$1" in
  prepare|verify|run) exec taskset -c 34 ionice -c 3 nice -n 18 python -B -u run.py "$1" ;;
  report) exec taskset -c 34 ionice -c 3 nice -n 18 python -B -u report.py ;;
  *) exit 2 ;;
esac
