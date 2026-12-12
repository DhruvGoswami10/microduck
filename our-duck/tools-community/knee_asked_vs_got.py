#!/usr/bin/env python3
"""Knees: what the walk ASKED for against what it GOT, left and right (added 2026-12-11 per Dhruv).

A one-sided knee gap can come from two different things, and only the targets tell them apart:
  - the walk itself asks the two knees for different angles (a lopsided gait, e.g. while curving);
  - the walk asks both for the same and one knee does not get there (a weak or dragging knee).
For straight-forward walking frames: the 5th percentile (most straight, the push) of target and real angle,
right knee mirrored, and how far each knee falls short of what was asked at that end.

    knee_asked_vs_got.py RECORDING.jsonl [...]
"""
import json
import math
import sys

D = math.degrees


def pct(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def rows(path):
    st = []
    for line in open(path, "rb"):
        if b'"robot.state"' in line:
            try:
                p = json.loads(line)["params"]
            except ValueError:
                continue
            c = (p.get("move") or {}).get("requested") or [0, 0, 0]
            if p.get("policy") == "walk" and c[0] > 0.05 and abs(c[1]) < 0.01 and abs(c[2]) < 0.01:
                st.append(p)
    if len(st) < 60:
        return None
    out = {}
    for side, i, sg in (("L", 3, 1), ("R", 13, -1)):
        t = [sg * D(s["targets"][i]) for s in st]
        a = [sg * D(s["joints"][i]) for s in st]
        out[side] = (pct(t, 5), pct(a, 5), pct(t, 50), pct(a, 50))
    return len(st), out


if __name__ == "__main__":
    print(f"{'recording':34s} {'frames':>6s} | asked push L / R (gap) | got push L / R (gap) | short of asked L / R | asked middle L / R")
    for path in sys.argv[1:]:
        r = rows(path)
        name = path.split("/")[-1][:34]
        if not r:
            print(f"{name:34s} not enough walking")
            continue
        n, o = r
        (tl, al, ml, _), (tr, ar, mr, _) = o["L"], o["R"]
        print(f"{name:34s} {n:6d} | {tl:+6.1f} / {tr:+6.1f} ({tr - tl:+5.1f}) | {al:+6.1f} / {ar:+6.1f} ({ar - al:+5.1f}) | "
              f"{al - tl:+5.1f} / {ar - tr:+5.1f}       | {ml:+6.1f} / {mr:+6.1f}")
