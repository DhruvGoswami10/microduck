#!/bin/sh
# Re-score finished sweeps with the current duck_metrics.py (added 2026-12-11 per Dhruv: the scorer did not
# count eased stops; the recordings were fine, only the scoring was wrong). No twin is run.
#   rescore.sh [GLOB]      default: rec/x*-summary.txt ; old summaries are kept as *.before-rescore
cd ~/our-duck/twin || exit 1
one() {
    f="$1"; tag="$(basename "$f" -summary.txt)"
    [ -f "$f.before-rescore" ] || cp -p "$f" "$f.before-rescore"
    names=""
    for n in $(grep -oE "^[a-z0-9]+-[HAM]: policies" "$f.before-rescore" | sed 's/: policies//'); do names="$names rec/$tag-$n.jsonl"; done
    real=""; case "$tag" in x?[0-9]h*) real="real/lean-test-224426.jsonl" ;; esac
    # shellcheck disable=SC2086
    python3 duck_metrics.py $real $names > "$f.tmp" 2>&1
    grep -E "^[a-z0-9]+-[HAM]: policies|^done " "$f.before-rescore" >> "$f.tmp"
    mv "$f.tmp" "$f"
}
export -f one 2>/dev/null
for f in ${1:-rec/x*-summary.txt}; do one "$f" & 
    while [ "$(jobs -r | wc -l)" -ge 12 ]; do sleep 1; done
done
wait
echo "rescored $(ls ${1:-rec/x*-summary.txt} | wc -l) summaries with duck_metrics $(sha256sum duck_metrics.py | cut -c1-12)" | tee -a ~/our-duck/training/community/judge2.log
