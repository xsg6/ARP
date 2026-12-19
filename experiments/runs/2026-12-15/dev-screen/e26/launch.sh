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
cpu="$(cat ../e21/core.local)"
function cpu_job { taskset -c "$cpu" ionice -c 3 nice -n 18 python -B -u "$1" "$2"; }
case "$1" in
  prepare) cpu_job replicas.py prepare ;;
  run)
    test -s sealed.json
    test ! -e finished.json
    cpu_job replicas.py run
    cpu_job check.py report
    ;;
  check) cpu_job check.py check ;;
  report) cpu_job check.py report ;;
  *) exit 2 ;;
esac
