#!/bin/sh
# Right knee ZERO OFFSET probe (added 2026-12-11 per Dhruv). A third candidate for the right knee's short push,
# next to "weak servo" and "the gait itself": the knee's zero is wrong by a few degrees (a horn put back one
# way off, or a calibration done with that knee not straight). A wrong zero is INVISIBLE in the duck's own
# numbers at a fixed pose (encoder and target share the same wrong zero), so only the walking pattern can
# show it. INJECTED: the right knee's encoder reads 5 or 8 deg off, both directions. Model body, his commands.
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7811
KQF="$HOME/our-duck/twin/policies-duck"
M="--lag 6"
r=1
while [ "$r" -le 2 ]; do
    ./sweep.sh "xo${r}hM" "--replay real/lean-test-224426.jsonl" \
        "base-M|$M||$KQF||" "w60-M|$M --weak right_knee=0.6||$KQF||" \
        "op5-M|$M --offset right_knee=5||$KQF||" "om5-M|$M --offset right_knee=-5||$KQF||" \
        "op8-M|$M --offset right_knee=8||$KQF||" "om8-M|$M --offset right_knee=-8||$KQF||" > /dev/null 2>&1
    r=$((r + 1))
done
