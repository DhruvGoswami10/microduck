#!/bin/sh
# Right-knee probes, round 2 (added 2026-12-11 per Dhruv). Round 1 (xk1hM): a right knee servo at 60 % torque
# reproduces his duck's one-sided knee shortfall (push 6 deg short, bend equal); weight on the right does not.
# Round 2 asks: does the weak right knee ALSO give the turn-right wobble (E) and the left curve, alone (model
# body) and together with the weight-back guess (A) and the best-match body (H)? All INJECTED, labelled.
# Held-out drive has 3 right turns and 3 left turns followed by stops; his 7 Dec replay has the 23 stops.
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7871
KQF="$HOME/our-duck/twin/policies-duck"
H="--lag 6 --com-shift-x -0.03 --imu-pitch-bias 1.5 --imu-roll-bias 0.7"
A="--lag 6 --com-shift-x -0.03"
M="--lag 6"
W6="--weak right_knee=0.6"; W45="--weak right_knee=0.45"
r=2
while [ "$r" -le "${LAST:-4}" ]; do
    ./sweep.sh "xk${r}eM" "--scenario scenarios/heldout.json" \
        "base-M|$M||$KQF||" "w60-M|$M $W6||$KQF||" "w45-M|$M $W45||$KQF||" \
        "base-A|$A||$KQF||" "w60-A|$A $W6||$KQF||" "w60-H|$H $W6||$KQF||" > /dev/null 2>&1
    ./sweep.sh "xk${r}hM" "--replay real/lean-test-224426.jsonl" \
        "base-M|$M||$KQF||" "w60-M|$M $W6||$KQF||" "w45-M|$M $W45||$KQF||" \
        "base-A|$A||$KQF||" "w60-A|$A $W6||$KQF||" "w60-H|$H $W6||$KQF||" > /dev/null 2>&1
    r=$((r + 1))
done
