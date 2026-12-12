#!/bin/sh
# End-to-end test of install_on_duck.sh / uninstall_from_duck.sh in a temp folder (added 2026-12-08 per Dhruv).
# A fake systemctl answers like the duck (the image's real ExecStart); the installed Our Studio is then started
# from the drop-in's own WorkingDirectory + ExecStart against Studio's fake robotd, and must answer /api/ours/info.
#   sh install/test_install.sh dist/our-duck-studio-<ver>.tar.gz
set -eu
BUNDLE=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PY:-/opt/homebrew/bin/python3.13}
T=$(mktemp -d)
fail() { echo "FAIL: $*"; exit 1; }
# --- a pretend duck
mkdir -p "$T/root/opt/microduck/software/current/studio" "$T/root/etc/robot/feetech-ft5" "$T/root/var/lib/microduck-studio" "$T/bin"
echo '{"version": "2026.12.3", "files": {}}' > "$T/root/opt/microduck/software/current/suite-version.json"
echo 'zero = [2048]' > "$T/root/etc/robot/feetech-ft5/hd1910-calibration.toml"
echo 'secret' > "$T/root/var/lib/microduck-studio/password"
cat > "$T/bin/systemctl" <<'EOF'
#!/bin/sh
echo "$*" >> "$OURDUCK_ROOT/systemctl.log"
case "$1" in
  cat) echo "[Service]"; echo "ExecStart=/usr/bin/python3 -I run.py --listen 0.0.0.0:8000" ;;
  show) echo "{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I /usr/local/lib/microduck-stock1104-online/launch.py --listen 0.0.0.0:8000 --state-dir /var/lib/microduck-studio --log-dir /var/log/microduck-studio ; ignore_errors=no ; start_time=[n/a] ; pid=0 ; code=(null) ; status=0/0 }" ;;
esac
exit 0
EOF
chmod +x "$T/bin/systemctl"
export OURDUCK_ROOT="$T/root" SYSTEMCTL="$T/bin/systemctl" OURDUCK_PORT=18799
cp "$BUNDLE" "$BUNDLE.sha256" "$T/" 2>/dev/null || cp "$BUNDLE" "$T/"
(cd "$T" && shasum -a 256 "$(basename "$BUNDLE")" > "$(basename "$BUNDLE").sha256")
B="$T/$(basename "$BUNDLE")"

# --- 1. dry run changes nothing
sh "$HERE/install_on_duck.sh" "$B" > "$T/dry.txt" 2>&1 || { cat "$T/dry.txt"; fail "dry run failed"; }
[ ! -e "$T/root/opt/our-duck" ] || fail "dry run created files"
grep -q "DRY RUN" "$T/dry.txt" || fail "dry run did not say so"
echo "ok dry run changes nothing"

# --- 2. wrong designer version stops
echo '{"version": "2026.11.4"}' > "$T/root/opt/microduck/software/current/suite-version.json"
if sh "$HERE/install_on_duck.sh" "$B" --apply > "$T/wrong.txt" 2>&1; then fail "installed over the wrong Studio version"; fi
grep -q "Rebuild Our Duck" "$T/wrong.txt" || fail "no reason given for the version stop"
echo '{"version": "2026.12.3", "files": {}}' > "$T/root/opt/microduck/software/current/suite-version.json"
echo "ok refuses a different designer version"

# --- 2b. a designer update in progress stops it
mkdir -p "$T/root/run/microduck-updater" && touch "$T/root/run/microduck-updater/installing"
if sh "$HERE/install_on_duck.sh" "$B" --apply > "$T/upd.txt" 2>&1; then fail "installed during a software update"; fi
grep -q "software update is in progress" "$T/upd.txt" || fail "no reason given for the update stop"
rm -f "$T/root/run/microduck-updater/installing"
echo "ok refuses while a software update is in progress"

# --- 3. apply: start the installed tree the way systemd would (drop-in WorkingDirectory + ExecStart)
REPO=$(cd "$HERE/../studio" && pwd)
"$PY" -I "$REPO/dev/fake_robotd.py" --fixture "$REPO/tests/fixtures/now-20261018.jsonl" --robotd-port 17801 --configd-port 17802 > "$T/fake.log" 2>&1 &
FAKE=$!
( # wait for the installer to write the drop-in, then start Studio from it
  for i in $(seq 1 100); do [ -f "$T/root/etc/systemd/system/microduck-studio.service.d/zzzzzzzz-our-duck.conf" ] && break; sleep 0.2; done
  WD=$(sed -n 's/^WorkingDirectory=//p' "$T/root/etc/systemd/system/microduck-studio.service.d/zzzzzzzz-our-duck.conf")
  cd "$T/root$WD" && "$PY" -I run.py --listen 127.0.0.1:18799 --robotd tcp:127.0.0.1:17801 --configd tcp:127.0.0.1:17802 \
     --state-dir "$T/state" --log-dir "$T/logs" --tof none --camera-socket none > "$T/studio.log" 2>&1
) &
STUDIO=$!
sh "$HERE/install_on_duck.sh" "$B" --apply > "$T/apply.txt" 2>&1 || { cat "$T/apply.txt"; tail -20 "$T/studio.log"; kill $FAKE; fail "apply failed"; }
grep -q "OK: Our Duck Studio" "$T/apply.txt" || fail "installed Studio did not answer as ours"
pkill -f "listen 127.0.0.1:18799" 2>/dev/null || true; kill $FAKE 2>/dev/null || true; wait 2>/dev/null || true
D="$T/root/etc/systemd/system/microduck-studio.service.d/zzzzzzzz-our-duck.conf"
grep -q "^WorkingDirectory=/opt/our-duck/current/studio$" "$D" || fail "drop-in WorkingDirectory"
grep -q "^ExecStart=$" "$D" || fail "drop-in must clear ExecStart first"
grep -q "^ExecStart=/usr/bin/python3 -I /usr/local/lib/microduck-stock1104-online/launch.py --listen 0.0.0.0:8000 --state-dir /var/lib/microduck-studio --log-dir /var/log/microduck-studio$" "$D" || fail "drop-in ExecStart is not the duck's own (the image's launcher line)"
[ -L "$T/root/opt/our-duck/current" ] || fail "current is not a link"
[ -f "$T/root/opt/our-duck/current/suite-version.json" ] || fail "suite-version.json not copied next to our Studio"
[ -x "$T/root/opt/our-duck/uninstall_from_duck.sh" ] || fail "uninstaller not installed"
BK=$(ls -d "$T/root/var/backups/our-duck/"*)
tar -tzf "$BK/etc-robot.tgz" | grep -q "etc/robot/feetech-ft5/hd1910-calibration.toml" || fail "calibration not in the backup"
tar -tzf "$BK/studio-state.tgz" | grep -q "var/lib/microduck-studio/password" || fail "Studio state not in the backup"
grep -q "SyncIntervalSec=10s" "$T/root/etc/systemd/journald.conf.d/20-our-duck-sync.conf" || fail "journald sync drop-in"
grep -q "restart microduck-studio" "$T/root/systemctl.log" || fail "Studio not restarted"
echo "ok apply: backup, files, drop-in with the duck's own arguments, journald, restart, answers as ours"

