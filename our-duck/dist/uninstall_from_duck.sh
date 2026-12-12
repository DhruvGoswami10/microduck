#!/bin/sh
# Take Our Duck Studio off his duck: back to the designer's Studio (replaced whole 2026-12-08 per Dhruv).
#   sudo sh /opt/our-duck/uninstall_from_duck.sh            # dry run
#   sudo sh /opt/our-duck/uninstall_from_duck.sh --apply    # do it (keeps /opt/our-duck and the backups)
#   sudo sh /opt/our-duck/uninstall_from_duck.sh --apply --purge   # also delete /opt/our-duck (backups stay)
set -eu
APPLY=0; PURGE=0
for a in "$@"; do case "$a" in --apply) APPLY=1 ;; --purge) PURGE=1 ;; esac; done
say() { printf '%s\n' "$*"; }
run() { say "  + $*"; if [ "$APPLY" = 1 ]; then sh -c "$*"; fi; }
say "== Our Duck uninstaller ($( [ "$APPLY" = 1 ] && echo APPLY || echo 'DRY RUN: add --apply'))"
[ "$(id -u)" = 0 ] || { say "STOP: run with sudo"; exit 1; }
run "rm -f /etc/systemd/system/microduck-studio.service.d/zzzzzzzz-our-duck.conf"
run "rm -f /etc/systemd/journald.conf.d/20-our-duck-sync.conf && systemctl restart systemd-journald"
run "systemctl daemon-reload && systemctl restart microduck-studio"
[ "$PURGE" = 1 ] && run "rm -rf /opt/our-duck"
say "== done: the designer's Studio runs again on port 8000. Backups stay in /var/backups/our-duck/."
