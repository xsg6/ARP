#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
base="$PWD"
umask 077
source ../../../env.sh >/dev/null
cd "$base"
export CUDA_VISIBLE_DEVICES='' OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0
exec 9>driver.local
flock -n 9 || exit 75
cpu="$(cat ../e21/core.local)"
function stage_job {
  if [ "$#" -eq 2 ]; then
    taskset -c "$cpu" ionice -c 3 nice -n 18 python -B -u "$1" "$2"
  else
    taskset -c "$cpu" ionice -c 3 nice -n 18 python -B -u "$1"
  fi
}
case "$1" in
  sanity) stage_job replay.py sanity ;;
  run)
    for f in sealed.json models.json schedule.json summary.json; do test ! -e "$f" || exit 73; done
    stage_job replay.py run || exit 74
    stage_job verify.py
    ;;
  check)
    stage_job replay.py check
    stage_job verify.py
    ;;
  *) exit 2 ;;
esac
