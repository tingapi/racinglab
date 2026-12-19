#!/usr/bin/env bash
# The overnight run of the optimal report's open points (plan: network seeds, Plackett-Luce loss, embedding
# ablations, fresher PLW / SEG / REC). Run from VarLab/ after tools/refit/build.py has finished:
#   bash tools/nn/overnight.sh
# Three jobs in parallel (the ablations queue after the seed job, by the value order); each trains, then (holding a lock: one writer of varlab.duckdb at a time) builds its
# features, then scores. Logs in outputs/reports/nn/overnight/. Nothing reads DBLab.
set -u
cd "$(dirname "$0")/../.."
PY="$PWD/.venv/Scripts/python"
LOG="$PWD/outputs/reports/nn/overnight"
LOCK="$LOG/store.lock"
TH=${TH:-15}            # torch threads per training job
export PYTHONIOENCODING=utf-8
mkdir -p "$LOG"
BEST="BF+CORE+CMT+BS+BEP+BR+TF+CT+PLW+SEG+REC"

stamp() { echo "$(date '+%F %T') $*" >> "$LOG/driver.log"; }
locked() {   # run "$@" holding the store lock
  until mkdir "$LOCK" 2>/dev/null; do sleep 20; done
  "$@"; local rc=$?
  rmdir "$LOCK"
  return $rc
}
train() { (cd tools/nn && "$PY" train.py --threads "$TH" "$@"); }
feats() { (cd tools/nn && "$PY" features.py "$@"); }
score() {   # tag, then walkforward args; walk-forward then panel
  local tag=$1; shift
  NN_TAG=$tag "$PY" tools/nn/walkforward.py --workers 2 --threads 3 "$@" && \
  NN_TAG=$tag "$PY" tools/nn/walkforward.py --panel --workers 2 --threads 3 "$@"
}
heads() { score "$1" --cells "$BEST+NNH|clogit" "$BEST+NNH|lgbm"; }

job_refit() {
  stamp "R waiting for tools/refit"
  until [ -f outputs/reports/refit/refit.json ]; do
    grep -q "Traceback" "$LOG/refit.log" 2>/dev/null && { stamp "R: refit failed"; return 1; }
    sleep 60
  done
  stamp "R start"
  locked feats --tag gru --suffix _gru && score gru --refit
  stamp "R done rc=$?"
}
job_seed() {
  stamp "A start"
  train --gru --seed 1 && stamp "A trained" && \
  locked feats --tag gru_s1 --suffix _gru --seed 1 && locked feats --tag gru2s --suffix _gru --avg-seeds 0 1 && \
  heads gru_s1 && heads gru2s
  stamp "A done rc=$?"
}
job_pl3() {
  stamp "B start"
  train --gru --pl3 && stamp "B trained" && locked feats --tag gru_pl3 --suffix _pl3_gru && heads gru_pl3
  stamp "B done rc=$?"
}
job_abl() {
  stamp "C start"
  train --gru --no-dog --folds 2019 && locked feats --tag gru_nodog --suffix _nodog_gru --folds 2019
  stamp "C no-dog done rc=$?"
  train --gru --no-trainer --folds 2019 && locked feats --tag gru_notrn --suffix _notrn_gru --folds 2019
  stamp "C done rc=$?"
}

rmdir "$LOCK" 2>/dev/null
stamp "overnight start, $TH threads per training job"
job_refit > "$LOG/R.log" 2>&1 &
{ job_seed > "$LOG/A.log" 2>&1; job_abl > "$LOG/C.log" 2>&1; } &
job_pl3 > "$LOG/B.log" 2>&1 &
wait
"$PY" tools/nn/overnight_summary.py > "$LOG/summary.log" 2>&1
stamp "overnight done"
