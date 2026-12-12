#!/usr/bin/env python3
"""Knees moved by hand with the motors off: where does each one stop? (added 2026-12-11 per Dhruv)

The knee end stops are the same printed parts mirrored left and right, so they are a reference that needs no
tray: if both ends of one knee read shifted the same way against the other knee, its zero is off; if only one
end differs, something in that leg blocks it. Reads a duck_logger recording (also while it is being written).

    knee_sweep.py RUN.jsonl

For each knee: every time it was held still at an end (moved < 0.7 deg for 0.8 s after travelling > 25 deg),
the angle there. Right knee mirrored so both read the same way: + = bent, - = straight.
"""
import json
import math
import statistics as S
import sys

D = math.degrees


def load(path):
    out = []
    for line in open(path, "rb"):
        if b'"robot.state"' in line:
            try:
                out.append(json.loads(line)["params"])
            except (ValueError, KeyError):
                pass
    return out


def holds(t, a):
    """Still stretches of at least 0.8 s: (start time, median angle)."""
    out, i = [], 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and max(a[i:j + 2]) - min(a[i:j + 2]) < 0.7:
            j += 1
        if t[j] - t[i] >= 0.8:
            out.append((t[i], t[j], S.median(a[i:j + 1])))
            i = j + 1
        else:
            i += 1
    return out


def main(path):
    st = load(path)
    if len(st) < 50:
        print("not enough frames yet")
        return
    t = [s["t"] - st[0]["t"] for s in st]
    print(f"{len(st)} frames, {t[-1]:.0f} s; motors off: {(st[-1].get('safety') or {}).get('limp')}; mode {st[-1].get('policy')}")
    for name, idx, sg in (("LEFT knee ", 3, 1), ("RIGHT knee", 13, -1)):
        a = [sg * D(s["joints"][idx]) for s in st]
        hs = holds(t, a)
        ends = [h for h in hs if h[2] > max(a) - 12 or h[2] < min(a) + 12] if max(a) - min(a) > 25 else []
        bent = [h[2] for h in ends if h[2] > (max(a) + min(a)) / 2]
        straight = [h[2] for h in ends if h[2] <= (max(a) + min(a)) / 2]
        print(f"{name}: travelled {min(a):+.1f} .. {max(a):+.1f} (total {max(a) - min(a):.1f} deg)")
        if bent:
            print(f"    held at the BENT end {len(bent)}x: " + ", ".join(f"{v:+.1f}" for v in bent))
        if straight:
            print(f"    held at the STRAIGHT end {len(straight)}x: " + ", ".join(f"{v:+.1f}" for v in straight))
        if not ends:
            print("    not moved through its range yet")


if __name__ == "__main__":
    main(sys.argv[1])
