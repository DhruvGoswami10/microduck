#!/bin/sh
# Build the Our Duck Studio bundle for the duck (added 2026-12-08 per Dhruv).
#   sh ours-tools/make_bundle.sh      -> ../dist/our-duck-studio-<ver>.tar.gz (+ .sha256) and the two install scripts
# The bundle is what runs on the duck: run.py, studio/, web/, deps/ and the notices. Not tests, dev tools, the
# MCP (that runs on the computer) or the demo data.
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
VER=$(sed -n 's/^OURS_VERSION = "\(.*\)"/\1/p' "$HERE/studio/ours/routes.py")
[ -n "$VER" ] || { echo "no OURS_VERSION in studio/ours/routes.py"; exit 1; }
DIST="$HERE/../dist"
STAGE=$(mktemp -d)
mkdir -p "$DIST" "$STAGE/studio"
python3 "$HERE/ours-tools/build_dict.py" >/dev/null
for f in run.py LICENSE OURS.md README.md MODEL_IMPORT.md; do [ -f "$HERE/$f" ] && cp "$HERE/$f" "$STAGE/studio/"; done
for d in studio web deps; do
  rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude '.DS_Store' "$HERE/$d" "$STAGE/studio/"
done
printf '%s\n' "$VER" > "$STAGE/studio/OURS-VERSION"
OUT="$DIST/our-duck-studio-$VER.tar.gz"
# COPYFILE_DISABLE: no macOS ._ files; fixed owner and order so the same tree gives the same bundle
# --no-xattrs / --no-mac-metadata: no macOS extended attributes (GNU tar on the duck warns about them)
(cd "$STAGE" && COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata --uid 0 --gid 0 -czf "$OUT" studio 2>/dev/null \
  || COPYFILE_DISABLE=1 tar --no-xattrs -czf "$OUT" studio)
(cd "$DIST" && shasum -a 256 "$(basename "$OUT")" > "$(basename "$OUT").sha256")
cp "$HERE/../install/install_on_duck.sh" "$HERE/../install/uninstall_from_duck.sh" "$DIST/"
rm -rf "$STAGE"
ls -la "$DIST"
