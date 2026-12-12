#!/usr/bin/env python3
"""Quick look at a twin recording: true trunk path, tilt, and knee tracking. Added 2026-12-08 per Dhruv.

    twin_summary.py rec.jsonl [every_s]
"""
import json
import math
import statistics as S
import sys

D = math.degrees


def yaw(q):
    w, x, y, z = q
    return D(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


def pitch(q):   # + = nose down (matches lean_analysis.py's sign: gravity x > 0 when tipped forward)
    w, x, y, z = q
    return D(math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x)))))


def main(path, every=0.5):
    truth, frames, events = [], [], []
    for line in open(path):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("k") == "truth":
            truth.append(d)
        elif d.get("k") == "event":
            events.append(d)
        elif d.get("method") == "robot.state":
            frames.append(d["params"])
    print(f"{path}: {len(frames)} robot.state frames, {len(truth)} truth samples, {len(events)} events")
    last = -1e9
    t0 = truth[0]["sim_time"] if truth else 0
    for t in truth:
        if t["sim_time"] - last < every:
            continue
        last = t["sim_time"]
        tr = t["trunk"]
        print(f"  {t['sim_time'] - t0:6.1f}s  x {tr[0]:+.3f}  y {tr[1]:+.3f}  z {tr[2]:.3f}  yaw {yaw(tr[3:7]):+7.1f}  "
              f"pitch {pitch(tr[3:7]):+5.1f}  {'HELD' if t['held'] else ''}")
    walk = [f for f in frames if f.get("policy") == "walk" and f.get("joints") and f.get("targets")]
    if walk:
        for k, name in ((3, "L knee"), (13, "R knee"), (2, "L hip pitch"), (12, "R hip pitch")):
            err = [D(f["joints"][k] - f["targets"][k]) for f in walk]
            print(f"  {name:12s} joint - target: median {S.median(err):+5.1f}  p5 {sorted(err)[len(err)//20]:+5.1f}  "
                  f"p95 {sorted(err)[len(err)*19//20]:+5.1f} deg  ({len(err)} walk frames)")
    if frames:
        loops = [f.get("loop", {}) for f in frames if isinstance(f.get("loop"), dict)]
        if loops:
            print(f"  loop missed ticks {loops[0].get('missed')} -> {loops[-1].get('missed')}")
        print(f"  policies seen: {sorted(set(str(f.get('policy')) for f in frames))}")


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.5)
