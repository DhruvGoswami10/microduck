#!/usr/bin/env python3
"""The same numbers for the real duck and the twin, from robotd's own robot.state frames.

Added 2026-12-08 per Dhruv. Everything is TIME-based (the real feed is ~34 Hz, the twin's 50 Hz;
counting frames would compare different windows). One function, two kinds of recording:
duck_logger.py runs (19 Floor Baseline) and twin_drive.py runs (which also carry the simulator's
true trunk pose in {"k": "truth"} lines).

    duck_metrics.py RUN.jsonl [RUN2.jsonl ...]          # prints a table, one column per run
    duck_metrics.py --json RUN.jsonl                    # machine-readable

Metrics (each is what one of his complaints means in numbers):
  stop_*      : forward walks that end with >= 1.2 s of no command. tip-back = most nose-up pitch in
                the 3 s after; stepped_back = odometry moved >= 3 cm backward in those 3 s.
  lean_speed  : with no command, speed 0.45 s after leaning back > 2 deg (the balance-reflex link).
  arc_*       : straight-forward commands >= 0.8 s: heading rate from odometry, deg/s (+ = left).
  afterturn_* : turns in place (|vyaw| > 0.3, no vx) followed by >= 1.2 s quiet: pitch and backing
                share in the 3 s after, split by direction (E = right = vyaw < 0, Q = left).
  knee_*      : |joint - target| median while walking with a command; signed error at rest.
  missed_pct  : control ticks missed / ticks, from robotd's loop counter.
"""
from __future__ import annotations

import bisect
import json
import math
import statistics as S
import sys

D = math.degrees
KNEES = {"L": 3, "R": 13}
QUIET_S = 1.2
AFTER_S = 3.0


def load(path):
    frames, truth = [], []
    for line in open(path, "rb"):
        if b'"robot.state"' in line:
            try:
                frames.append(json.loads(line)["params"])
            except (ValueError, KeyError):
                pass
        elif b'"truth"' in line:
            try:
                truth.append(json.loads(line))
            except ValueError:
                pass
    return frames, truth


def req(f):
    return (f.get("move") or {}).get("requested") or [0.0, 0.0, 0.0]


def pitch(f):
    g = (f.get("safety") or {}).get("gravity")
    if not g:
        return None
    return D(math.atan2(g[0], -g[2]))


def xy_yaw(f):
    o = f.get("odom") or {}
    p = o.get("position") or [0.0, 0.0]
    return p[0], p[1], o.get("yaw", 0.0)


def forward_disp(a, b):
    """Odometry displacement from frame a to b along a's heading (+ forward)."""
    xa, ya, yaw = xy_yaw(a)
    xb, yb, _ = xy_yaw(b)
    return (xb - xa) * math.cos(yaw) + (yb - ya) * math.sin(yaw)


def index_at(times, t):
    return min(bisect.bisect_left(times, t), len(times) - 1)


