"""Level check: is the IMU mounted tilted? (added 2026-12-08 per Dhruv; moved into Our Duck Studio the same day,
replacing duckhub/level.py, which was deleted with duckhub)

Why: in training, standing at HOME = trunk level, and every walk reads its balance from the IMU. An IMU
module mounted (or calibrated) a degree or two off makes the walk lean the wrong way. Training cannot learn
it away (IMU randomisation is zero-centred); it is a calibration value (robotd's `imu_mount_quat`).
His duck, 7 Dec: +1.2 deg nose-down, +1.0 deg right-down; in the twin that turns 4/23 step-backs into 10/23.
The designer's first duck: +8.5 deg. Their notes: re-check after hard falls or touching the IMU.

How (the designer's sim_home_tilt.py, here in pure Python so it runs on the duck): take the REAL joint angles
while the duck stands still on a flat floor, keep both soles as flat as in the model's STAND pose, and work
out how the trunk must be tilted. IMU reading minus that = the mount error. Only rotations are needed, from
`data/microduck_kinematics.json` (exported from the training MJCF by twin/export_kinematics.py).

This module only measures and computes. It never writes the calibration: robotd owns that file. Our Duck Studio
shows the corrected mount but does not write or stage it (8 Dec: the write path, Studio's checklist step 3, rewrites
the whole calibration file and restarts robotd; which path to use is decided with Dhruv after the numbers).

Why not Studio's standing calibration alone: it assumes the trunk is level at HOME (home_gravity = (0,0,-1),
studio/imu_calib.py step 5) and folds ANY standing tilt into the mount, including tilt that comes from the
legs (joint zeros). This check takes the legs out first, so only the mount error is corrected.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ORDER15 = ["left_hip_yaw", "left_hip_roll", "left_hip_pitch", "left_knee", "left_ankle",
           "neck_pitch", "head_pitch", "head_yaw", "head_roll", "mouth",
           "right_hip_yaw", "right_hip_roll", "right_hip_pitch", "right_knee", "right_ankle"]
# Stillness and window rules: the same as twin/imu_mount_check.py (validated on the twin: injected
# -2/-4/-6/+3 deg read back as -2.3/-4.3/-6.2/+2.5).
GYRO_MAX = 0.15          # rad/s
GRAVITY_SPREAD_MAX = 1.5  # deg, inside one window (used when a frame has no gyro, e.g. the demo duck)
SETTLE_S = 1.5           # after the last non-zero command
MIN_S = 1.0
FEET_AGREE_DEG = 2.0     # both soles flat -> both give the same trunk tilt
# Verdict bands (the designer's notes: "over 1-2 deg, recalibrate"):
OK_DEG = 1.0
RECAL_DEG = 2.0

_KIN = None


# ── tiny 3x3 maths (no numpy on the duck) ──────────────────────────────────
def _qmat(q):
    w, x, y, z = q
    n = math.sqrt(w * w + x * x + y * y + z * z)
    w, x, y, z = w / n, x / n, y / n, z / n
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]


def _axis_angle(axis, a):
    x, y, z = axis
    n = math.sqrt(x * x + y * y + z * z)
    h = a / 2
    s = math.sin(h) / n
    return _qmat([math.cos(h), x * s, y * s, z * s])


def _mm(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _T(A):
    return [[A[j][i] for j in range(3)] for i in range(3)]


def _mv(A, v):
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]


def tilt_angles(g):
    """(nose-down +, right-side-down +) in degrees, from gravity in the trunk/IMU frame."""
    n = math.sqrt(sum(c * c for c in g))
    return math.degrees(math.asin(g[0] / n)), math.degrees(math.asin(-g[1] / n))


# ── kinematics ─────────────────────────────────────────────────────────────
def kinematics():
    global _KIN
    if _KIN is None:
        _KIN = json.loads((Path(__file__).parent / "data" / "microduck_kinematics.json").read_text(encoding="utf-8"))
    return _KIN


def _orient(qmap, trunk_quat=(1.0, 0.0, 0.0, 0.0)):
    """World rotation of every body for these joint angles, the trunk at `trunk_quat`."""
    kin = kinematics()
    R = []
    for i, b in enumerate(kin["bodies"]):
        if i == 0:
            R.append([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
            continue
        if b["parent"] == 0:   # the trunk: a free body under the world, placed by qpos (body quat unused)
            R.append(_qmat(trunk_quat))
            continue
        r = _mm(R[b["parent"]], _qmat(b["quat"]))
        for j in b["joints"]:
            q = 0.0 if j["name"].startswith("passive") else qmap.get(j["name"], 0.0)
            r = _mm(r, _axis_angle(j["axis"], q))
        R.append(r)
    return R


_REF = None


def _reference():
    global _REF
    if _REF is None:
        kin = kinematics()
        R = _orient(kin["stand_joints"], kin["stand_trunk_quat"])
        names = [b["name"] for b in kin["bodies"]]
        _REF = {f: R[names.index(f)] for f in kin["feet"]}
    return _REF


def expected_tilt(joints15):
    """Trunk tilt the legs explain, one (nose-down, right-down) per sole assumed flat."""
    kin = kinematics()
    qmap = dict(zip(ORDER15, joints15))
    R = _orient(qmap)
    names = [b["name"] for b in kin["bodies"]]
    site = kin["imu_site"]
    r_imu = _mm(R[site["body"]], _qmat(site["quat"]))
    out = []
    for f, ref in _reference().items():
        r_world_trunk = _mm(ref, _T(R[names.index(f)]))     # keep this sole as in STAND
        g = _mv(_T(_mm(r_world_trunk, r_imu)), [0.0, 0.0, -1.0])
        out.append(tilt_angles(g))
    return out


# ── windows ────────────────────────────────────────────────────────────────
def small_frame(p):
    """Normalise a robot.state payload (or a recorded line's params) to what the check needs.

    Already-small frames (the hub keeps these) pass through unchanged."""
    if "bad" in p and "applied" in p:
        return p
    s = p.get("safety") or {}
    g = s.get("gravity")
    j = p.get("joints")
    if not g or not j or len(j) < 15:
        return None
    gyro = (p.get("imu") or {}).get("gyro")
    return {"t": float(p.get("t", 0.0)), "policy": p.get("policy"), "joints": j[:15], "gravity": g,
            "gyro": math.sqrt(sum(v * v for v in gyro)) if gyro else None,
            "applied": (p.get("move") or {}).get("applied") or [0, 0, 0],
            "bad": bool(s.get("limp") or s.get("fallen"))}


def still_windows(payloads):
    """Still standing windows: `held` (HOME) or walk with zero command for >= SETTLE_S, still, not limp."""
    out, cur, kind, last_move = [], [], None, -1e9

    def close():
        if cur and cur[-1]["t"] - cur[0]["t"] >= MIN_S:
            gs = [tilt_angles(f["gravity"]) for f in cur]
            spread = max(max(a[0] for a in gs) - min(a[0] for a in gs), max(a[1] for a in gs) - min(a[1] for a in gs))
            if any(f["gyro"] is not None for f in cur) or spread <= GRAVITY_SPREAD_MAX:
                out.append((kind, list(cur)))

    for p in payloads:
        f = small_frame(p)
        if f is None:
            continue
        moving = any(abs(v) > 1e-3 for v in f["applied"])
        if moving:
            last_move = f["t"]
        ok = not f["bad"] and (f["gyro"] is None or f["gyro"] < GYRO_MAX)
        if f["policy"] == "walk":
            ok = ok and not moving and f["t"] - last_move >= SETTLE_S
        elif f["policy"] != "held":
            ok = False
        k = f["policy"] if ok else None
        if k != kind or not ok:
            close()
            cur, kind = [], k
        if ok:
            cur.append(f)
    close()
    return out


def _median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def check(payloads, current_mount=None):
    """Measure the IMU mount error over every still stand in `payloads`. Returns a dict for the page/agents."""
    rows = []
    for kind, W in still_windows(payloads):
        j = [sum(f["joints"][i] for f in W) / len(W) for i in range(15)]
        g = [sum(f["gravity"][i] for f in W) / len(W) for i in range(3)]
        meas = tilt_angles(g)
        exp = expected_tilt(j)
        disagree = max(abs(exp[0][0] - exp[1][0]), abs(exp[0][1] - exp[1][1]))
        ep = sum(e[0] for e in exp) / len(exp)
        er = sum(e[1] for e in exp) / len(exp)
        rows.append({"kind": kind, "t0": round(W[0]["t"], 1), "span_s": round(W[-1]["t"] - W[0]["t"], 1),
                     "measured": [round(meas[0], 2), round(meas[1], 2)], "expected": [round(ep, 2), round(er, 2)],
                     "feet_disagree_deg": round(disagree, 2),
                     "bias": [round(meas[0] - ep, 2), round(meas[1] - er, 2)]})
    good = [r for r in rows if r["feet_disagree_deg"] <= FEET_AGREE_DEG]
    still_s = round(sum(r["span_s"] for r in good), 1)
    res = {"windows": rows, "used": len(good), "found": len(rows), "still_s": still_s}
    # one 3 s still stand is enough (the designer used one); several shorter ones also do
    if len(good) < 3 and still_s < 3.0:
        res.update(verdict="need_stand",
                   say="Need a still stand: duck on a flat floor, standing (HOME or walk with no command), "
                       "hands off, 5 s. Then check again.")
        return res
    bp = _median([r["bias"][0] for r in good])
    br = _median([r["bias"][1] for r in good])
    size = math.hypot(bp, br)
    verdict = "ok" if size <= OK_DEG else ("recalibrate_soon" if size <= RECAL_DEG else "recalibrate")
    res.update(bias_nose_down=round(bp, 2), bias_right_down=round(br, 2), size_deg=round(size, 2), verdict=verdict,
               say={"ok": f"IMU level within {OK_DEG:.0f} deg: fine.",
                    "recalibrate_soon": f"IMU reads {bp:+.1f} deg nose-down, {br:+.1f} deg right-down more than the legs "
                                        "explain. Small, but it adds to stepping back. Recalibrate when convenient.",
                    "recalibrate": f"IMU reads {bp:+.1f} deg nose-down, {br:+.1f} deg right-down more than the legs "
                                   "explain. Recalibrate before judging the walk."}[verdict])
    if current_mount and len(current_mount) == 4:
        res["current_mount_wxyz"] = [float(v) for v in current_mount]
        res["new_mount_wxyz"] = [round(v, 9) for v in corrected_mount(bp, br, current_mount)]
    return res


# ── the fix (the designer's imu_mount_fix.py): M' = C (x) M ────────────────
def _qmul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)


def corrected_mount(nose_down_deg, right_down_deg, mount_wxyz):
    """New robotd mount quaternion [w,x,y,z] that removes this much nose-down / right-down reading."""
    p, r = math.radians(nose_down_deg), math.radians(right_down_deg)
    C = _qmul((math.cos(p / 2), 0.0, math.sin(p / 2), 0.0), (math.cos(r / 2), math.sin(r / 2), 0.0, 0.0))
    N = _qmul(C, tuple(mount_wxyz))
    n = math.sqrt(sum(c * c for c in N))
    return [c / n for c in N]


def find_mount(obj):
    """robotd's current `imu_mount_quat`, wherever it sits in a busStatus / calibration reply (or None)."""
    if isinstance(obj, dict):
        v = obj.get("imu_mount_quat")
        if isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v):
            return v
        for x in obj.values():
            found = find_mount(x)
            if found:
                return found
    elif isinstance(obj, list):
        for x in obj:
            found = find_mount(x)
            if found:
                return found
    return None
