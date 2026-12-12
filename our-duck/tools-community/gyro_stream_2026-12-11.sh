#!/bin/sh
# Turn-rate sensor offset probe (added 2026-12-11 per Dhruv). Measured on his duck on 7 and 11 Dec, in 8
# recordings, hot and cold, standing and on its back: while still the gyro reads roll -0.85, pitch +0.23,
# yaw -0.08 deg/s. The firmware does not remove it. Question: does that steady false roll rate make the walk
# curve (his duck curves left +4.4 deg/s) or step back? INJECTED as measured ("gm") and with every sign flipped
# ("gp", a control: if the offset matters the curve should flip side), plus 3x the size ("g3") to see the trend.
# The walk his duck runs with the duck's filter; model body (M) and weight-back body (A); his 7 Dec commands.
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7811
KQF="$HOME/our-duck/twin/policies-duck"
A="--lag 6 --com-shift-x -0.03"
M="--lag 6"
r=1
while [ "$r" -le 2 ]; do
    ./sweep.sh "xj${r}hM" "--replay real/lean-test-224426.jsonl" \
        "base-M|$M||$KQF||" "gm-M|$M --gyro-bias=-0.85,0.23,-0.08||$KQF||" "gp-M|$M --gyro-bias=0.85,-0.23,0.08||$KQF||" \
        "g3-M|$M --gyro-bias=-2.55,0.69,-0.24||$KQF||" "base-A|$A||$KQF||" "gm-A|$A --gyro-bias=-0.85,0.23,-0.08||$KQF||" > /dev/null 2>&1
    r=$((r + 1))
done
