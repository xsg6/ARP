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
if [ ! -s core.local ]; then
  python -B - <<'PY' >core.local
import time,os
def calc():
    with open('/proc/stat') as f:
        return {int(v[0][3:]):list(map(int,v[1:9])) for v in map(str.split,f) if v and v[0].startswith('cpu') and v[0][3:].isdigit()}
a=calc();time.sleep(1);b=calc()
print(max(os.sched_getaffinity(0),key=lambda i:((b[i][3]-a[i][3])/max(1,sum(b[i])-sum(a[i])),i)))
PY
fi
cpu="$(cat core.local)"
function cpu_job { taskset -c "$cpu" ionice -c 3 nice -n 18 python -B -u "$1" "$2"; }
case "$1" in
  prepare)
    test ! -e finished.json
    cpu_job stages.py sanity
    cpu_job stages.py prepare
    ;;
  run)
    test -s ready.json
    if [ ! -e finished.json ]; then cpu_job stages.py run; fi
    cpu_job report.py check
    ;;
  check)
    test -s finished.json
    cpu_job report.py check
    ;;
  *) exit 2;;
esac
