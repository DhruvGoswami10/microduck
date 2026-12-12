#!/bin/sh
# Judge HD-1910 walks in his duck's twin, EACH WITH ITS OWN RUN SETTINGS.
# Added 2026-12-08 per Dhruv ("let's do this"). Replaced whole 2026-12-11 per Dhruv, because the first version
# packaged every walk on kissqy's template and so ran all of them with the template's smoothing filter
# (legs 0.7, head 0.5) although every one of them was trained with none. Its header even said "no filters".
# What changed:
#   - each walk is packaged with its own stated run settings (make_bundle.py now refuses to guess them);
#   - new bundle and run names (policies-x-*, rec/x*). The 8 Dec bundles (policies-cm-*) and recordings
#     (rec/cm-*) are NEVER deleted: they are the record of the wrong-settings run;
#   - every sweep carries a same-batch control: the walk his duck runs, with the duck's own filter (kqf).
#     Twin runs vary (8 Dec: the same walk scored 2 to 10 step-backs of 18 on repeat), so only differences
#     inside one batch count;
#   - batches for the other two duck-vs-training differences: voltage scaling and the joint-limit clamp.
#
#   BATCH=main|volt|clamp REPS=n SWEEP_PORT_BASE=p ./community_judge.sh
#
# Twins (label = walk + settings):
#   kqf    the walk his duck runs (kissqy 1cbf8730) with the duck's filter (legs 0.7, head 0.5)   = the duck today
#   kq1    the same walk, no filter (as trained: its contract says action_filter.enabled=false)
#   lwf    Ley-WL 823 g walk in the 8 Dec bundle (WRONG settings: filter 0.7/0.5), kept as a paired control
#   lw1    Ley-WL 823 g walk, own settings (scale 1, no filter)
#   hw1    howe12 velstand, scale 1, no filter (ASSUMED: its repo states none)
#   jc1    jerrycheng velstand_21495, scale 1, no filter (its env.yaml)
#   ...v0  the same with voltage scaling off (robotd default is ON: action x 7.4/V, as on his duck)
#   ...c   the same with joint targets clamped to the joint limits, as the duck's driver does
# Body configs: H (his duck, best match so far: trunk COM 3 cm back + IMU tilt, both INJECTED guesses),
#   A (COM 3 cm back only), M (the model as trained).
set -u
BATCH="${BATCH:-main}"; REPS="${REPS:-3}"
C=~/our-duck/community; T=~/our-duck/twin; OUT=~/our-duck/training/community; mkdir -p "$OUT"
PY=~/microduck-lab-gpu/microduck_rl-dhruv/.venv/bin/python
log() { echo "$(date -u +%H:%M:%S) [$BATCH] $*" | tee -a "$OUT/judge2.log"; }
[ -f "$OUT/jc_velstand_21495.onnx" ] || $PY -I -c "import onnx,sys; onnx.save(onnx.load(sys.argv[1]), sys.argv[2])" \
    "$C/thejerrycheng_microduck_replication_feetech/checkpoints/velstand_21495/policy.onnx" "$OUT/jc_velstand_21495.onnx"
# bundle TAG ONNX SETTINGS_SOURCE NOTE : scale 1, no filter (what each of these walks was trained with)
bundle() { tag="$1"; onnx="$2"; src="$3"; note="$4"
    if $PY -I ~/our-duck/training/make_bundle.py --onnx "$onnx" --template "$T/policies-duck" --out "$T/policies-x-$tag" \
        --action-scale 1.0 --legs-lowpass 1.0 --head-lowpass 1.0 --settings-source "$src" --note "$note" \
        >> "$OUT/bundle2.log" 2>&1; then log "bundle $tag ok"; else log "bundle $tag FAILED"; fi; }
