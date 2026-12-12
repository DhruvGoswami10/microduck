#!/bin/sh
# On the Spark: judge a dhruv_fix run's checkpoints as they land, one at a time (2026-12-08 per Dhruv).
#   judge_loop.sh RUN_NAME TAG_PREFIX N1 N2 ...      e.g. judge_loop.sh fix5 f5i 100 200 300 399
# The run folder is looked up on every check (fixed 03:42 UAE: looked up once at start, before training had
# made it, the loop waited on an empty path for the whole fix5 run).
RUN="$1"; PFX="$2"; shift 2
run_dir() { ls -d ~/microduck-lab-gpu/microduck_rl-dhruv/logs/rsl_rl/dhruv_fix/*"_$RUN" 2>/dev/null | tail -1; }
for N in "$@"; do
    while :; do
        D=$(run_dir)
        [ -n "$D" ] && [ -f "$D/model_$N.pt" ] && break
        systemctl --user is-active -q duck-fix-train || { echo "training stopped before model_$N"; break 2; }
        sleep 30
    done
    sleep 20
    echo "$(date -u +%H:%M) judging $RUN model_$N ($D)"
    sh ~/our-duck/twin/judge.sh "$D/model_$N.pt" "$PFX$N" > ~/our-duck/twin/rec/judge-$PFX$N.log 2>&1
    echo "$(date -u +%H:%M) judged $RUN model_$N"
done
echo "judge loop done"