def metrics(path: str) -> dict:
    frames, truth = load(path)
    st = [f for f in frames if f.get("policy") == "walk" and "t" in f]
    out = {"run": path.split("/")[-1], "frames": len(frames), "walk_frames": len(st)}
    if len(st) < 50:
        out["note"] = "not enough walking frames"
        return out
    times = [f["t"] for f in st]
    out["walk_seconds"] = round(times[-1] - times[0], 1)
    out["rate_hz"] = round((len(st) - 1) / (times[-1] - times[0]), 1)
    moving = [any(abs(v) > 0.01 for v in req(f)) for f in st]

    def quiet_until(i, until):
        j = i
        while j < len(st) and st[j]["t"] < until:
            if moving[j]:
                return False
            j += 1
        return j < len(st)

    def episode_peak(i):
        """The strongest command of the driven stretch that ends just before frame i: (vx, vyaw) with the
        largest size each. Fixed 2026-12-11 per Dhruv: the stop rules looked only at the LAST driven frame, so a
        stop that eases down (a ramp ending at 0.02 m/s) was not counted as a stop at all, and a whole run of
        eased stops scored as "no stops"."""
        vx = wz = 0.0
        j = i - 1
        while j >= 0 and moving[j]:
            c = req(st[j])
            if abs(c[0]) > abs(vx):
                vx = c[0]
            if abs(c[2]) > abs(wz):
                wz = c[2]
            j -= 1
        return vx, wz

    # ── stops after walking forward ────────────────────────────────────────
    stops = []
    for i in range(1, len(st)):
        if moving[i - 1] and not moving[i] and episode_peak(i)[0] > 0.05 and quiet_until(i, st[i]["t"] + QUIET_S):
            stops.append(i)
    tips, backs, back_dists = [], 0, []
    for i in stops:
        j_end = index_at(times, st[i]["t"] + AFTER_S)
        window = [k for k in range(i, j_end + 1) if not moving[k]]
        ps = [p for p in (pitch(st[k]) for k in window) if p is not None]
        if ps:
            tips.append(min(ps))
        d = forward_disp(st[i], st[window[-1]]) if window else 0.0
        back_dists.append(d)
        if d <= -0.03:
            backs += 1
    out["stops"] = len(stops)
    if stops:
        out["stop_tipback_deg_median"] = round(S.median(tips), 1) if tips else None
        out["stop_tipback_deg_worst"] = round(min(tips), 1) if tips else None
        out["stop_stepped_back"] = f"{backs}/{len(stops)}"
        out["stop_disp_cm_median"] = round(100 * S.median(back_dists), 1)

    # ── leaning back -> moving back, no command ────────────────────────────
    back_v, level_v = [], []
    for i, f in enumerate(st):
        if moving[i]:
            continue
        j = index_at(times, f["t"] + 0.45)
        if j <= i or moving[j] or st[j]["t"] - f["t"] > 0.6:
            continue
        k = index_at(times, st[j]["t"] + 0.1)
        if k <= j or st[k]["t"] - st[j]["t"] > 0.3:
            continue
        v = forward_disp(st[j], st[k]) / (st[k]["t"] - st[j]["t"])
        p = pitch(f)
        if p is None:
            continue
        if p < -2:
            back_v.append(v)
        elif -1 <= p <= 1:
            level_v.append(v)
    if back_v and level_v:
        out["lean_speed_after_lean_back"] = round(S.median(back_v), 3)
        out["lean_speed_after_level"] = round(S.median(level_v), 3)
        out["lean_samples"] = f"{len(back_v)}/{len(level_v)}"

    # ── straight walks: the arc ────────────────────────────────────────────
    rates, i = [], 0
    while i < len(st):
        c = req(st[i])
        if c[0] > 0.05 and abs(c[1]) < 0.05 and abs(c[2]) < 0.05:
            j = i
            while j + 1 < len(st) and req(st[j + 1]) == c:
                j += 1
            dt = st[j]["t"] - st[i]["t"]
            if dt >= 0.8:
                dyaw = xy_yaw(st[j])[2] - xy_yaw(st[i])[2]
                dyaw = math.atan2(math.sin(dyaw), math.cos(dyaw))
                rates.append(D(dyaw) / dt)
            i = j + 1
        else:
            i += 1
    if rates:
        out["arc_walks"] = len(rates)
        out["arc_deg_s_median"] = round(S.median(rates), 1)
        out["arc_left_right"] = f"{sum(r > 1 for r in rates)}L/{sum(r < -1 for r in rates)}R"

    # ── after turning in place: E (right) vs Q (left) ──────────────────────
    after = {"E": [], "Q": []}
    for i in range(1, len(st)):
        if not (moving[i - 1] and not moving[i]):
            continue
        peak_vx, peak_wz = episode_peak(i)
        if abs(peak_wz) > 0.3 and abs(peak_vx) < 0.05 and quiet_until(i, st[i]["t"] + QUIET_S):
            side = "E" if peak_wz < 0 else "Q"
            j_end = index_at(times, st[i]["t"] + AFTER_S)
            window = [k for k in range(i, j_end + 1) if not moving[k]]
            ps = [p for p in (pitch(st[k]) for k in window) if p is not None]
            backing = 0
            for a, b in zip(window, window[1:]):
                dt = st[b]["t"] - st[a]["t"]
                if dt > 0 and forward_disp(st[a], st[b]) / dt < -0.02:
                    backing += 1
            after[side].append((S.median(ps) if ps else None, backing / max(1, len(window) - 1)))
    for side, rows in after.items():
        if rows:
            out[f"afterturn_{side}_n"] = len(rows)
            out[f"afterturn_{side}_pitch_median"] = round(S.median(r[0] for r in rows if r[0] is not None), 1)
            out[f"afterturn_{side}_backing_pct"] = round(100 * S.median(r[1] for r in rows), 0)

    # ── knees ──────────────────────────────────────────────────────────────
    for side, k in KNEES.items():
        walking = [abs(D(f["joints"][k] - f["targets"][k])) for i, f in enumerate(st)
                   if moving[i] and f.get("joints") and f.get("targets")]
        if walking:
            out[f"knee_{side}_abs_err_walking_median"] = round(S.median(walking), 1)
            out[f"knee_{side}_abs_err_walking_p95"] = round(sorted(walking)[len(walking) * 19 // 20], 1)
        rest = []
        for i in stops:
            j = index_at(times, st[i]["t"] + 1.0)
            jend = index_at(times, st[i]["t"] + QUIET_S)
            for q in range(j, jend + 1):
                f = st[q]
                if f.get("joints") and f.get("targets"):
                    rest.append(D(f["joints"][k] - f["targets"][k]))
        if rest:
            out[f"knee_{side}_err_rest_median"] = round(S.median(rest), 1)

    # ── control loop ───────────────────────────────────────────────────────
    loops = [(f.get("loop") or f.get("control_loop") or {}) for f in frames]
    loops = [l for l in loops if isinstance(l, dict) and "missed" in l]
    if len(loops) > 1 and frames[-1].get("t") and frames[0].get("t"):
        missed = loops[-1]["missed"] - loops[0]["missed"]
        ticks = (frames[-1]["t"] - frames[0]["t"]) * 50
        out["missed_pct"] = round(100 * missed / ticks, 2) if ticks > 0 else None

    # ── the twin only: odometry vs the true trunk ──────────────────────────
    if truth:
        moved = [t["trunk"] for t in truth if not t.get("held")]
        if len(moved) > 2:
            out["truth_path_m"] = round(sum(math.dist(a[:2], b[:2]) for a, b in zip(moved, moved[1:])), 2)
    return out


ROWS = [
    ("walk_seconds", "walking time (s)"), ("rate_hz", "frames per s"),
    ("stops", "forward stops (>=1.2 s quiet)"), ("stop_stepped_back", "  stepped back >=3 cm"),
    ("stop_disp_cm_median", "  odom move after stop (cm)"), ("stop_tipback_deg_median", "  tip-back pitch median"),
    ("stop_tipback_deg_worst", "  tip-back pitch worst"),
    ("lean_speed_after_lean_back", "speed 0.45 s after lean back >2°"), ("lean_speed_after_level", "  ... after level"),
    ("arc_walks", "straight walks >=0.8 s"), ("arc_deg_s_median", "  heading drift deg/s (+left)"),
    ("arc_left_right", "  curved left/right"),
    ("afterturn_E_n", "turns right (E) then stop"), ("afterturn_E_pitch_median", "  pitch after E"),
    ("afterturn_E_backing_pct", "  % time backing after E"),
    ("afterturn_Q_n", "turns left (Q) then stop"), ("afterturn_Q_pitch_median", "  pitch after Q"),
    ("afterturn_Q_backing_pct", "  % time backing after Q"),
    ("knee_L_abs_err_walking_median", "L knee |err| walking (deg)"), ("knee_R_abs_err_walking_median", "R knee |err| walking"),
    ("knee_L_err_rest_median", "L knee err at rest"), ("knee_R_err_rest_median", "R knee err at rest"),
    ("missed_pct", "missed control ticks %"), ("truth_path_m", "true path length (twin)"),
]


def table(results):
    width = max(len(r["run"]) for r in results)
    head = f"{'':34s}" + "".join(f"{r['run'][:22]:>24s}" for r in results)
    print(head)
    for key, label in ROWS:
        if any(key in r for r in results):
            print(f"{label:34s}" + "".join(f"{str(r.get(key, '-')):>24s}" for r in results))
    for r in results:
        if r.get("note"):
            print(f"{r['run']}: {r['note']}")


if __name__ == "__main__":
    args = sys.argv[1:]
    as_json = "--json" in args
    paths = [a for a in args if a != "--json"]
    results = [metrics(p) for p in paths]
    if as_json:
        print(json.dumps(results, indent=1))
    else:
        table(results)
