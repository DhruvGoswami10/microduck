#!/bin/sh
# Side stream of the 11 Dec re-run (added 2026-12-11 per Dhruv). Runs next to the main batch on its own ports:
#   1. right-knee probes: what makes the twin's right knee push 6-8 deg short like his duck (real: most-straight
#      knee angle -9.5 right vs -17 left while walking; right knee current about 2x)? Candidates, each INJECTED
#      and labelled: a weaker right knee servo, extra friction in it, or more weight on the right leg.
#   2. the voltage-scaling batch, 3. the joint-limit-clamp batch (community_judge.sh).
cd ~/our-duck/twin || exit 1
export SWEEP_PORT_BASE=7831
M="--lag 6"; KQF="$HOME/our-duck/twin/policies-duck"
./sweep.sh xk1hM "--replay real/lean-test-224426.jsonl" \
    "base-M|$M||$KQF|" "w60-M|$M --weak right_knee=0.6||$KQF|" "f10-M|$M --friction right_knee=0.10||$KQF|" \
    "y10-M|$M --com-shift-y -0.010||$KQF|" "y20-M|$M --com-shift-y -0.020||$KQF|" "y30-M|$M --com-shift-y -0.030||$KQF|" \
    > /dev/null 2>&1
SKIP_BUNDLES=1 BATCH=volt REPS=2 sh ~/our-duck/tools-community/community_judge.sh
SKIP_BUNDLES=1 BATCH=clamp REPS=2 sh ~/our-duck/tools-community/community_judge.sh
