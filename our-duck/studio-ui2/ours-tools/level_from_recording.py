#!/usr/bin/env python3
"""Level check on a recording, with the floor's slope taken out. ours 2026-12-11 per Dhruv.

Runs the SAME code as the app's Level check (studio/ours/level.py) on a duck_logger recording made over ssh, so
the IMU can be measured without installing anything on the duck:

    python3 ours-tools/level_from_recording.py RUN.jsonl [RUN2.jsonl ...] [--mount w,x,y,z]

For each recording it finds every still stand, works out how much the IMU reads beyond what the legs explain,
notes which way the duck was facing, and then fits "IMU error + floor slope" over the stands (fit_facings).
One recording = one fit: headings and floor are only comparable inside one run of the duck's main program.

How to record a good one: duck standing on a hard floor, hands off 5 s; lift, turn it right around, put it down
on the same spot, hands off 5 s; do that twice each way. Verdicts: need_turn (the stands all face one way),
disagree (a stand does not fit a flat floor), ok, fix (with the new mount when --mount gives the current one).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.ours import level  # noqa: E402


def payloads(path):
    for line in open(path, "rb"):
        if b'"robot.state"' in line:
            try:
                yield json.loads(line)["params"]
            except (ValueError, KeyError):
                continue


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("recordings", nargs="+")
    ap.add_argument("--mount", help="the mount robotd uses now, w,x,y,z (to print the corrected one)")
    a = ap.parse_args(argv)
    mount = [float(v) for v in a.mount.split(",")] if a.mount else None
    for path in a.recordings:
        res = level.check(list(payloads(path)))
        rows = [r for r in res["windows"] if r["feet_disagree_deg"] <= level.FEET_AGREE_DEG]
        dropped = len(res["windows"]) - len(rows)
        print(f"\n{path}: {len(res['windows'])} still stands, {len(rows)} usable"
              + (f" ({dropped} dropped: the two feet disagree by more than {level.FEET_AGREE_DEG:g} deg)" if dropped else ""))
        if not rows:
            print("  no usable stand")
            continue
        print("  stand  at s   still s  kind   facing deg   IMU error (nose-down, right-down)")
        for i, r in enumerate(rows, 1):
            yaw = "   none" if r["yaw_deg"] is None else f"{r['yaw_deg']:+7.1f}"
            print(f"  {i:5d} {r['t0']:6.1f} {r['span_s']:8.1f}  {r['kind']:5s}  {yaw}      {r['bias'][0]:+5.2f}, {r['bias'][1]:+5.2f}")
        fit = level.fit_facings(rows, current_mount=mount)
        print(f"  verdict: {fit['verdict']}. {fit['say']}")
        for k in ("turn_deg", "bias_nose_down", "bias_right_down", "floor_slope_deg", "leftover_max_deg", "leftover_deg",
                  "new_mount_wxyz"):
            if k in fit:
                print(f"    {k}: {fit[k]}")
        old = level._median([r["bias"][0] for r in rows]), level._median([r["bias"][1] for r in rows])
        print(f"    (the 8 Dec rule, floor assumed level: median {old[0]:+.2f} nose-down, {old[1]:+.2f} right-down)")


if __name__ == "__main__":
    main()
