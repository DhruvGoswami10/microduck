#!/usr/bin/env python3
"""Stop ramp, scored on the SAME stops (added 2026-12-11 per Dhruv).

The standard table counts a stop only when 1.2 s of quiet follow the moment the command reaches zero. An eased
stop reaches zero up to 0.75 s later, so on his 7 Dec commands (many short walks) only 11-12 of the 23 stops
still qualify, and "8.7 of 23" against "7.7 of 12" compares different stops. Here every run is scored on the
long pauses only: stops followed by at least LONG_S of quiet, measured the same way (how far it moved in the
3 s after the command reached zero; a step-back = 3 cm or more backwards).

    cd ~/our-duck/twin && python3 ../tools-community/ramp_fair.py rec/xr[123]hH-kqf*-[HAM].jsonl
"""
import statistics as S
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "twin"))   # duck_metrics.py lives in twin/
import duck_metrics as dm  # noqa: E402

LONG_S = 2.0


def score(path):
    frames, _ = dm.load(path)
    st = [f for f in frames if f.get("policy") == "walk" and "t" in f]
    times = [f["t"] for f in st]
    moving = [any(abs(v) > 0.01 for v in dm.req(f)) for f in st]

    def quiet(i, seconds):
        j = i
        while j < len(st) and st[j]["t"] < st[i]["t"] + seconds:
            if moving[j]:
                return False
            j += 1
        return j < len(st)

    def peak(i):
        vx, j = 0.0, i - 1
        while j >= 0 and moving[j]:
            vx = max(vx, dm.req(st[j])[0])
            j -= 1
        return vx

    backs, dists, tips, n = 0, [], [], 0
    for i in range(1, len(st)):
        if moving[i - 1] and not moving[i] and peak(i) > 0.05 and quiet(i, LONG_S):
            n += 1
            j_end = dm.index_at(times, st[i]["t"] + LONG_S)
            window = [k for k in range(i, j_end + 1) if not moving[k]]
            d = dm.forward_disp(st[i], st[window[-1]]) if window else 0.0
            dists.append(d)
            ps = [p for p in (dm.pitch(st[k]) for k in window) if p is not None]
            if ps:
                tips.append(min(ps))
            backs += d <= -0.03
    return n, backs, (100 * S.median(dists) if dists else float("nan")), (S.median(tips) if tips else float("nan"))


if __name__ == "__main__":
    groups = {}
    for p in sys.argv[1:]:
        key = p.split("/")[-1].split("-", 1)[1].rsplit(".", 1)[0]      # e.g. kqfr6-A
        groups.setdefault(key, []).append(score(p))
    print(f"stops followed by at least {LONG_S:g} s of quiet; moved = median cm in those {LONG_S:g} s (minus = backwards)")
    print(f"{'twin':10s} {'runs':>4s} {'stepped back':>16s} {'share':>6s} {'moved cm':>9s} {'tip-back deg':>13s}")
    for key in sorted(groups, key=lambda k: (k.split('-')[1], k)):
        rows = groups[key]
        n = sum(r[0] for r in rows); b = sum(r[1] for r in rows)
        print(f"{key:10s} {len(rows):4d} {b:7d} of {n:<5d} {100 * b / max(1, n):5.0f}% {S.mean(r[2] for r in rows):+9.1f} {S.mean(r[3] for r in rows):+13.1f}")
