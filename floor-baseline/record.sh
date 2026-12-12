#!/bin/bash
# Floor-baseline recorder, Mac side. Added 2026-12-07 per Dhruv
# ("when I do the log I will let you know, you just log it and save it locally so that we don't lose it").
#
# Read-only on the duck. It runs only: `robotctl health` (text), duck_logger.py (state feed + CPU
# temperature/clock), `date`, and `journalctl -u robotd` for the run. No commands, no files on the duck.
#
#   ./record.sh check                    ~30 s dry run: control-loop health with the logger off, then on
#   ./record.sh <surface> [max_s] [hz]   record one run (e.g. carpet); saved as it arrives
#   ./record.sh stop                     end the current recording
#
# Files: <this folder>/<UAE date>/<surface>-<UAE time>.{jsonl,health-start.txt,health-end.txt,journal.txt,check.txt}
# Needs the Mac and the duck on the same network (his home Wi-Fi: duck-7c42.local). DUCK_HOST overrides.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
HOST=${DUCK_HOST:-duck-7c42.local}
# HostKeyAlias: on the phone hotspot the duck has a new IP; the alias keeps checking it is the same duck's key.
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=3
     -o HostKeyAlias=duck-7c42.local "radxa@$HOST")
PIDFILE="$HERE/.recording.pid"

health() { "${SSH[@]}" 'timeout 15 robotctl health 2>&1'; }
uae() { TZ=Asia/Dubai date "+$1"; }

cmd=${1:-}
if [ -z "$cmd" ]; then sed -n '2,15p' "$0"; exit 2; fi

if [ "$cmd" = stop ]; then
  if [ -f "$PIDFILE" ] && kill -TERM "$(cat "$PIDFILE")" 2>/dev/null; then echo "stopping"; else echo "no recording running"; fi
  exit 0
fi

"${SSH[@]}" true 2>/dev/null || { echo "cannot reach the duck at $HOST (same Wi-Fi? duck on?)"; exit 2; }
DAY="$HERE/$(uae %Y-%m-%d)"; mkdir -p "$DAY"

if [ "$cmd" = check ]; then
  base="$DAY/check-$(uae %H%M%S)"
  echo "dry run (read-only, ~30 s) -> $base.*"
  h0=$(health); sleep 10; h1=$(health)
  "${SSH[@]}" "python3 - 14 ${HZ:-50}" < "$HERE/duck_logger.py" > "$base.jsonl" 2> "$base.err" &
  lp=$!
  sleep 2; h2=$(health); sleep 10; h3=$(health)
  wait "$lp"
  printf '%s\n' "== OFF start" "$h0" "== OFF +10 s" "$h1" "== ON +2 s" "$h2" "== ON +12 s" "$h3" > "$base.health.txt"
  python3 "$HERE/check_log.py" --dry-run "$base.health.txt" "$base.jsonl" | tee "$base.check.txt"
  exit "${PIPESTATUS[0]}"
fi

surface=$cmd; max=${2:-900}; hz=${3:-50}
base="$DAY/$surface-$(uae %H%M%S)"
since=$("${SSH[@]}" 'date "+%Y-%m-%d %H:%M:%S"')
health > "$base.health-start.txt"
"${SSH[@]}" "python3 - $max $hz" < "$HERE/duck_logger.py" > "$base.jsonl" 2> "$base.err" &
lp=$!; echo "$lp" > "$PIDFILE"
# Ctrl-C / kill ends the feed, then the end-of-run steps below still run.
trap 'kill -TERM "$lp" 2>/dev/null' INT TERM
echo "RECORDING $surface from $(uae %H:%M:%S) UAE -> $base.jsonl"
wait "$lp"; wait "$lp" 2>/dev/null
trap - INT TERM
rm -f "$PIDFILE"
echo "stopped $(uae %H:%M:%S) UAE"
health > "$base.health-end.txt"
"${SSH[@]}" "journalctl -u robotd --since '$since' --no-pager" > "$base.journal.txt" 2>&1
python3 "$HERE/check_log.py" "$base.jsonl" | tee "$base.check.txt"
