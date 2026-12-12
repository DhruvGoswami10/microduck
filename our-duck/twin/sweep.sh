#!/bin/sh
# Run several twins in parallel on the same drive, then score them all (rewritten whole 2026-12-08 per Dhruv:
# adds a generic drive and a per-config policy set; the old form took only a real recording).
# Replaced whole 2026-12-11 per Dhruv: a 5th field for [policy] lines (to switch voltage scaling), a port base
# so two sweeps can run side by side, and the summary now records each twin's run settings, target-clamp
# count and real-time factor (a twin that fell behind real time is not evidence).
#   sweep.sh TAG DRIVE "name|twin_body args[|control lines;...[|policies dir[|policy lines;...[|driver args]]]]" ...
# 6th field (added 2026-12-11 per Dhruv): extra twin_drive.py args for that one twin, e.g. "--stop-ramp 0.6".
# DRIVE = "--replay real/X.jsonl" (his commands, same timing; the real file joins the table)
#      or "--scenario scenarios/X.json" (a scripted drive).
# Env: SWEEP_PORT_BASE (default 7811): first port; each config takes the next one.
# Each config gets its own port and run dir; results: rec/TAG-<name>.jsonl, rec/TAG-summary.txt.
set -u
TAG="$1"; DRIVE="$2"; shift 2
cd ~/our-duck/twin
P=~/microduck-lab-gpu/microduck_rl-dhruv/.venv/bin/python
port="${SWEEP_PORT_BASE:-7811}"; names=""
for spec in "$@"; do
    IFS='|' read -r name targs ctrl pol plines dargs <<SPEC
$spec
SPEC
    # shellcheck disable=SC2086
    TWIN_POLICIES="${pol:-$HOME/our-duck/twin/policies-duck}" TWIN_CONTROL="$ctrl" TWIN_POLICY="$plines" TWIN_PORT=$port \
        ./twin_up.sh "$TAG-$name" $targs > "rec/$TAG-$name.up.log" 2>&1
    # shellcheck disable=SC2086
    setsid nohup $P twin_drive.py --sock "run/$TAG-$name/duck.sock" --port $port \
        --out "rec/$TAG-$name.jsonl" $DRIVE $dargs > "rec/$TAG-$name.drive.log" 2>&1 < /dev/null &
    echo "$dargs" > "run/$TAG-$name/driver.args"
    echo "$!" > "rec/$TAG-$name.drive.pid"
    names="$names rec/$TAG-$name.jsonl"
    port=$((port + 1))
done
for spec in "$@"; do
    name="${spec%%|*}"
    while kill -0 "$(cat rec/$TAG-$name.drive.pid)" 2>/dev/null; do sleep 5; done
done
REAL=""
case "$DRIVE" in --replay*) REAL="${DRIVE#--replay }" ;; esac
# shellcheck disable=SC2086
python3 duck_metrics.py $REAL $names > "rec/$TAG-summary.txt" 2>&1
for spec in "$@"; do
    name="${spec%%|*}"; d="run/$TAG-$name"
    cp "$d/body-status.json" "rec/$TAG-$name.body-status.json" 2>/dev/null
    kill "$(cat $d/robotd.pid)" "$(cat $d/body.pid)" 2>/dev/null
    {
        printf '%s: policies %s | ' "$name" "$(grep -o 'policies[^/]*/walk' $d/robotd.toml | head -1)"
        poldir="$(sed -n 's|^walk = "\(.*\)/policy.onnx"$|\1|p' $d/robotd.toml | head -1)"
        python3 - "$poldir/deployment-execution.json" "$d/body-status.json" "$d/robotd.toml" "$d/driver.args" <<'PYEOF'
import json, sys
try:
    e = json.load(open(sys.argv[1]))
    run = f"action scale {e.get('action_scale')}, legs filter {e.get('legs_lowpass')}, head filter {e.get('head_lowpass')}"
except Exception as err:                                     # noqa: BLE001
    run = f"NO execution file ({err}): robotd picked the filter from the contract or its defaults"
try:
    s = json.load(open(sys.argv[2]))
    body = (f"real-time factor {s.get('realtime_factor', 0):.3f}, behind resets {s.get('behind_resets')}, "
            f"target clamp {'on' if s.get('clamp_targets') else 'off'}, clamped targets {s.get('clamps_total')}"
            f" {s.get('clamps_by_joint') or ''}")
except Exception as err:                                     # noqa: BLE001
    body = f"no body status ({err})"
volt = "voltage scaling off" if "voltage_adapt = false" in open(sys.argv[3]).read() else "voltage scaling ON (robotd default, as the duck)"
try:
    drv = open(sys.argv[4]).read().strip()
except OSError:
    drv = ""
body += f", driver {drv}" if drv else ""
print(f"{run} | {volt} | {body} | ", end="")
PYEOF
        head -1 "$d/body.log" | cut -c1-360
    } >> "rec/$TAG-summary.txt"
done
echo "done $TAG" >> "rec/$TAG-summary.txt"
