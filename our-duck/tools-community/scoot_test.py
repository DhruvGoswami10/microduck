"""Hannes's seated scoot in his duck's physics (added 2026-12-08 per Dhruv: "I want duck to do this").

Uses our twin physics (twin_body.World: his 823 g masses, HD-1910 BAM servos at P5, 30 ms lag) on the
all-collisions scene (the seat touches the floor), started in its SIT keyframe. No robotd: a 50 Hz loop builds the
scoot's 61-D observation (its config.json layout) and applies offset + action. Phases: 2 s still, 6 s backing
(vx -0.05 m/s, heading held with wz = 0.03 rad/s per degree, as the MicroDock does), 2 s still.
Prints how far it backed, whether it stayed seated (trunk z < 0.095 m) and upright, per variant.
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
import onnxruntime as ort
sys.path.insert(0, str(Path.home() / "our-duck/twin"))
import twin_body as tb

HF = Path.home() / "our-duck/community/hf-scoot"
ROBOT = Path.home() / "microduck-lab-gpu/microduck_rl-dhruv/src/mjlab_microduck/robot"

def world_args(com_x):
    return argparse.Namespace(scene=ROBOT / "microduck/scene_allcollisions.xml", bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=Path.home() / "our-duck/twin/config/body_masses_823g.json", port=0, kp=5.0, vin=7.8, vin_drop_gain=0.1,
        vin_min=7.0, lag=6, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0, gyro_noise=0.0, weak=[], friction=[],
        offset=[], com_shift_x=com_x, com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0, keyframe="SIT", hold=0,
        seed=0, status=None)

def rpy(q):
    w, x, y, z = q
    roll = math.degrees(math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x)))))
    yaw = math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
    return roll, pitch, yaw

def run(name, com_x, vx=-0.05):
    cfg = json.load(open(HF / "config.json"))
    names = cfg["joint_names"]; offs = np.array(cfg["joint_offset_rad"])
    idx = [list(tb.JOINT_NAMES).index(n) for n in names]   # wire order has a 15th joint (mouth)
    sess = ort.InferenceSession(str(HF / "policy.onnx"), providers=["CPUExecutionProvider"])
    w = World = tb.World(world_args(com_x))
    w.set_torque(True)
    last = np.zeros(14); yaw0 = None; log = []
    for k in range(int(10.0 * 50)):
        t = k / 50.0
        s = w.sensors()
        roll, pitch, yaw = rpy(s["imu"]["quat"])
        if yaw0 is None: yaw0 = yaw
        cmd = [0.0, 0.0, 0.0]
        if 2.0 <= t < 8.0:
            err = (yaw0 - yaw + 180) % 360 - 180
            cmd = [vx, 0.0, float(np.clip(0.03 * err, -0.3, 0.3))]
        obs = np.concatenate([s["imu"]["gyro"], s["imu"]["gravity"], np.array(s["positions"])[idx] - offs,
                              np.array(s["velocities"])[idx], last, cmd, np.zeros(4), np.zeros(6)]).astype(np.float32)[None]
        act = sess.run(None, {cfg["input_name"]: obs})[0][0]
        last = act.astype(float)
        tgt = [0.0] * len(tb.JOINT_NAMES)
        for j, i in enumerate(idx): tgt[i] = float(offs[j] + cfg["action_scale"] * last[j])
        w.set_targets(tgt)
        w.step(4)
        log.append((t, *s["trunk"], roll, pitch, yaw))
    a = np.array(log)
    def at(t): return a[np.argmin(abs(a[:, 0] - t))]
    p0, p1 = at(2.0), at(8.0)
    back_cm = -100 * ((p1[1] - p0[1]) * math.cos(math.radians(p0[6])) + (p1[2] - p0[2]) * math.sin(math.radians(p0[6])))
    seg = a[(a[:, 0] >= 2.0) & (a[:, 0] < 8.0)]
    print(f"{name:28s} backed {back_cm:5.1f} cm in 6 s (asked 30) | trunk z {seg[:,3].min():.3f}-{seg[:,3].max():.3f} m "
          f"(seated if < 0.095) | pitch {seg[:,5].min():+.1f}..{seg[:,5].max():+.1f} | roll {seg[:,4].min():+.1f}..{seg[:,4].max():+.1f} "
          f"| heading {((p1[6]-p0[6]+180)%360-180):+.1f} deg | after stop moved {100*math.hypot(at(10)[1]-p1[1], at(10)[2]-p1[2]):.1f} cm"
          f"{'  FELL' if (abs(a[:,4]).max() > 45 or abs(a[:,5]).max() > 45) else ''}", flush=True)

print("JOINT_NAMES", tb.JOINT_NAMES[:3], "...", "TIMESTEP", tb.TIMESTEP)
run("M (model COM)", 0.0)
run("A (COM 3 cm back)", -0.03)
run("M, slower (vx -0.03)", 0.0, vx=-0.03)
