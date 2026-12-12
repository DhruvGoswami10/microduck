"""Remi Fabre's one-leg policy (flamingo-cycle) in Dhruv's duck's physics (added 2026-12-12 per Dhruv:
he wants the one-leg pose on the real duck; this is the check before it loads the plastic hip horns).

Same stand-alone 50 Hz loop as scoot_test.py: twin_body.World (823 g masses, HD-1910 BAM servos at P5, 30 ms lag),
all-collisions scene, HOME stand. Timeline: 2 s stand, 6 s one foot (twist = [1, side, 0]), 4 s back on two feet.
side +1 = right foot down / left leg lifted, -1 = left foot down / right leg lifted (the author's manifest).
Prints, per variant: how long the lifted foot stayed up, the lean, and whether it fell.
The 0.7 legs / 0.5 head target filter is MY approximation of the duck's global filter (new = a*target + (1-a)*old).
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
import onnxruntime as ort
import mujoco
sys.path.insert(0, str(Path.home() / "our-duck/twin"))
import twin_body as tb

HF = Path.home() / "our-duck/community/hf-flamingo"
SCOOT = Path.home() / "our-duck/community/hf-scoot"      # same Pollen contract: joint order + HOME offsets
ROBOT = Path.home() / "microduck-lab-gpu/microduck_rl-dhruv/src/mjlab_microduck/robot"

def world_args(com_x, seed, lag):
    return argparse.Namespace(scene=ROBOT / "microduck/scene_allcollisions.xml", bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=Path.home() / "our-duck/twin/config/body_masses_823g.json", port=0, kp=5.0, vin=7.8, vin_drop_gain=0.1,
        vin_min=7.0, lag=lag, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0, gyro_noise=0.0, weak=[], friction=[],
        offset=[], com_shift_x=com_x, com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0, keyframe="HOME", hold=0,
        seed=seed, status=None)

def rpy(q):
    w, x, y, z = q
    roll = math.degrees(math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x)))))
    return roll, pitch

def run(com_x, side, filt, lag, seed=0):
    cfg = json.load(open(SCOOT / "config.json"))
    names = cfg["joint_names"]; offs = np.array(cfg["joint_offset_rad"])
    idx = [list(tb.JOINT_NAMES).index(n) for n in names]
    sess = ort.InferenceSession(str(HF / "flamingo-cycle.onnx"), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0].name
    w = tb.World(world_args(com_x, seed, lag))
    m, d = w.model, w.data
    foot = {s: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, n) for s, n in (("L", "ankle_left"), ("R", "ankle_right"))}
    w.set_torque(True)
    last = np.zeros(14); prev_tgt = None; log = []
    legs = [j for j, n in enumerate(names) if not any(k in n for k in ("neck", "head"))]
    z0 = None
    for k in range(int(12.0 * 50)):
        t = k / 50.0
        s = w.sensors()
        roll, pitch = rpy(s["imu"]["quat"])
        cmd = [0.0, 0.0, 0.0]
        if t >= 1.5: cmd = [0.0, float(side), 0.0]
        if 2.0 <= t < 8.0: cmd = [1.0, float(side), 0.0]
        obs = np.concatenate([s["imu"]["gyro"], s["imu"]["gravity"], np.array(s["positions"])[idx] - offs,
                              np.array(s["velocities"])[idx], last, cmd, np.zeros(4), np.zeros(6)]).astype(np.float32)[None]
        act = sess.run(None, {inp: obs})[0][0]
        last = act.astype(float)
        want = offs + last
        if filt and prev_tgt is not None:
            a = np.full(14, 0.5); a[legs] = 0.7
            want = a * want + (1 - a) * prev_tgt
        prev_tgt = want.copy()
        tgt = [0.0] * len(tb.JOINT_NAMES)
        for j, i in enumerate(idx): tgt[i] = float(want[j])
        w.set_targets(tgt)
        w.step(4)
        zl, zr = float(d.xpos[foot["L"]][2]), float(d.xpos[foot["R"]][2])
        if z0 is None: z0 = (zl, zr)
        log.append((t, s["trunk"][2], roll, pitch, zl - z0[0], zr - z0[1]))
    a = np.array(log)
    lifted = 4 if side > 0 else 5          # +1 = left leg lifted
    hold = a[(a[:, 0] >= 3.5) & (a[:, 0] < 8.0)]
    up = float((hold[:, lifted] > 0.010).mean())
    end = a[a[:, 0] >= 11.0]
    fell = bool((abs(a[:, 2]).max() > 45) or (abs(a[:, 3]).max() > 45) or (a[:, 1].min() < 0.07))
    settled = bool((abs(end[:, 2]).max() < 12) and (abs(end[:, 3]).max() < 12) and (abs(end[:, 4]).max() < 0.008) and (abs(end[:, 5]).max() < 0.008))
    when = ""
    if fell:
        bad = a[(abs(a[:, 2]) > 45) | (abs(a[:, 3]) > 45) | (a[:, 1] < 0.07)]
        when = f" at {bad[0,0]:.1f} s (roll {bad[0,2]:+.0f}, pitch {bad[0,3]:+.0f})"
    return dict(up=up, lift_cm=100 * float(np.median(hold[:, lifted])), roll=(float(hold[:, 2].min()), float(hold[:, 2].max())),
                pitch=(float(hold[:, 3].min()), float(hold[:, 3].max())), fell=fell, when=when, settled=settled, lag=w.lag)

print("HOME offsets used (policy joint order):", [round(float(v), 4) for v in json.load(open(SCOOT / "config.json"))["joint_offset_rad"]])
print("side +1 = RIGHT foot down, left leg lifted; -1 = LEFT foot down, right leg lifted\n")
for body, com in (("model body", 0.0), ("weight 3 cm back", -0.03)):
    for side in (+1, -1):
        for filt in (False, True):
            for lag in (4, 6, 8):          # x5 ms = 20, 30, 40 ms
                r = run(com, side, filt, lag)
                print(f"{body:17s} | {'RIGHT' if side>0 else 'LEFT '} foot down | filter {'0.7' if filt else 'off'} | lag {lag*5:2d} ms | "
                      f"foot up {100*r['up']:3.0f}% of the hold, {r['lift_cm']:4.1f} cm | roll {r['roll'][0]:+5.1f}..{r['roll'][1]:+5.1f} "
                      f"pitch {r['pitch'][0]:+5.1f}..{r['pitch'][1]:+5.1f} | "
                      f"{'FELL' + r['when'] if r['fell'] else ('back on two feet' if r['settled'] else 'not settled at the end')}", flush=True)