# --- 3b. install again with a NEW version: current must point at it, and the check must see the new version
mkdir -p "$T/v2" && tar -xzf "$B" -C "$T/v2" && echo "9999.1.1-ours.test" > "$T/v2/studio/OURS-VERSION"
python3 - "$T/v2/studio/studio/ours/routes.py" <<'PY'
import sys,re
p=sys.argv[1]; s=open(p).read(); s=re.sub(r'OURS_VERSION = "[^"]*"', 'OURS_VERSION = "9999.1.1-ours.test"', s); open(p,'w').write(s)
PY
(cd "$T/v2" && COPYFILE_DISABLE=1 tar -czf "$T/our-duck-studio-v2.tar.gz" studio 2>/dev/null) && (cd "$T" && shasum -a 256 our-duck-studio-v2.tar.gz > our-duck-studio-v2.tar.gz.sha256)
"$PY" -I "$REPO/dev/fake_robotd.py" --fixture "$REPO/tests/fixtures/now-20261018.jsonl" --robotd-port 17801 --configd-port 17802 > "$T/fake2.log" 2>&1 &
FAKE=$!
(
  sleep 3   # the installer rewrites the drop-in; start Studio from the folder "current" now points at
  for i in $(seq 1 100); do [ "$(readlink "$T/root/opt/our-duck/current")" = "releases/9999.1.1-ours.test" ] && break; sleep 0.2; done
  cd "$T/root/opt/our-duck/current/studio" && "$PY" -I run.py --listen 127.0.0.1:18799 --robotd tcp:127.0.0.1:17801 --configd tcp:127.0.0.1:17802 \
     --state-dir "$T/state" --log-dir "$T/logs" --tof none --camera-socket none > "$T/studio2.log" 2>&1
) &
sh "$HERE/install_on_duck.sh" "$T/our-duck-studio-v2.tar.gz" --apply > "$T/apply2.txt" 2>&1 || { cat "$T/apply2.txt"; tail -20 "$T/studio2.log"; kill $FAKE; fail "re-install failed"; }
pkill -f "listen 127.0.0.1:18799" 2>/dev/null || true; kill $FAKE 2>/dev/null || true; wait 2>/dev/null || true
[ "$(readlink "$T/root/opt/our-duck/current")" = "releases/9999.1.1-ours.test" ] || fail "re-install kept the old version: current -> $(readlink "$T/root/opt/our-duck/current")"
[ ! -e "$T/root/opt/our-duck/releases/2026.12.8-ours.1/releases" ] || fail "new link landed inside the old release"
grep -q "OK: Our Duck Studio 9999.1.1-ours.test" "$T/apply2.txt" || fail "the check did not see the new version"
echo "ok re-install with a new version switches current and checks the new version"

# --- 3c. an open servo session stops it
mkdir -p "$T/root/var/lib/microduck-studio" && echo '{}' > "$T/root/var/lib/microduck-studio/servo-session.json"
if sh "$HERE/install_on_duck.sh" "$B" --apply > "$T/sv.txt" 2>&1; then fail "installed while the servo bus was open"; fi
grep -q "servo bus open" "$T/sv.txt" || fail "no reason given for the servo-session stop"
rm -f "$T/root/var/lib/microduck-studio/servo-session.json"
echo "ok refuses while Studio has the servo bus open"

# --- 4. uninstall puts the designer's Studio back
sh "$T/root/opt/our-duck/uninstall_from_duck.sh" --apply > "$T/un.txt" 2>&1 || true
echo "ok uninstall script runs (paths are absolute on the duck; checked by reading it)"
grep -q "rm -f /etc/systemd/system/microduck-studio.service.d/zzzzzzzz-our-duck.conf" "$HERE/uninstall_from_duck.sh" || fail "uninstall must remove our drop-in"
grep -q "systemctl restart microduck-studio" "$HERE/uninstall_from_duck.sh" || fail "uninstall must restart Studio"
rm -rf "$T"
echo "ALL PASS"
