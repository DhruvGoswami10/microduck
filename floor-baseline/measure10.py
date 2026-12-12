#!/usr/bin/env python3
"""One timed measurement from the live recording (added 2026-12-11 per Dhruv: "measure 10 seconds each ... give me
the cue ... hip positions specifically"). Read-only: it only reads the files record.sh and bus_poll.py are writing.

    measure10.py RUN.jsonl [BUS.jsonl] [--seconds 10] [--label 1]

Waits N seconds from the moment it starts, then reports what the duck did in exactly that window: whether it was
still, the hip joints left and right (real, and asked when the motors are on), knees and ankles, the body tilt
from the IMU, what the legs say the tilt should be, and the hip servos' current. Right side mirrored, so equal
numbers mean equal poses. Each result is also appended to <date>/hip-measurements.txt.
"""
import json
import math
import os
import statistics as S
import sys
import time

D = math.degrees
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "20 Our Duck", "studio-ui2"))
try:
    from studio.ours import level
except Exception:                                    # noqa: BLE001
    level = None
PAIRS = [("hip yaw", 0, 10, 20, 10), ("hip tilt", 1, 11, 21, 11), ("hip pitch", 2, 12, 22, 12), ("knee", 3, 13, 23, 13),
         ("ankle", 4, 14, 24, 14)]


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    run = sys.argv[1]
    bus = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else None
    seconds = float(arg("--seconds", 10))
    label = arg("--label", "?")
    if "--wait-still" in sys.argv:
        # do not start the clock while the duck is being handled: wait until no joint has moved more than
        # 0.5 deg in the last 1.5 s (give up after 40 s and measure anyway, saying so)
        waited = time.time()
        while time.time() - waited < 40:
            size = os.path.getsize(run)
            with open(run, "rb") as f:
                f.seek(max(0, size - 600000))
                tail = []
                for line in f:
                    if b'"robot.state"' in line:
                        try:
                            tail.append(json.loads(line)["params"])
                        except (ValueError, KeyError):
                            pass
            if tail:
                recent = [s for s in tail if s["t"] >= tail[-1]["t"] - 1.5]
                if len(recent) > 20 and max(max(D(s["joints"][i]) for s in recent) - min(D(s["joints"][i]) for s in recent)
                                            for i in range(15)) < 0.5:
                    break
            time.sleep(0.4)
        print(f"(waited {time.time() - waited:.0f} s for the duck to be still)")
    off = os.path.getsize(run)
    boff = os.path.getsize(bus) if bus and os.path.exists(bus) else 0
    t_start = time.time()
    time.sleep(seconds)
    t_end = time.time()
    st = []
    with open(run, "rb") as f:
        f.seek(off)
        for line in f:
            if b'"robot.state"' in line:
                try:
                    st.append(json.loads(line)["params"])
                except (ValueError, KeyError):
                    pass
    lines = [f"MEASUREMENT {label}: {time.strftime('%H:%M:%S', time.localtime(t_start))} to "
             f"{time.strftime('%H:%M:%S', time.localtime(t_end))} UAE, {len(st)} frames"]
    if len(st) < 30:
        lines.append("  NOT ENOUGH DATA: is the recording still running?")
        print("\n".join(lines))
        return
    limp = sum(1 for s in st if (s.get("safety") or {}).get("limp")) > len(st) / 2
    moved = max(max(D(s["joints"][i]) for s in st) - min(D(s["joints"][i]) for s in st) for i in range(15))
    lines.append(f"  motors {'OFF (limp)' if limp else 'ON'}, mode '{st[-1].get('policy')}'; "
                 + ("STILL" if moved < 1.0 else f"MOVED during the window (a joint changed by {moved:.1f} deg): redo"))
    j = [S.mean(s["joints"][i] for s in st) for i in range(15)]
    tg = [S.mean(s["targets"][i] for s in st) for i in range(15)]
    cur = {}
    if bus and os.path.exists(bus):
        rows = []
        with open(bus, "rb") as f:
            f.seek(boff)
            for line in f:
                try:
                    x = json.loads(line)
                except ValueError:
                    continue
                if x.get("k") == "bus" and isinstance(x.get("r"), dict) and "native" in x["r"]:
                    rows.append({q["id"]: q for q in x["r"]["native"]["joints"]})
        for sid in (10, 11, 12, 13, 14, 20, 21, 22, 23, 24):
            v = [abs(r[sid]["current_raw"]) for r in rows if sid in r]
            if v:
                cur[sid] = S.median(v)
    lines.append(f"  {'joint':10s} {'LEFT':>8s} {'RIGHT*':>8s} {'R-L':>6s}" + ("" if limp else f" {'asked':>7s} {'L off':>6s} {'R off':>6s}")
                 + (f" {'current L/R':>12s}" if cur else "") + "      (* right mirrored)")
    for name, li, ri, lid, rid in PAIRS:
        l, r = D(j[li]), -D(j[ri])
        row = f"  {name:10s} {l:+8.1f} {r:+8.1f} {r - l:+6.1f}"
        if not limp:
            row += f" {D(tg[li]):+7.1f} {l - D(tg[li]):+6.1f} {r + D(tg[ri]):+6.1f}"
        if cur:
            row += f" {cur.get(lid, float('nan')):6.0f}/{cur.get(rid, float('nan')):<5.0f}"
        lines.append(row)
    g = [S.mean(s["safety"]["gravity"][i] for s in st) for i in range(3)]
    n = math.sqrt(sum(c * c for c in g)) or 1.0
    lines.append(f"  body tilt (IMU): {D(math.asin(g[0] / n)):+.1f} nose-down, {D(math.asin(-g[1] / n)):+.1f} right side down")
    if level is not None and not limp and abs(g[2] / n) > 0.9:
        e = level.expected_tilt(j)
        lines.append(f"  legs say the body should tilt: left foot {e[0][0]:+.1f} / {e[0][1]:+.1f}, right foot {e[1][0]:+.1f} / {e[1][1]:+.1f} "
                     f"(nose-down / right-down); the two feet disagree by {max(abs(e[0][0] - e[1][0]), abs(e[0][1] - e[1][1])):.1f} deg")
    out = "\n".join(lines)
    print(out)
    day = os.path.join(HERE, time.strftime("%Y-%m-%d"))
    os.makedirs(day, exist_ok=True)
    with open(os.path.join(day, "hip-measurements.txt"), "a") as f:
        f.write(out + "\n\n")


if __name__ == "__main__":
    main()
