#!/bin/sh
# Right hip tilt motor probe (added 2026-12-11 per Dhruv). The left-hip probe (xl*) showed the OPPOSITE of his
# duck: a weak LEFT hip tilt motor makes the twin curve right and makes the walk over-ask the RIGHT hip. His duck
# curves left and its walk over-asks the LEFT hip (285 of 864 over-limit frames on 7 Dec). By mirror symmetry
# that points at the RIGHT hip tilt motor (right_hip_roll), on the same leg as the short right knee. INJECTED at
# 50 % torque, alone and with the right knee at 60 %, with the duck's clamp on. Bodies A (weight back) and M.
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7811
KQF="$HOME/our-duck/twin/policies-duck"
C="--clamp-targets 1"
A="--lag 6 --com-shift-x -0.03 $C"
M="--lag 6 $C"
RH="--weak right_hip_roll=0.5"; RK="--weak right_knee=0.6"
r=1
while [ "$r" -le 2 ]; do
    for d in h e; do
        if [ "$d" = e ]; then drv="--scenario scenarios/heldout.json"; else drv="--replay real/lean-test-224426.jsonl"; fi
        ./sweep.sh "xg${r}${d}A" "$drv" \
            "basec-A|$A||$KQF||" "rh-A|$A $RH||$KQF||" "rhrk-A|$A $RH $RK||$KQF||" \
            "basec-M|$M||$KQF||" "rh-M|$M $RH||$KQF||" "rhrk-M|$M $RH $RK||$KQF||" > /dev/null 2>&1
    done
    r=$((r + 1))
done
