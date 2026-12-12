#!/bin/sh
# Judge one fine-tune checkpoint against the walk his duck runs (added 2026-12-08 per Dhruv; replaced whole
# 03:00 UAE the same night: B dropped, H added after his IMU tilt was measured — imu_mount_check.py, sweep g5).
#   judge.sh CKPT.pt TAG
# 1. export (scripts/export.py) -> 2. bundle in kissqy's contract (make_bundle.py) -> 3. twins, kissqy vs new,
# on three of-his-duck variants, stock robotd control (the policy must stand on its own):
#    H = his duck, best match so far: trunk COM 3 cm back [INJECTED] + IMU tilt +1.5 nose-down / +0.7 right-down
#        [INJECTED: his 7 Dec median +1.2/+1.0 (stands spread 0.3-2.5), corrected for the method's own reading in
#        the twin]. 9-12/23 step-backs over 5 runs (real 9/23), knees 14.0-14.5/15.9-16.1 (real 13.4/15.9).
#    A = the same after an IMU recalibration (COM 3 cm back only)
#    M = the model's own COM, IMU level (a normal duck: nothing may get worse here)
# on his own lean-test commands, then the held-out drive. Results: rec/TAG-his-summary.txt, rec/TAG-held-summary.txt
set -eu
CKPT="$1"; TAG="$2"
RL=~/microduck-lab-gpu/microduck_rl-dhruv
OUT=~/our-duck/training/export/$TAG
mkdir -p "$OUT"
cd "$RL"
~/microduck-lab-gpu/uv-venv/bin/uv run --frozen scripts/export.py Mjlab-VelStand-Rough-Backlash-MicroDuck-DhruvFix \
    --checkpoint-file "$CKPT" --onnx-file "$OUT/policy.onnx" > "$OUT/export.log" 2>&1
# changed 2026-12-11 per Dhruv: make_bundle.py no longer copies the template's filter (legs 0.7, head 0.5), it must be
# told the walk's own run settings. Our fine-tunes train with action scale 1.0 and no action filter (RUNLOG 8 Dec:
# "Training env checked: ... action scale 1.0, no action filter"). The 8 Dec judge runs of fix3/fix4/fix5 used 0.7/0.5.
.venv/bin/python ~/our-duck/training/make_bundle.py --onnx "$OUT/policy.onnx" --template ~/our-duck/twin/policies-duck \
    --out ~/our-duck/twin/policies-$TAG --note "$TAG from $CKPT" \
    --action-scale 1.0 --legs-lowpass 1.0 --head-lowpass 1.0 \
    --settings-source "our fine-tune task (dhruv_fix.py): action scale 1.0, no action filter"
NEW=$HOME/our-duck/twin/policies-$TAG
KQ=$HOME/our-duck/twin/policies-duck
H="--lag 6 --com-shift-x -0.03 --imu-pitch-bias 1.5 --imu-roll-bias 0.7"
A="--lag 6 --com-shift-x -0.03"
M="--lag 6"
cd ~/our-duck/twin
for DRIVE in "his|--replay real/lean-test-224426.jsonl" "held|--scenario scenarios/heldout.json"; do
    d="${DRIVE%%|*}"; drv="${DRIVE#*|}"
    ./sweep.sh "$TAG-$d" "$drv" \
        "kq-H|$H||$KQ" "new-H|$H||$NEW" \
        "kq-A|$A||$KQ" "new-A|$A||$NEW" \
        "kq-M|$M||$KQ" "new-M|$M||$NEW"
done
echo "judged $TAG"
