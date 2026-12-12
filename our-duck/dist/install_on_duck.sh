#!/bin/sh
# Our Duck Studio onto his duck's CURRENT card (replaced whole 2026-12-08 per Dhruv: our app is now our version of
# the designer's Studio; last night's duckhub installer is gone with duckhub).
#
#   sudo sh install_on_duck.sh our-duck-studio-<ver>.tar.gz            # dry run: checks + prints every step
#   sudo sh install_on_duck.sh our-duck-studio-<ver>.tar.gz --apply    # does it
#   sudo sh /opt/our-duck/uninstall_from_duck.sh --apply                # back to the designer's Studio
#
# What changes:
#   1. Backup first, to /var/backups/our-duck/<time>/: /etc/robot (servo zeros, IMU mount, robotd config),
#      Studio's state (/var/lib/microduck-studio: password, sessions, pending IMU), the Studio unit + drop-ins.
#   2. Our Studio -> /opt/our-duck/releases/<ver>/ (root-owned, read-only), /opt/our-duck/current -> it.
#   3. One systemd drop-in, microduck-studio.service.d/zzzzzzzz-our-duck.conf: the SAME service, user, port 8000,
#      state and log folders, and the duck's own Studio arguments; only the folder it runs from changes.
#      So the designer's Studio and ours never run at the same time (one owner of the bus hand-over, E-stop, IMU).
#   4. journald syncs to the card every 10 s (7 Dec: a pulled battery lost the whole boot's log; the image keeps
#      logs on the card but only syncs every 5 min). Drop-in journald.conf.d/20-our-duck-sync.conf.
# What does NOT change: robotd, its config and calibration, the walk, camera, ToF, Wi-Fi/hotspot, the root
# helper, the updater, the designer's release files. Uninstall removes the two drop-ins and restarts Studio.
set -eu
# Test hooks (never set on the duck): OURDUCK_ROOT prefixes every path, SYSTEMCTL replaces systemctl,
# OURDUCK_PORT is where the final check looks (tests/test_install.sh runs the whole script in a temp folder).
R="${OURDUCK_ROOT:-}"
SYSTEMCTL="${SYSTEMCTL:-systemctl}"
PORT="${OURDUCK_PORT:-8000}"
BUNDLE="${1:-}"
APPLY=0
[ "${2:-}" = "--apply" ] && APPLY=1
OURS=$R/opt/our-duck
UNIT=microduck-studio
DROPIN_DIR=$R/etc/systemd/system/$UNIT.service.d
DROPIN=$DROPIN_DIR/zzzzzzzz-our-duck.conf
JDROP=$R/etc/systemd/journald.conf.d/20-our-duck-sync.conf
DESIGNER=$R/opt/microduck/software/current
BASE_VERSION=2026.12.3

say() { printf '%s\n' "$*"; }
die() { say "STOP: $*"; exit 1; }
run() { say "  + $*"; if [ "$APPLY" = 1 ]; then sh -c "$*"; fi; }

say "Before --apply: the duck limp or held, not on the Servos page, nobody driving (Studio restarts for a few seconds)."
say "== Our Duck installer ($( [ "$APPLY" = 1 ] && echo APPLY || echo 'DRY RUN: nothing changes; add --apply'))"
[ -n "$R" ] || [ "$(id -u)" = 0 ] || die "run with sudo"
[ -n "$BUNDLE" ] && [ -f "$BUNDLE" ] || die "give the bundle file: sudo sh $0 our-duck-studio-<ver>.tar.gz [--apply]"

# ---- checks: is this the duck, and the Studio version ours is built on?
$SYSTEMCTL cat $UNIT >/dev/null 2>&1 || die "no $UNIT.service here: is this the duck?"
[ -d "$DESIGNER/studio" ] || die "no designer Studio at $DESIGNER/studio: is this the replica image?"
GOT=$(python3 -c "import json;print(json.load(open('$DESIGNER/suite-version.json'))['version'])" 2>/dev/null || echo unknown)
if [ "$GOT" != "$BASE_VERSION" ]; then
  [ "${FORCE:-}" = 1 ] || die "the duck runs designer Studio $GOT; Our Duck is built on $BASE_VERSION. Rebuild Our Duck on $GOT first (FORCE=1 to try anyway)"
  say "  ! FORCE=1: designer Studio $GOT, ours is built on $BASE_VERSION"
fi
# Not in the middle of a designer update: its coordinator checks that the designer's Studio serves the new release,
# which ours never does (8 Dec review). Finish or cancel the update in the designer's Studio first.
if [ -e "$R/run/microduck-updater/installing" ]; then die "a software update is in progress: finish it in Studio first"; fi
# Not while Studio holds the servo bus (servo page session): restarting Studio then is the designer's own
# "orphan session" case. Hand the bus back on the Servos page first.
if [ -e "$R/var/lib/microduck-studio/servo-session.json" ]; then die "Studio has the servo bus open (Servos page): hand it back to robotd first"; fi
PYV=$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')
[ "$PYV" = 3.13 ] || say "  ! python3 is $PYV (Studio is built for 3.13)"
if [ -f "$BUNDLE.sha256" ]; then
  (cd "$(dirname "$BUNDLE")" && sha256sum -c "$(basename "$BUNDLE").sha256") || die "bundle checksum does not match"
