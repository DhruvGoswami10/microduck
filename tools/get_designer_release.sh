#!/bin/sh
# Fetch the designer's signed software package (fanhao375/microduck-replica) and check its hash.
# Added 2026-12-12 per Dhruv: his programs are not copied into this repo, they are fetched from his release.
#   tools/get_designer_release.sh [folder]      (default: ./designer-release)
set -eu
VERSION="2026.12.9"
URL="https://github.com/fanhao375/microduck-replica/releases/download/microduck-software-v${VERSION}/${VERSION}.software-update.tar"
SHA256="ec480f1577082a3160db621f5a7480b42ffe16e3dbdbe51a007ae9d5f0e00e64"   # from the release notes of 2026.12.9
OUT="${1:-designer-release}"
mkdir -p "$OUT"
curl --fail --location --silent --show-error --output "$OUT/${VERSION}.software-update.tar" "$URL"
GOT="$(shasum -a 256 "$OUT/${VERSION}.software-update.tar" | cut -d' ' -f1)"
if [ "$GOT" != "$SHA256" ]; then
    echo "hash does not match: got $GOT, want $SHA256" >&2
    exit 1
fi
echo "ok: $OUT/${VERSION}.software-update.tar ($GOT)"
echo "The package is signed by the designer; the duck checks that signature itself when it installs."
