"""Twin in plain Stand (fixed stand pose, no walk running) for a range of front-to-back weight shifts: how the joints
sag and how the body leans. Compared with the real duck's standing periods (real_hold.py) to pin where the weight sits.
Added 2026-12-12 per Dhruv ("do you have the full measurement of the duck?")."""
import argparse, math, sys
from pathlib import Path
import numpy as np, mujoco
sys.path.insert(0, str(Path.home() / "our-duck/twin"))
import twin_body as tb
ROBOT = Path.home() / "microduck-lab-gpu/microduck_rl-dhruv/src/mjlab_microduck/robot"
def args(com_x, com_z=0.0):
    return argparse.Namespace(scene=ROBOT / "microduck/scene_allcollisions.xml", bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=Path.home() / "our-duck/twin/config/body_masses_823g.json", port=0, kp=5.0, vin=7.8, vin_drop_gain=0.1,
        vin_min=7.0, lag=6, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0, gyro_noise=0.0, weak=[], friction=[],
        offset=[], com_shift_x=com_x, com_shift_z=com_z, imu_pitch_bias=0.0, imu_roll_bias=0.0, keyframe="HOME", hold=0, seed=0, status=None)
N = list(tb.JOINT_NAMES); print("joint order:", N)
def idx(part): return [i for i, n in enumerate(N) if part in n]
D = math.degrees
print(f"{'trunk weight shift':>20s} {'stays up':>9s} {'lean':>7s} | {'Lhip_pitch':>10s} {'Lknee':>7s} {'Lankle':>7s} {'Rhip_pitch':>10s} {'Rknee':>7s} {'Rankle':>7s}")
for cx in (0.02, 0.01, 0.0, -0.005, -0.01, -0.015, -0.02, -0.025, -0.03):
    w = tb.World(args(cx)); m, d = w.model, w.data
    w.set_torque(True)
    home = [tb.HOME_POSE[i] for i in range(len(N))]
    fell = None
    for k in range(400):                      # 8 s
        w.set_targets(home); w.step(4)
        g = w.sensors()["imu"]["gravity"]
        if fell is None and g[2] > -0.7: fell = k / 50.0
    s = w.sensors(); g = s["imu"]["gravity"]
    err = [D(s["positions"][i] - home[i]) for i in range(len(N))]
    pick = lambda name: err[N.index(name)] if name in N else float("nan")
    nm = {n.lower(): n for n in N}
    def find(side, part):
        for n in N:
            l = n.lower()
            if part in l and (("left" in l) if side == "L" else ("right" in l)): return err[N.index(n)]
        return float("nan")
    print(f"{cx*100:+18.1f} cm {('yes' if fell is None else 'NO, %.1f s' % fell):>9s} {D(math.atan2(g[0], -g[2])):+7.1f} | "
          f"{find('L','hip_pitch'):+10.2f} {find('L','knee'):+7.2f} {find('L','ankle'):+7.2f} {find('R','hip_pitch'):+10.2f} {find('R','knee'):+7.2f} {find('R','ankle'):+7.2f}", flush=True)
