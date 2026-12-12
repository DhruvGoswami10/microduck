#!/usr/bin/env python3
"""Is his duck's IMU mounted tilted? Measured from recordings he already has (added 2026-12-08 per Dhruv).

The designer's method (microduck-replica tools/radxa/onboard-analysis: capture_home.py + sim_home_tilt.py,
their 12 Oct notes): in training, standing at HOME = trunk level (IMU 0°). So: take the duck's REAL joint
angles while it stands still on a flat floor, put them in the model with both soles flat, and compute how
much the trunk SHOULD tilt. IMU reading minus that = how far the IMU module is mounted off. The designer
found +8.2..+8.9° (nose-down) on their first duck. Training cannot learn this away (IMU randomisation is
zero-centred); it is a calibration value in robotd (`imu_mount_quat`).

This version reads OUR recordings (duck_logger .jsonl, robot.state frames) and uses every still standing
window, not just one: `held` frames (HOME, before walking) and walk frames after a stop (command zero for
>= 1.5 s). Each window must be still (gyro < 0.15 rad/s), not limp/fallen.

    imu_mount_check.py SCENE.xml REC.jsonl [REC.jsonl ...] [--json OUT]

Needs mujoco (run it with the training venv's python on the Spark).
"""
import argparse
import json
import math
import sys

import numpy as np

ORDER15 = ["left_hip_yaw", "left_hip_roll", "left_hip_pitch", "left_knee", "left_ankle",
           "neck_pitch", "head_pitch", "head_yaw", "head_roll", "mouth",
           "right_hip_yaw", "right_hip_roll", "right_hip_pitch", "right_knee", "right_ankle"]
GYRO_MAX = 0.15        # rad/s: the trunk is still
SETTLE_S = 1.5         # after the last non-zero command, before a walk-stance window counts
MIN_S = 1.0            # shortest window


def frames(path):
    for line in open(path, errors="replace"):
        if '"robot.state"' not in line:
            continue
        try:
            p = json.loads(line)["params"]
        except (ValueError, KeyError):
            continue
        yield p


def windows(path):
    """Yield (kind, [frames]) for each still standing window in one recording."""
    cur, kind, last_move_t = [], None, -1e9

    def flush():
        if cur and cur[-1]["t"] - cur[0]["t"] >= MIN_S:
            return (kind, list(cur))
        return None

    for p in frames(path):
        t = p["t"]
        applied = p.get("move", {}).get("applied", [0, 0, 0])
        moving_cmd = any(abs(v) > 1e-3 for v in applied)
        if moving_cmd:
            last_move_t = t
        s = p.get("safety", {})
        gyro = math.sqrt(sum(v * v for v in p["imu"]["gyro"]))
        pol = p.get("policy")
        ok = (not s.get("limp")) and (not s.get("fallen")) and gyro < GYRO_MAX and s.get("gravity")
        if pol == "walk":
            ok = ok and not moving_cmd and t - last_move_t >= SETTLE_S
        elif pol != "held":
            ok = False
        k = pol if ok else None
        if k != kind or not ok:
            w = flush()
            if w:
                yield w
            cur, kind = [], k
        if ok:
            cur.append(p)
    w = flush()
    if w:
        yield w


def mean(rows):
    return [sum(r[i] for r in rows) / len(rows) for i in range(len(rows[0]))]


