"""Record what the twin duck does, frame by frame (joint + body positions at 50 Hz), for the proof videos.
Added 2026-12-12 per Dhruv ("I want the actual video"). Same loops as headstand_test.py / flamingo_test.py /
scoot_test.py; rendering happens on the Mac from these files (render_proof.py)."""
import argparse, json, math, sys
from pathlib import Path
import numpy as np, onnxruntime as ort, mujoco
sys.path.insert(0, str(Path.home() / "our-duck/twin"))
import twin_body as tb
C = Path.home() / "our-duck/community"; OUT = Path.home() / "our-duck/proof"; OUT.mkdir(exist_ok=True)
ROBOT = Path.home() / "microduck-lab-gpu/microduck_rl-dhruv/src/mjlab_microduck/robot"
HEAD = {"jaw_soft", "yaw_roll_motion", "neck_pitch"}; FEET = {"ankle_left", "ankle_right"}
cfg = json.load(open(C / "hf-scoot/config.json")); names = cfg["joint_names"]; offs = np.array(cfg["joint_offset_rad"])
idx = [list(tb.JOINT_NAMES).index(n) for n in names]
legs = [j for j, n in enumerate(names) if not any(k in n for k in ("neck", "head"))]
def world(com_x, lag, key="HOME"):
    return tb.World(argparse.Namespace(scene=ROBOT / "microduck/scene_allcollisions.xml", bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=Path.home() / "our-duck/twin/config/body_masses_823g.json", port=0, kp=5.0, vin=7.8, vin_drop_gain=0.1,
        vin_min=7.0, lag=lag, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0, gyro_noise=0.0, weak=[], friction=[],
        offset=[], com_shift_x=com_x, com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0, keyframe=key, hold=0, seed=0, status=None))
def sess(p):
    s = ort.InferenceSession(str(p), providers=["CPUExecutionProvider"]); return s, s.get_inputs()[0].name
def act(w, pol, last, cmd, prev, filt=True):
    s = w.sensors()
    obs = np.concatenate([s["imu"]["gyro"], s["imu"]["gravity"], np.array(s["positions"])[idx] - offs, np.array(s["velocities"])[idx],
                          last, cmd, np.zeros(4), np.zeros(6)]).astype(np.float32)[None]
    last = pol[0].run(None, {pol[1]: obs})[0][0].astype(float)
    want = offs + last
    if filt and prev is not None:
        al = np.full(14, 0.5); al[legs] = 0.7; want = al * want + (1 - al) * prev
    tgt = [0.0] * len(tb.JOINT_NAMES)
    for j, i in enumerate(idx): tgt[i] = float(want[j])
    w.set_targets(tgt); w.step(4)
    return last, want.copy(), s
def save(name, q, labels, note):
    np.savez_compressed(OUT / f"{name}.npz", qpos=np.array(q), labels=np.array(labels), note=note)
    print(f"{name}: {len(q)} frames, {note}", flush=True)

def headstand(name, com_x, lag=6):
    pol = {k: sess(C / "hf-headstand" / k / "policy.onnx") for k in ("stand", "fold", "legs-together", "backroll")}
    w = world(com_x, lag); m, d = w.model, w.data; floor = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "floor")
    def touching():
        head = False; feet = set(); other = False
        for i in range(d.ncon):
            c = d.contact[i]
            if floor not in (c.geom1, c.geom2): continue
            b = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[c.geom2 if c.geom1 == floor else c.geom1])
            if b in HEAD: head = True
            elif b in FEET: feet.add(b)
            else: other = True
        return head, len(feet), other
    w.set_torque(True)
    stages = [("stand", "stand", "time", 1.0), ("fold to the head", "fold", "pike", 0.3), ("kick up and hold", "legs-together", "headstand", 2.0),
              ("roll back", "backroll", "standing", 0.3), ("stand", "stand", "time", 99.0)]
    st = 0; held = 0.0; last = np.zeros(14); prev = None; q = []; labels = []; reached = []
    for k in range(int(10.0 * 50)):
        s = w.sensors(); g = s["imu"]["gravity"]; inv = g[2]; nose = -g[0]; pitch = math.degrees(math.atan2(g[0], -g[2]))
        qq = np.array(s["positions"])[idx]; head, feet, other = touching()
        cond = {"time": True, "pike": head and feet == 2 and not other and nose < -0.3 and 60 <= pitch <= 95,
                "headstand": inv > math.cos(math.radians(35)) and head and feet == 0 and not other and max(abs(qq[3]), abs(qq[12])) <= 0.3 and abs(qq[2] + qq[11]) <= 0.2,
                "standing": feet == 2 and not head and not other and inv < -math.cos(math.radians(30))}
        if cond[stages[st][2]]:
            held += 0.02
            if held >= stages[st][3] and st < len(stages) - 1: reached.append(stages[st][0]); st += 1; held = 0.0
        else: held = 0.0
        last, prev, _ = act(w, pol[stages[st][1]], last, np.zeros(3), prev)
        q.append(d.qpos.copy()); labels.append(stages[st][0])
    save(name, q, labels, f"headstand, trunk weight shift {com_x*100:+.1f} cm, lag {lag*5} ms, filter 0.7, stages passed: {reached}")

def flamingo(name, com_x, side, lag=6):
    pol = sess(C / "hf-flamingo/flamingo-cycle.onnx"); w = world(com_x, lag); d = w.data; w.set_torque(True)
    last = np.zeros(14); prev = None; q = []; labels = []
    for k in range(int(12.0 * 50)):
        t = k / 50.0; cmd = np.array([0.0, float(side) if t >= 1.5 else 0.0, 0.0]); lab = "stand"
        if 2.0 <= t < 8.0: cmd[0] = 1.0; lab = "one foot"
        last, prev, _ = act(w, pol, last, cmd, prev); q.append(d.qpos.copy()); labels.append(lab)
    save(name, q, labels, f"one-leg, {'right' if side > 0 else 'left'} foot down, trunk weight shift {com_x*100:+.1f} cm, lag {lag*5} ms, filter 0.7")

def scoot(name, com_x, lag=6):
    pol = sess(C / "hf-scoot/policy.onnx"); w = world(com_x, lag, key="SIT"); d = w.data; w.set_torque(True)
    last = np.zeros(14); prev = None; q = []; labels = []; yaw0 = None
    for k in range(int(10.0 * 50)):
        t = k / 50.0; s = w.sensors(); qw, qx, qy, qz = s["imu"]["quat"]
        yaw = math.degrees(math.atan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz)))
        if yaw0 is None: yaw0 = yaw
        cmd = np.zeros(3); lab = "sit"
        if 2.0 <= t < 8.0:
            err = (yaw0 - yaw + 180) % 360 - 180; cmd = np.array([-0.05, 0.0, float(np.clip(0.03 * err, -0.3, 0.3))]); lab = "scoot back"
        last, prev, _ = act(w, pol, last, cmd, prev, filt=False); q.append(d.qpos.copy()); labels.append(lab)
    save(name, q, labels, f"scoot, trunk weight shift {com_x*100:+.1f} cm, lag {lag*5} ms")

headstand("headstand-cad-weight", 0.0)
headstand("headstand-weight-3cm-back", -0.03)
flamingo("oneleg-right-foot-cad-weight", 0.0, +1)
flamingo("oneleg-left-foot-cad-weight", 0.0, -1)
scoot("scoot-cad-weight", 0.0)
