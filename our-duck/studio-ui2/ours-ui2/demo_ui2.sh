#!/bin/sh
# The ui2 build on this computer, duck off (added 2026-12-08 per Dhruv: the new UI is built away from his :8090 link).
#   sh ours-ui2/demo_ui2.sh          start (or restart) -> http://localhost:8092
#   sh ours-ui2/demo_ui2.sh stop
# Same as ours-tools/demo_on_mac.sh, on its own ports (fake robotd 17021/17022, Studio 8092) and data dir.
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
DATA="$HOME/.ourduck-demo-ui2"
PY=${PY:-/opt/homebrew/bin/python3.13}
mkdir -p "$DATA/state" "$DATA/logs" "$DATA/duckroot"
for f in fake studio; do
  if [ -f "$DATA/$f.pid" ]; then kill "$(cat "$DATA/$f.pid")" 2>/dev/null || true; rm -f "$DATA/$f.pid"; fi
done
[ "${1:-start}" = stop ] && { echo "stopped"; exit 0; }
cd "$HERE"
# --still-unless-moving (8 Dec 23:30 per Dhruv's review): the duck walks only while driven, not nonstop
nohup "$PY" -I dev/fake_robotd.py --fixture ours-demo/his-duck-7dec.jsonl --posture holding --mode motion --calib ok --still-unless-moving \
  --robotd-port 17021 --configd-port 17022 --net-mode wifi --net-state-file "$DATA/net.json" > "$DATA/fake.log" 2>&1 &
echo $! > "$DATA/fake.pid"
sleep 2
nohup "$PY" -I run.py --listen 127.0.0.1:8092 --robotd tcp:127.0.0.1:17021 --configd tcp:127.0.0.1:17022 \
  --net-state "$DATA/net.json" --dev-autologin --state-dir "$DATA/state" --log-dir "$DATA/logs" --tof none \
  --camera-socket none --dev-duck-root "$DATA/duckroot" --duck-label "duck-7c42" \
  --ours-demo "Demo: your duck's walk on 7 Dec (joints and IMU are real); battery, servo and calibration panels are sample data" \
  > "$DATA/studio.log" 2>&1 &
echo $! > "$DATA/studio.pid"
sleep 3
curl -s -o /dev/null -w "ui2: http://localhost:8092 -> %{http_code}\n" http://127.0.0.1:8092/
