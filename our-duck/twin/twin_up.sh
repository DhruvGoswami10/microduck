#!/bin/sh
# Start the twin on the Spark: HD-1910 body (twin_body.py) + the real robotd 0.15.1 (--sim).
# Added 2026-12-08 per Dhruv. Usage: twin_up.sh NAME [extra twin_body args...]
#   NAME picks the state dir ~/our-duck/twin/run/NAME and a port (7801 + index in names seen).
# Env: TWIN_POLICIES (default ~/our-duck/twin/policies-duck), TWIN_PORT (default 7801)
#      TWIN_CONTROL: extra [control] lines, ';'-separated (e.g. "stop_decel = 0.6;heading_hold_gain = 2.0")
#      TWIN_POLICY:  extra [policy] lines, ';'-separated (e.g. "voltage_adapt = false")
#                    added 2026-12-11 per Dhruv: robotd's default is voltage_adapt = true (action x 7.4/V), the
#                    same as his duck, and until now the twin could not switch it off to test it.
set -eu
NAME="${1:?name}"; shift
TWIN="$HOME/our-duck/twin"
RUN="$TWIN/run/$NAME"
RL="$HOME/microduck-lab-gpu/microduck_rl-dhruv"
PY="$RL/.venv/bin/python"
ROBOT="$RL/src/mjlab_microduck/robot"
POL="${TWIN_POLICIES:-$TWIN/policies-duck}"
PORT="${TWIN_PORT:-7801}"
ORT="$(find "$RL"/.venv/lib/python*/site-packages/onnxruntime/capi -name 'libonnxruntime.so*' -type f | head -1)"
mkdir -p "$RUN"
[ -f "$RUN/body.pid" ] && kill "$(cat "$RUN/body.pid")" 2>/dev/null || true
[ -f "$RUN/robotd.pid" ] && kill "$(cat "$RUN/robotd.pid")" 2>/dev/null || true
sleep 1
sed "s|@POL@|$POL|g" "$TWIN/config/robotd-twin.toml" > "$RUN/robotd.toml"
# insert_after HEADER_REGEX LINES: put ';'-separated lines right after the line matching HEADER_REGEX
insert_after() {
    printf '%s\n' "$2" | tr ';' '\n' > "$RUN/extra.lines"
    awk -v extra="$RUN/extra.lines" -v pat="$1" '{print} $0 ~ pat {while ((getline line < extra) > 0) print line; close(extra)}' \
        "$RUN/robotd.toml" > "$RUN/robotd.toml.new" && mv "$RUN/robotd.toml.new" "$RUN/robotd.toml"
}
if [ -n "${TWIN_CONTROL:-}" ]; then insert_after '^hz = 50$' "$TWIN_CONTROL"; fi
if [ -n "${TWIN_POLICY:-}" ]; then insert_after '^\\[policy\\]$' "$TWIN_POLICY"; fi
setsid nohup "$PY" "$TWIN/twin_body.py" --port "$PORT" \
    --scene "$ROBOT/microduck/scene_backlash.xml" --bam-json "$ROBOT/hd1910/1910_m6.json" \
    --masses "$TWIN/config/body_masses_823g.json" --status "$RUN/body-status.json" "$@" \
    > "$RUN/body.log" 2>&1 < /dev/null &
echo $! > "$RUN/body.pid"
sleep 3
DUCK_RUNTIME_DIR="$RUN" DUCK_IDENTITY="twin-$NAME" ORT_DYLIB_PATH="$ORT" RUST_LOG="${RUST_LOG:-info}" \
    setsid nohup "$HOME/our-duck/firmware/target/debug/robotd" --sim "127.0.0.1:$PORT" \
    --params "$RUN/robotd.toml" --socket "$RUN/duck.sock" > "$RUN/robotd.log" 2>&1 < /dev/null &
echo $! > "$RUN/robotd.pid"
i=0; while [ ! -S "$RUN/duck.sock" ] && [ $i -lt 40 ]; do sleep 0.25; i=$((i+1)); done
[ -S "$RUN/duck.sock" ] && echo "twin $NAME up: socket $RUN/duck.sock, port $PORT" || { echo "robotd did not come up"; tail -20 "$RUN/robotd.log"; exit 1; }
