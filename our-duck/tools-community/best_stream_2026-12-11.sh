#!/bin/sh
# Which walk copes best with the body the 11 Dec probes point to? (added 2026-12-11 per Dhruv)
# Body = a right knee servo at 60 % torque (INJECTED; reproduces his one-sided knee shortfall) + joint targets
# clamped like the duck's driver, with the weight 3 cm back on the trunk (A, INJECTED guess) and without (M).
# Walks: the one his duck runs with the duck's filter (kqfk), the same without the filter (kq1k), and Ley-WL's
# 823 g walk with its own settings (lw1k). Held-out drive (3 right + 3 left turns) and his 7 Dec commands.
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7891
T="$HOME/our-duck/twin"; KQF="$T/policies-duck"; KQ1="$T/policies-x-kq1"; LW1="$T/policies-x-lw823"
K="--weak right_knee=0.6 --clamp-targets 1"
A="--lag 6 --com-shift-x -0.03 $K"
M="--lag 6 $K"
r=1
while [ "$r" -le "${REPS:-3}" ]; do
    for d in e h; do
        if [ "$d" = e ]; then drv="--scenario scenarios/heldout.json"; else drv="--replay real/lean-test-224426.jsonl"; fi
        ./sweep.sh "xb${r}${d}A" "$drv" \
            "kqfk-A|$A||$KQF||" "kq1k-A|$A||$KQ1||" "lw1k-A|$A||$LW1||" \
            "kqfk-M|$M||$KQF||" "kq1k-M|$M||$KQ1||" "lw1k-M|$M||$LW1||" > /dev/null 2>&1
    done
    r=$((r + 1))
done