else
  say "  ! no $BUNDLE.sha256 next to the bundle: checksum not checked"
fi
VER=$(tar -xzOf "$BUNDLE" studio/OURS-VERSION 2>/dev/null | head -1)
[ -n "$VER" ] || die "bundle has no studio/OURS-VERSION: not an Our Duck bundle"
case "$VER" in *[!A-Za-z0-9._-]*) die "odd version string in bundle: $VER" ;; esac
EXEC=$($SYSTEMCTL show -p ExecStart --value $UNIT | sed -n 's/.*argv\[\]=\([^;]*\);.*/\1/p' | sed 's/ *$//')
# The image starts Studio through the designer's launcher (stock1104-online/launch.py): it patches only the old
# 2026.11.4 stock Studio and otherwise just runs "python3 -I run.py <args>" in the working folder, so the duck's own
# command line is kept and only the folder changes. A plain run.py line (older images) works the same way.
case "$EXEC" in
  "/usr/bin/python3 -I run.py "*|"/usr/bin/python3 -I /usr/local/lib/microduck-stock1104-online/launch.py "*) : ;;
  *) die "unexpected Studio command line: '$EXEC' (expected python3 -I run.py ... or the designer's launch.py)" ;;
esac
say "  duck Studio: $GOT  ours: $VER  python: $PYV"
say "  Studio runs: $EXEC"

# ---- 1. backup
STAMP=$(date +%Y%m%d-%H%M%S)
BK=$R/var/backups/our-duck/$STAMP
say "1. backup -> $BK"
run "mkdir -p '$BK' && chmod 700 '$BK'"
run "tar -czf '$BK/etc-robot.tgz' -C '${R:-/}' etc/robot"
run "tar -czf '$BK/studio-state.tgz' -C '${R:-/}' var/lib/microduck-studio"
run "$SYSTEMCTL cat $UNIT > '$BK/microduck-studio.unit.txt' 2>&1 || true"
run "(cd '$BK' && sha256sum *.tgz > SHA256SUMS)"

# ---- 2. files
DEST=$OURS/releases/$VER
say "2. Our Studio -> $DEST"
run "mkdir -p '$DEST'"
run "tar -xzf '$BUNDLE' -C '$DEST' --no-same-owner"
run "cp '$DESIGNER/suite-version.json' '$DEST/suite-version.json'"
if [ -z "$R" ]; then run "chown -R root:root '$DEST'"; fi
run "chmod -R u=rwX,go=rX '$DEST'"
# ln -sfn replaces the link itself (-n: don't follow the old link into the old release). Plain "mv" put the new
# link INSIDE the old release on a re-install and kept the old version (8 Dec review; test: install twice).
run "ln -sfn 'releases/$VER' '$OURS/current'"
run "cp '$(dirname "$0")/uninstall_from_duck.sh' '$OURS/uninstall_from_duck.sh' && chmod 0755 '$OURS/uninstall_from_duck.sh'"

# ---- 3. the drop-in (written to a temp file first so a dry run can show it)
TMP=$(mktemp)
cat > "$TMP" <<EOF
# Our Duck (added $(date +%Y-%m-%d) by install_on_duck.sh): run Our Duck Studio instead of the designer's.
# Remove this file (sudo sh $OURS/uninstall_from_duck.sh --apply) to go back.
[Service]
WorkingDirectory=/opt/our-duck/current/studio
ExecStart=
ExecStart=$EXEC
EOF
say "3. drop-in $DROPIN:"
sed 's/^/     | /' "$TMP"
run "mkdir -p '$DROPIN_DIR' && cp '$TMP' '$DROPIN' && chmod 0644 '$DROPIN'"
rm -f "$TMP"

# ---- 4. journald sync
say "4. journald: sync every 10 s -> $JDROP"
run "mkdir -p '$(dirname "$JDROP")' && printf '%s\n' '# Our Duck: keep logs through a pulled battery' '[Journal]' 'SyncIntervalSec=10s' > '$JDROP'"
run "$SYSTEMCTL restart systemd-journald"

# ---- 5. restart Studio and check it is ours
say "5. restart $UNIT and check"
run "$SYSTEMCTL daemon-reload && $SYSTEMCTL restart $UNIT"
if [ "$APPLY" = 1 ]; then
  OURDUCK_PORT=$PORT OURDUCK_VER=$VER python3 - <<'PY' || die "Our Studio did not come up: see 'journalctl -u microduck-studio -n 80'; undo with sudo sh /opt/our-duck/uninstall_from_duck.sh --apply"
import json, os, time, urllib.request
port = os.environ.get("OURDUCK_PORT", "8000")
for _ in range(40):
    try:
        info = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ours/info", timeout=2))
        if info.get("ours") == os.environ["OURDUCK_VER"]:      # the version we just installed, not just "ours"
            print("  OK: Our Duck Studio", info["ours"], "on port", port)
            break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit(1)
PY
fi
say "== done. Open http://<duck>:8000/ (same address as before). Backup: $BK"
