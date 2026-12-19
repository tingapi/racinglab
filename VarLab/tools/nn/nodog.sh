#!/usr/bin/env bash
# Follow-up to overnight.sh: the network without the dog embedding on every fold (seed 0 folds 2017-2018 added to
# the overnight 2019 fold; seed 1 on all three), its features (single seeds and the 2-seed average) and the
# best set + NNH scoring, walk-forward and panel. Run from VarLab/: bash tools/nn/nodog.sh
set -u
cd "$(dirname "$0")/../.."
PY="$PWD/.venv/Scripts/python"
LOG="$PWD/outputs/reports/nn/overnight"
LOCK="$LOG/store.lock"
TH=${TH:-17}
export PYTHONIOENCODING=utf-8
BEST="BF+CORE+CMT+BS+BEP+BR+TF+CT+PLW+SEG+REC"
stamp() { echo "$(date '+%F %T') $*" >> "$LOG/driver.log"; }
locked() { until mkdir "$LOCK" 2>/dev/null; do sleep 20; done; "$@"; local rc=$?; rmdir "$LOCK"; return $rc; }
train() { (cd tools/nn && "$PY" train.py --threads "$TH" "$@"); }
feats() { (cd tools/nn && "$PY" features.py "$@"); }
score() { local tag=$1; shift
  NN_TAG=$tag "$PY" tools/nn/walkforward.py --workers 2 --threads 3 "$@" && \
  NN_TAG=$tag "$PY" tools/nn/walkforward.py --panel --workers 2 --threads 3 "$@"; }
heads() { score "$1" --cells "$BEST+NNH|clogit" "$BEST+NNH|lgbm"; }

job_d() { stamp "D start"
  train --gru --no-dog --folds 2017 2018 && stamp "D trained" && \
  locked feats --tag gru_nodog --suffix _nodog_gru && heads gru_nodog
  stamp "D done rc=$?"; }
job_e() { stamp "E start"
  train --gru --no-dog --seed 1 && stamp "E trained" && \
  locked feats --tag gru_nodog_s1 --suffix _nodog_gru --seed 1 && \
  until grep -q "D done" "$LOG/driver.log"; do sleep 60; done && \
  locked feats --tag gru_nodog2s --suffix _nodog_gru --avg-seeds 0 1 && heads gru_nodog_s1 && heads gru_nodog2s
  stamp "E done rc=$?"; }

rmdir "$LOCK" 2>/dev/null
stamp "nodog start, $TH threads per training job"
job_d > "$LOG/D.log" 2>&1 &
job_e > "$LOG/E.log" 2>&1 &
wait
stamp "nodog done"
