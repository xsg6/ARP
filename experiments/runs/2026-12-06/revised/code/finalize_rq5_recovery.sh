#!/usr/bin/env bash
set -euo pipefail

base=${1:?Usage: finalize_rq5_recovery.sh TYY_ROOT RECOVERY_CODE_DIRECTORY RUNNER_PID_FILE}
code=${2:?missing recovery code directory}
pid_file=${3:?missing runner PID file}
source "$base/env.sh"
root="$base/thesis-experiments/rq5-full-injection"
registration="$root/recovery/fully-validated-arm.txt"
export PYTHONPATH="$base/thesis-experiments/full-analysis-code"
while [[ ! -s "$registration" ]]; do
    pid=$(cat "$pid_file")
    if ! ps -p "$pid" -o args= | grep -Fq 'run_rq5_recovery.sh'; then
        printf 'Recovery stopped before validation completed. Check the runner log.\n' >&2
        exit 1
    fi
    sleep 30
done
read -r injected <"$registration"
[[ "$injected" == "$root/recovery/"* ]]
python "$code/full_analysis.py" "$root/baseline" "$root/recovery/comparison" injection-bounds "$injected" \
    --placement-check "$injected/placement-baseline-check.json"
date -Is >"$root/recovery/comparison/complete.txt"