def tilt_angles(v):
    """(nose-down +, right-side-down +) in degrees from gravity in the trunk frame (designer's ang())."""
    n = float(np.linalg.norm(v))
    return math.degrees(math.asin(v[0] / n)), math.degrees(math.asin(-v[1] / n))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene")
    ap.add_argument("recs", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    import mujoco

    m = mujoco.MjModel.from_xml_path(a.scene)
    d = mujoco.MjData(m)
    bodies = [m.body(i).name for i in range(m.nbody)]
    feet = [b for b in bodies if "foot" in b.lower()] or [b for b in bodies if "ankle" in b.lower()]
    q0 = m.key("STAND").qpos.copy()

    def fk(q):
        d.qpos[:] = q
        mujoco.mj_kinematics(m, d)
        return {b: d.body(b).xmat.reshape(3, 3).copy() for b in feet}, d.site("imu").xmat.reshape(3, 3).copy()

    ref, imu_ref = fk(q0)
    g_of = lambda R: R.T @ np.array([0.0, 0.0, -1.0])
    stand_tilt = tilt_angles(g_of(imu_ref))

    def expected(joints15):
        qmap = dict(zip(ORDER15, joints15))
        q = q0.copy()
        q[3:7] = [1, 0, 0, 0]
        for i in range(m.njnt):
            if m.jnt_type[i] == 0:
                continue
            n = m.joint(i).name
            q[m.jnt_qposadr[i]] = 0.0 if n.startswith("passive") else qmap.get(n, 0.0)
        Rs, Rimu = fk(q)
        # each sole kept as it is in STAND (flat): R_world_trunk = R_ref_foot @ R_trunkframe_foot^T
        return [tilt_angles(g_of(ref[f] @ Rs[f].T @ Rimu)) for f in feet]

    rows = []
    for path in a.recs:
        for kind, W in windows(path):
            j = mean([w["joints"] for w in W])
            g = mean([w["safety"]["gravity"] for w in W])
            meas = tilt_angles(np.array(g))
            exp = expected(j)
            spread = max(abs(exp[0][0] - exp[1][0]), abs(exp[0][1] - exp[1][1]))
            ep = sum(e[0] for e in exp) / len(exp)
            er = sum(e[1] for e in exp) / len(exp)
            rows.append({"rec": path.rsplit("/", 1)[-1], "kind": kind, "t0": round(W[0]["t"], 1),
                         "span_s": round(W[-1]["t"] - W[0]["t"], 1), "frames": len(W),
                         "measured": [round(meas[0], 2), round(meas[1], 2)],
                         "expected": [round(ep, 2), round(er, 2)],
                         "feet_disagree_deg": round(spread, 2),
                         "bias": [round(meas[0] - ep, 2), round(meas[1] - er, 2)],
                         "expected_per_foot": [[float(x) for x in e] for e in exp],
                         "joints15": [float(x) for x in j], "gravity": [float(x) for x in g]})
    print(f"model {a.scene.rsplit('/', 1)[-1]}: feet {feet}; STAND keyframe itself reads "
          f"nose-down {stand_tilt[0]:+.2f}, right-down {stand_tilt[1]:+.2f}")
    print(f"{'recording':30s} {'kind':5s} {'t0':>7s} {'s':>5s}  measured(nd,rd)  expected(nd,rd)  feet-diff  BIAS(nd,rd)")
    for r in rows:
        print(f"{r['rec']:30s} {r['kind']:5s} {r['t0']:7.1f} {r['span_s']:5.1f}  "
              f"{r['measured'][0]:+6.2f} {r['measured'][1]:+6.2f}    {r['expected'][0]:+6.2f} {r['expected'][1]:+6.2f}"
              f"    {r['feet_disagree_deg']:5.2f}    {r['bias'][0]:+6.2f} {r['bias'][1]:+6.2f}")
    good = [r for r in rows if r["feet_disagree_deg"] <= 2.0]
    if good:
        bp = np.array([r["bias"][0] for r in good])
        br = np.array([r["bias"][1] for r in good])
        print(f"\nwindows with both soles consistent (feet differ <= 2 deg): {len(good)} of {len(rows)}")
        print(f"IMU mount bias, nose-down +: median {np.median(bp):+.2f}  (IQR {np.percentile(bp, 25):+.2f}..{np.percentile(bp, 75):+.2f})")
        print(f"IMU mount bias, right-down +: median {np.median(br):+.2f}  (IQR {np.percentile(br, 25):+.2f}..{np.percentile(br, 75):+.2f})")
    if a.json:
        json.dump({"stand_tilt": stand_tilt, "rows": rows}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