if [ "${SKIP_BUNDLES:-0}" != 1 ]; then
bundle kq1   "$T/policies-duck/walk/policy.onnx" "its own deployment-contract.json: action_filter.enabled=false, alphas 1.0" "kissqy walk 1cbf8730, no filter"
bundle lw823 "$C/Ley-WL_microduck-rl/models/walk_observer_hd1910_823g_ft11000/policy.onnx" "Ley-WL walk.metadata.json of the 5000 model it was fine-tuned from: scale1; no EMA" "Ley-WL walk_observer_hd1910_823g_ft11000 (Apache-2.0)"
bundle hw    "$C/howe12_MicroDuck_1910_RL/policies/hd1910_velstand.onnx" "ASSUMED: howe12's repo states no run settings; its reference contract says no extra EMA" "howe12 hd1910_velstand (Apache-2.0)"
bundle jc    "$OUT/jc_velstand_21495.onnx" "its checkpoints/velstand_21495/env.yaml: actions.joint_pos scale 1.0, clip null, no filter" "thejerrycheng velstand_21495 (MIT)"
fi
KQF="$T/policies-duck"; KQ1="$T/policies-x-kq1"; LWF="$T/policies-cm-lw823"; LW1="$T/policies-x-lw823"
HW1="$T/policies-x-hw"; JC1="$T/policies-x-jc"
V0="voltage_adapt = false"; CL="--clamp-targets 1"
# one twin per line: label|policies dir|extra [policy] lines|extra twin_body args
entries() { case "$BATCH" in
main) cat <<E
kqf|$KQF||
kq1|$KQ1||
lwf|$LWF||
lw1|$LW1||
hw1|$HW1||
jc1|$JC1||
E
;;
volt) cat <<E
kqf|$KQF||
kqfv0|$KQF|$V0|
kq1v0|$KQ1|$V0|
lw1v0|$LW1|$V0|
hw1v0|$HW1|$V0|
jc1v0|$JC1|$V0|
E
;;
clamp) cat <<E
kqf|$KQF||
kqfc|$KQF||$CL
kq1c|$KQ1||$CL
kq1v0c|$KQ1|$V0|$CL
lw1c|$LW1||$CL
lw1v0c|$LW1|$V0|$CL
E
;;
*) echo "unknown BATCH $BATCH" >&2; exit 2 ;;
esac; }
H="--lag 6 --com-shift-x -0.03 --imu-pitch-bias 1.5 --imu-roll-bias 0.7"
A="--lag 6 --com-shift-x -0.03"
M="--lag 6"
# run_sweep TAG DRIVE CFGNAME "twin_body args": one twin per entry, all in parallel (sweep.sh)
run_sweep() { tag="$1"; drv="$2"; cfg="$3"; targs="$4"; set --
    while IFS='|' read -r label pol plines xargs; do
        [ -n "$label" ] || continue
        [ -d "$pol" ] || { log "MISSING bundle $pol: $label skipped"; continue; }
        set -- "$@" "$label-$cfg|$targs $xargs||$pol|$plines"
    done <<E
$(entries)
E
    ./sweep.sh "$tag" "$drv" "$@" > /dev/null 2>&1; }
cd "$T"
case "$BATCH" in main) DRIVES="his held"; b=m ;; volt) DRIVES="his"; b=v ;; clamp) DRIVES="his"; b=c ;; esac
log "start: reps $REPS, drives $DRIVES, port base ${SWEEP_PORT_BASE:-7811}, make_bundle $(sha256sum ~/our-duck/training/make_bundle.py | cut -c1-12), twin_body $(sha256sum twin_body.py | cut -c1-12), sweep $(sha256sum sweep.sh | cut -c1-12)"
r=1
while [ "$r" -le "$REPS" ]; do
    for d in $DRIVES; do
        if [ "$d" = his ]; then drv="--replay real/lean-test-224426.jsonl"; dd=h; else drv="--scenario scenarios/heldout.json"; dd=e; fi
        for cfg in H A M; do
            case "$cfg" in H) a="$H" ;; A) a="$A" ;; M) a="$M" ;; esac
            log "rep $r $d $cfg"; run_sweep "x$b$r$dd$cfg" "$drv" "$cfg" "$a"
        done
    done
    r=$((r + 1))
done
log "all done"
