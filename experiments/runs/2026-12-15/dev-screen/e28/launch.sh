#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
base="$PWD"
umask 077
source ../../../env.sh >/dev/null
cd "$base"
export CUDA_VISIBLE_DEVICES='' OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0
export TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1
set -u
exec 9>driver.local
flock -n 9 || exit 75
cpu="$(cat ../e21/core.local)"
test "$cpu" = '34'
function run_low_priority { taskset -c "$cpu" ionice -c 3 nice -n 18 python -B -u "$@"; }
case "$1" in
  prepare) test ! -e sealed.json; run_low_priority smoke.py; run_low_priority run.py prepare ;;
  run) test -s sealed.json; test ! -e finished.json; run_low_priority run.py run; run_low_priority report.py ;;
  report) test -s finished.json; run_low_priority report.py ;;
  *) exit 2 ;;
esac
