#!/usr/bin/env python3
"""What the IMU reads, pose by pose, from a recording that may still be growing (added 2026-12-11 per Dhruv).

    imu_now.py RUN.jsonl [--last 3]     the last N seconds
    imu_now.py RUN.jsonl --poses        every still pose in the file (the duck not moving for 2 s or more)

Tilt is how far the body is from upright: nose-down (+) / nose-up (-), right side down (+) / left side down (-).
Upright reads 0 / 0. Flat on its back reads -90 nose-down. Turn rates should read 0 when the duck is still.
"""
import json
import math
import statistics as S
import sys

D = math.degrees


def load(path):
    out, cpu = [], None
    for line in open(path, "rb"):
        if b'"robot.state"' in line:
            try:
                out.append(json.loads(line)["params"])
            except (ValueError, KeyError):
                pass
        elif b'"k":"cpu"' in line:
            try:
                cpu = json.loads(line)
            except ValueError:
                pass
    return out, cpu


def tilt(g):
    n = math.sqrt(sum(c * c for c in g)) or 1.0
    return D(math.asin(max(-1, min(1, g[0] / n)))), D(math.asin(max(-1, min(1, -g[1] / n)))), n


def describe(win):
    g = [S.mean(s["safety"]["gravity"][i] for s in win) for i in range(3)]
    p, r, n = tilt(g)
    gy = [S.mean(D(s["imu"]["gyro"][i]) for s in win) for i in range(3)]
    return (f"gravity [{g[0]:+.3f}, {g[1]:+.3f}, {g[2]:+.3f}] (length {n:.3f}) | tilt {p:+6.1f} nose-down, {r:+5.1f} right-down | "
            f"turn rates roll {gy[0]:+.2f}, pitch {gy[1]:+.2f}, yaw {gy[2]:+.2f} deg/s | heading {D(win[-1]['odom']['yaw']):+.0f}")


def main():
    path = sys.argv[1]
    st, cpu = load(path)
    if not st:
        print("no frames yet")
        return
    t0 = st[0]["t"]
    head = f"{len(st)} frames, {st[-1]['t'] - t0:.0f} s recorded; motors off: {(st[-1].get('safety') or {}).get('limp')}"
    if cpu and cpu.get("temp_mC"):
        head += f"; brain {max(cpu['temp_mC']) / 1000:.0f} C"
    print(head)
    if "--poses" in sys.argv:
        i = 0
        while i < len(st):
            j = i
            a = tilt(st[i]["safety"]["gravity"])
            while j + 1 < len(st):
                b = tilt(st[j + 1]["safety"]["gravity"])
                if abs(b[0] - a[0]) > 0.4 or abs(b[1] - a[1]) > 0.4:
                    break
                j += 1
            if st[j]["t"] - st[i]["t"] >= 2.0:
                print(f"  {st[i]['t'] - t0:5.0f}-{st[j]['t'] - t0:5.0f} s: " + describe(st[i:j + 1]))
                i = j + 1
            else:
                i += 5
    else:
        last = float(sys.argv[sys.argv.index("--last") + 1]) if "--last" in sys.argv else 3.0
        win = [s for s in st if s["t"] >= st[-1]["t"] - last]
        print(f"  last {last:g} s: " + describe(win))


if __name__ == "__main__":
    main()
