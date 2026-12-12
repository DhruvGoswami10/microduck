#!/bin/sh
# Two more questions of 11 Dec (added 2026-12-11 per Dhruv), one after the other on port base 7811:
# 1. IMU-tilt option A/B: the twin tilted only gravity (8 Dec); "full" also tilts turn rates and orientation.
#    Same body (H), same walk, 3 twins each way per sweep. The loser is deleted from twin_body.py afterwards.
# 2. Left hip tilt motor (left_hip_roll): on the real duck it makes about a quarter of its moves and it is the
#    joint whose targets are clamped most (285 of 864 over-limit frames on 7 Dec). INJECTED at 50 % torque,
#    alone and with the weak right knee, with the duck's clamp on: does the left curve appear, and does the
#    walk start asking that joint for more than its limit, as on the real duck?
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7811
KQF="$HOME/our-duck/twin/policies-duck"
# PART 1 RAN ONCE on 11 Dec (rec/xi1hH, rec/xi2hH) and was then removed from this script: its switch
# (--imu-bias-mode) was temporary and is deleted. Result, body H, his commands, 6 runs each way: old (gravity
# only) 9.8 step-backs of 23, fixed (gyro and orientation tilted too) 9.2: no difference. The fixed form stays.
C="--clamp-targets 1"
A="--lag 6 --com-shift-x -0.03 $C"
M="--lag 6 $C"
LH="--weak left_hip_roll=0.5"; RK="--weak right_knee=0.6"
r=1
while [ "$r" -le 2 ]; do
    for d in e h; do
        if [ "$d" = e ]; then drv="--scenario scenarios/heldout.json"; else drv="--replay real/lean-test-224426.jsonl"; fi
        ./sweep.sh "xl${r}${d}A" "$drv" \
            "basec-A|$A||$KQF||" "lh-A|$A $LH||$KQF||" "lhrk-A|$A $LH $RK||$KQF||" \
            "basec-M|$M||$KQF||" "lh-M|$M $LH||$KQF||" "lhrk-M|$M $LH $RK||$KQF||" > /dev/null 2>&1
    done
    r=$((r + 1))
done
