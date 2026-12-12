#!/usr/bin/env python3
"""Read a recording while it is still being written and say what the joints are doing (added 2026-12-11 per Dhruv).

For the live checks of 11 Dec (tray zero check, knees by hand, stands): Dhruv does the thing on the duck, this
reads the feed that record.sh is saving and prints it. Read-only: it only opens files on this Mac.

    live_joints.py RUN.jsonl [--last 3] [--bus BUS.jsonl] [--range]

  default   the average of each joint over the last N seconds, left next to right (right mirrored so equal
            angles mean equal poses), and the gap between the two sides
  --range   the lowest and highest angle each joint reached in the whole file (for the by-hand sweep)
  --bus     also print servo temperature, volts, load and servo 33's timeout count from a bus_poll.py file
"""
import argparse
import json
import math

NAMES = ["L hip yaw", "L hip tilt", "L hip pitch", "L knee", "L ankle", "neck pitch", "head pitch", "head yaw",
         "head roll", "mouth", "R hip yaw", "R hip tilt", "R hip pitch", "R knee", "R ankle"]
PAIRS = [("hip yaw", 0, 10), ("hip tilt", 1, 11), ("hip pitch", 2, 12), ("knee", 3, 13), ("ankle", 4, 14)]
D = math.degrees


def frames(path):
    out, cpu = [], None
    for line in open(path, "rb"):
        if b'"robot.state"' in line:
            try:
                out.append(json.loads(line)["params"])
            except (ValueError, KeyError):
                pass                                   # the last line may be half-written
        elif b'"k":"cpu"' in line:
            try:
                cpu = json.loads(line)
            except ValueError:
                pass
    return out, cpu


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run")
    ap.add_argument("--last", type=float, default=3.0)
    ap.add_argument("--bus")
    ap.add_argument("--range", action="store_true")
    a = ap.parse_args()
    st, cpu = frames(a.run)
    if not st:
        print("no robot.state frames yet")
        return
    t1 = st[-1]["t"]
    print(f"{len(st)} frames, {t1 - st[0]['t']:.0f} s recorded; mode '{st[-1].get('policy')}', "
          f"limp {(st[-1].get('safety') or {}).get('limp')}, fallen {(st[-1].get('safety') or {}).get('fallen')}"
          + (f"; brain {max(cpu['temp_mC']) / 1000:.0f} C at {cpu.get('khz', 0) / 1e6:.1f} GHz" if cpu and cpu.get('temp_mC') else ""))
    if a.range:
        print(f"{'joint':11s} {'lowest':>8s} {'highest':>8s} {'travel':>8s}")
        for i, n in enumerate(NAMES):
            v = [D(s["joints"][i]) for s in st]
            print(f"{n:11s} {min(v):+8.1f} {max(v):+8.1f} {max(v) - min(v):8.1f}")
        print("knees, right mirrored: left", f"{min(D(s['joints'][3]) for s in st):+.1f}..{max(D(s['joints'][3]) for s in st):+.1f}",
              "| right", f"{min(-D(s['joints'][13]) for s in st):+.1f}..{max(-D(s['joints'][13]) for s in st):+.1f}",
              "(+ = bent, - = straighter)")
    else:
        win = [s for s in st if s["t"] >= t1 - a.last]
        avg = [sum(D(s["joints"][i]) for s in win) / len(win) for i in range(15)]
        spread = [max(D(s["joints"][i]) for s in win) - min(D(s["joints"][i]) for s in win) for i in range(15)]
        print(f"average over the last {a.last:g} s ({len(win)} frames); 'moved' = how much it changed in that time")
        print(f"{'':10s} {'left':>7s} {'right*':>7s} {'gap':>6s} {'moved L/R':>11s}     (* right mirrored)")
        for n, li, ri in PAIRS:
            l, r = avg[li], -avg[ri]
            print(f"{n:10s} {l:+7.1f} {r:+7.1f} {r - l:+6.1f} {spread[li]:5.1f}/{spread[ri]:<5.1f}")
        print("head: " + ", ".join(f"{NAMES[i]} {avg[i]:+.1f}" for i in (5, 6, 7, 8, 9)))
        g = (win[-1].get("safety") or {}).get("gravity")
        if g:
            n = math.sqrt(sum(c * c for c in g)) or 1.0
            print(f"body tilt now: {D(math.asin(g[0] / n)):+.1f} nose-down, {D(math.asin(-g[1] / n)):+.1f} right-down "
                  f"(lying on its back reads about -90 nose-down)")
    if a.bus:
        last = None
        for line in open(a.bus, "rb"):
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get("k") == "bus" and isinstance(x.get("r"), dict) and "native" in x["r"]:
                last = x
        if last:
            js = {j["id"]: j for j in last["r"]["native"]["joints"]}
            to = {k: v["timeout"] for k, v in last["r"]["device_communication"]["by_id"].items() if v["timeout"]}
            print("servos now: " + ", ".join(f"{i}:{js[i]['temperature_c']}C/{js[i]['volts']:.1f}V" for i in sorted(js)))
            print(f"load now (knees): left 23 current {js[23]['current_raw']}, right 13 current {js[13]['current_raw']}; "
                  f"timeouts so far: {to or 'none'}; torque on: {last['r']['native'].get('torque_enabled')}")


if __name__ == "__main__":
    main()
