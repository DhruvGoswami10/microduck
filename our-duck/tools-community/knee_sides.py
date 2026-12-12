#!/usr/bin/env python3
"""Left against right, joint by joint, at BOTH ends of the range (added 2026-12-11 per Dhruv).

Why: on 6-7 Dec I reported "the right knee lags more" from averages and missed that its push stops 6-8 deg
short of the left's while its bend is the same. Averages hide a one-sided shortfall; this prints both ends.

    knee_sides.py RECORDING.jsonl [...]        real duck logs (duck_logger) or twin recordings (twin_drive)

For frames where the walk is driven straight forward: the 5th and 95th percentile of each leg joint's real
angle, right side mirrored so both legs read the same way, and the gap right-minus-left at each end.
Knee sign (from the model): + = bend (leg shorter), - = straighten (push).
"""
import json
import math
import sys

D = math.degrees
PAIRS = [("hip yaw", 0, 10), ("hip roll", 1, 11), ("hip pitch", 2, 12), ("knee", 3, 13), ("ankle", 4, 14)]


def pct(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def load(path):
    out = []
    for line in open(path, "rb"):
        if b'"robot.state"' in line:
            try:
                out.append(json.loads(line)["params"])
            except ValueError:
                pass
    return out


def req(s):
    return (s.get("move") or {}).get("requested") or [0, 0, 0]


def sides(path):
    st = [s for s in load(path) if s.get("policy") == "walk"]
    fwd = [s for s in st if req(s)[0] > 0.05 and abs(req(s)[1]) < 0.01 and abs(req(s)[2]) < 0.01]
    rows = {}
    if len(fwd) < 60:
        return len(fwd), rows
    for name, li, ri in PAIRS:
        left = [D(s["joints"][li]) for s in fwd]
        right = [-D(s["joints"][ri]) for s in fwd]
        rows[name] = (pct(left, 5), pct(right, 5), pct(left, 95), pct(right, 95))
    return len(fwd), rows


def main(paths):
    for path in paths:
        n, rows = sides(path)
        print(f"\n{path}: {n} straight-forward walking frames")
        if not rows:
            print("  not enough walking to judge")
            continue
        print(f"  {'joint':10s} {'low end L':>10s} {'low end R':>10s} {'R-L':>6s}   {'high end L':>10s} {'high end R':>10s} {'R-L':>6s}")
        for name, (l5, r5, l95, r95) in rows.items():
            flag = "  <-- one-sided" if abs(r5 - l5) >= 4 or abs(r95 - l95) >= 4 else ""
            print(f"  {name:10s} {l5:+10.1f} {r5:+10.1f} {r5 - l5:+6.1f}   {l95:+10.1f} {r95:+10.1f} {r95 - l95:+6.1f}{flag}")


if __name__ == "__main__":
    main(sys.argv[1:])
