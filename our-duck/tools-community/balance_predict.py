"""Where the duck's weight sits front-to-back in the stand pose, for the two twin bodies, and the two tip-over angles
that follow (added 2026-12-12 per Dhruv). Tip test on the real duck: motors holding the stand pose, tilt the whole
duck forward on its toes until it balances, read the IMU nose-down angle; same backward on the heels.
forward angle = atan((toe - com_x) / com_z), backward angle = atan((com_x - heel) / com_z)."""
import argparse, math, sys
from pathlib import Path
import numpy as np, mujoco
sys.path.insert(0, str(Path.home() / "our-duck/twin"))
import twin_body as tb
ROBOT = Path.home() / "microduck-lab-gpu/microduck_rl-dhruv/src/mjlab_microduck/robot"
def args(com_x):
    return argparse.Namespace(scene=ROBOT / "microduck/scene_allcollisions.xml", bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=Path.home() / "our-duck/twin/config/body_masses_823g.json", port=0, kp=5.0, vin=7.8, vin_drop_gain=0.1,
        vin_min=7.0, lag=6, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0, gyro_noise=0.0, weak=[], friction=[],
        offset=[], com_shift_x=com_x, com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0, keyframe="HOME", hold=0, seed=0, status=None)
for name, cx in (("weight where the CAD puts it", 0.0), ("weight 1.5 cm back", -0.015), ("weight 3 cm back", -0.03)):
    w = tb.World(args(cx)); m, d = w.model, w.data
    w.set_torque(True)
    home = [tb.HOME_POSE[i] for i in range(len(tb.JOINT_NAMES))]
    for _ in range(100):                      # 2 s settle on the floor in the stand pose
        w.set_targets(home); w.step(4)
    mujoco.mj_forward(m, d)
    tot = m.body_mass.sum(); com = (m.body_mass[:, None] * d.xipos).sum(0) / tot
    quat = d.qpos[w.trunk + 3:w.trunk + 7]; R = np.zeros(9); mujoco.mju_quat2Mat(R, quat); R = R.reshape(3, 3)
    fwd = R[:, 0] / np.linalg.norm(R[:2, 0]) if abs(R[2, 0]) < 0.99 else np.array([1.0, 0, 0]); fwd[2] = 0; fwd /= np.linalg.norm(fwd)
    floor = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "floor")
    xs = []
    for i in range(d.ncon):
        c = d.contact[i]
        if floor in (c.geom1, c.geom2): xs.append(float(np.dot(c.pos, fwd)))
    # the foot outline: every geom of the two foot bodies, corners of its bounding box, those within 4 mm of the floor
    pts = []
    for g in range(m.ngeom):
        b = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[g])
        if b not in ("ankle_left", "ankle_right"): continue
        c0 = m.geom_aabb[g, :3]; h = m.geom_aabb[g, 3:]
        Rg = d.geom_xmat[g].reshape(3, 3); pg = d.geom_xpos[g]
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    p = pg + Rg @ (c0 + h * np.array([sx, sy, sz]))
                    if p[2] < 0.004: pts.append(float(np.dot(p, fwd)))
    cx_f = float(np.dot(com, fwd)); cz = float(com[2])
    heel, toe = (min(pts), max(pts)) if pts else (min(xs), max(xs))
    pitch_now = math.degrees(math.atan2(-R[2, 0], R[2, 2]))
    print(f"{name:30s} total {tot*1000:.0f} g | centre of mass {100*(cx_f-heel):4.1f} cm ahead of the heel edge (foot {100*(toe-heel):.1f} cm long), "
          f"{100*cz:.1f} cm high | balances on the TOES at {math.degrees(math.atan2(toe-cx_f, cz)):4.1f} deg nose-down, "
          f"on the HEELS at {math.degrees(math.atan2(cx_f-heel, cz)):4.1f} deg nose-up | contacts span {100*(min(xs)-heel):.1f}..{100*(max(xs)-heel):.1f} cm" if xs else name + " no contacts")
