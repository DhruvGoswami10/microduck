#!/bin/sh
# Our Duck Studio demo on this computer, duck off (added 2026-12-08 per Dhruv: "a UI I can view even with the duck off").
#   sh ours-tools/demo_on_mac.sh          start (or restart) -> http://localhost:8090
#   sh ours-tools/demo_on_mac.sh stop
# The designer's fake robotd replays ours-demo/his-duck-7dec.jsonl: his duck's real joints and IMU from 7 Dec,
# looped; battery / servo / calibration replies are the designer's sample data (the page says so).
# Needs Python 3.13 (Studio's version). Data: ~/.ourduck-demo
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
DATA="$HOME/.ourduck-demo"
PY=${PY:-/opt/homebrew/bin/python3.13}
mkdir -p "$DATA/state" "$DATA/logs" "$DATA/duckroot"
for f in fake studio; do
  if [ -f "$DATA/$f.pid" ]; then kill "$(cat "$DATA/$f.pid")" 2>/dev/null || true; rm -f "$DATA/$f.pid"; fi
done
[ "${1:-start}" = stop ] && { echo "stopped"; exit 0; }
cd "$HERE"
nohup "$PY" -I dev/fake_robotd.py --fixture ours-demo/his-duck-7dec.jsonl --posture holding --mode motion --calib ok \
  --robotd-port 17011 --configd-port 17012 --net-mode wifi --net-state-file "$DATA/net.json" > "$DATA/fake.log" 2>&1 &
echo $! > "$DATA/fake.pid"
sleep 2
nohup "$PY" -I run.py --listen 127.0.0.1:8090 --robotd tcp:127.0.0.1:17011 --configd tcp:127.0.0.1:17012 \
  --net-state "$DATA/net.json" --dev-autologin --state-dir "$DATA/state" --log-dir "$DATA/logs" --tof none \
  --camera-socket none --dev-duck-root "$DATA/duckroot" --duck-label "duck-7c42" \
  --ours-demo "Demo: your duck's walk on 7 Dec (joints and IMU are real); battery, servo and calibration panels are sample data" \
  > "$DATA/studio.log" 2>&1 &
echo $! > "$DATA/studio.pid"
sleep 3
curl -s -o /dev/null -w "demo: http://localhost:8090 -> %{http_code}\n" http://127.0.0.1:8090/
