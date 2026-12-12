#!/bin/sh
# Stop-ramp test of 11 Dec (added 2026-12-11 per Dhruv): does easing the stop on the SENDING side, through
# stock robotd control, cut the step-backs? The walk his duck runs, with the duck's own filter, on his own
# 7 Dec commands; three body configs (H his duck best match, A, M) x no ramp / 0.6 / 0.4 m/s^2. 9 twins a sweep.
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7851
KQF="$HOME/our-duck/twin/policies-duck"
H="--lag 6 --com-shift-x -0.03 --imu-pitch-bias 1.5 --imu-roll-bias 0.7"
A="--lag 6 --com-shift-x -0.03"
M="--lag 6"
r=1
while [ "$r" -le "${REPS:-3}" ]; do
    ./sweep.sh "xr${r}hH" "--replay real/lean-test-224426.jsonl" \
        "kqf-H|$H||$KQF||" "kqfr6-H|$H||$KQF||--stop-ramp 0.6" "kqfr4-H|$H||$KQF||--stop-ramp 0.4" \
        "kqf-A|$A||$KQF||" "kqfr6-A|$A||$KQF||--stop-ramp 0.6" "kqfr4-A|$A||$KQF||--stop-ramp 0.4" \
        "kqf-M|$M||$KQF||" "kqfr6-M|$M||$KQF||--stop-ramp 0.6" "kqfr4-M|$M||$KQF||--stop-ramp 0.4" \
        > /dev/null 2>&1
    r=$((r + 1))
done
