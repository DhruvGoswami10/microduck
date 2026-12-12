"""Zach Garner's public headstand files (fold -> legs-together kick-up -> back roll) in Dhruv's duck's physics.
Added 2026-12-12 per Dhruv ("I want to do that 100%"): my own check, separate from Codex's.

Stand-alone 50 Hz loop like scoot_test.py / flamingo_test.py: twin_body.World (823 g masses, HD-1910 BAM servos at P5),
all-collisions scene, HOME stand. Stage rules are the project's own (tools/eval_checkpoint.py + routine_full.py at
ffc7148): pike = head + both feet down, nothing else, nose down, trunk 60-95 deg, held 0.3 s; headstand = inverted
within 35 deg on the head alone, knees <= 0.3 rad, hips within 0.2 rad of each other, held 2 s; standing = both feet
only, within 30 deg of upright, held 0.3 s. Only the first headstand of the routine (what he asked for), not the split.
NOT VALIDATED on the official duck's servo model (my twin has only the HD-1910 model): a fail here can be the duck's
body or my port. A pass in any variant shows the port works.
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
import onnxruntime as ort
import mujoco
sys.path.insert(0, str(Path.home() / "our-duck/twin"))
import twin_body as tb

HF = Path.home() / "our-duck/community/hf-headstand"
SCOOT = Path.home() / "our-duck/community/hf-scoot"
ROBOT = Path.home() / "microduck-lab-gpu/microduck_rl-dhruv/src/mjlab_microduck/robot"
HEAD = {"jaw_soft", "yaw_roll_motion", "neck_pitch"}; FEET = {"ankle_left", "ankle_right"}

def world_args(com_x, lag):
    return argparse.Namespace(scene=ROBOT / "microduck/scene_allcollisions.xml", bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=Path.home() / "our-duck/twin/config/body_masses_823g.json", port=0, kp=5.0, vin=7.8, vin_drop_gain=0.1,
        vin_min=7.0, lag=lag, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0, gyro_noise=0.0, weak=[], friction=[],
        offset=[], com_shift_x=com_x, com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0, keyframe="HOME", hold=0,
        seed=0, status=None)

def run(com_x, lag, filt, kp=5.0):
    cfg = json.load(open(SCOOT / "config.json"))
    names = cfg["joint_names"]; offs = np.array(cfg["joint_offset_rad"])
    idx = [list(tb.JOINT_NAMES).index(n) for n in names]
    pol = {}
    for k in ("stand", "fold", "legs-together", "backroll"):
        s = ort.InferenceSession(str(HF / k / "policy.onnx"), providers=["CPUExecutionProvider"])
        pol[k] = (s, s.get_inputs()[0].name)
    a = world_args(com_x, lag); a.kp = kp
    w = tb.World(a); m, d = w.model, w.data
    floor = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "floor")
    def touching():
        head = False; feet = set(); other = False
        for i in range(d.ncon):
            c = d.contact[i]
            if c.geom1 != floor and c.geom2 != floor: continue
            g = c.geom2 if c.geom1 == floor else c.geom1
            b = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[g])
            if b in HEAD: head = True
            elif b in FEET: feet.add(b)
            else: other = True
        return head, len(feet), other
    w.set_torque(True)
    legs = [j for j, n in enumerate(names) if not any(k in n for k in ("neck", "head"))]
    stages = [("settle0", "stand", "time", 1.0), ("fold", "fold", "pike", 0.3), ("kickup", "legs-together", "headstand", 2.0),
              ("roll", "backroll", "standing", 0.3), ("settle", "stand", "standing", 1.0)]
    st = 0; held = 0.0; t_reach = {}; last = np.zeros(14); prev = None; inv_time = 0.0; best_inv = -1.0; end = "?"
    for k in range(int(16.0 * 50)):
        t = k / 50.0
        s = w.sensors()
        g = s["imu"]["gravity"]; inv = g[2]; nose = -g[0]; pitch = math.degrees(math.atan2(g[0], -g[2]))
        q = np.array(s["positions"])[idx]
        head, feet, other = touching()
        knees = max(abs(q[3]), abs(q[12])) <= 0.3; together = abs(q[2] + q[11]) <= 0.2
        inverted = inv > math.cos(math.radians(35.0))
        cond = {"time": True,
                "pike": head and feet == 2 and not other and nose < -0.3 and 60 <= pitch <= 95,
                "headstand": inverted and head and feet == 0 and not other and knees and together,
                "standing": feet == 2 and not head and not other and inv < -math.cos(math.radians(30.0))}
        if inverted and head and feet == 0 and not other: inv_time += 0.02
        best_inv = max(best_inv, inv)
        if st < len(stages):
            name, pk, goal, need = stages[st]
            if cond[goal]:
                held += 0.02
                if held >= need:
                    t_reach[name] = t; st += 1; held = 0.0
            else:
                held = 0.0
        pk = stages[min(st, len(stages) - 1)][1]
        sess, inp = pol[pk]
        obs = np.concatenate([s["imu"]["gyro"], g, q - offs, np.array(s["velocities"])[idx], last, np.zeros(3), np.zeros(4), np.zeros(6)]).astype(np.float32)[None]
        last = sess.run(None, {inp: obs})[0][0].astype(float)
        want = offs + last
        if filt and prev is not None:
            al = np.full(14, 0.5); al[legs] = 0.7
            want = al * want + (1 - al) * prev
        prev = want.copy()
        tgt = [0.0] * len(tb.JOINT_NAMES)
        for j, i in enumerate(idx): tgt[i] = float(want[j])
        w.set_targets(tgt); w.step(4)
    head, feet, other = touching(); g = w.sensors()["imu"]["gravity"]
    if feet == 2 and not head and not other and g[2] < -math.cos(math.radians(30)): end = "standing"
    elif g[2] > math.cos(math.radians(35)) and head and feet == 0: end = "still on its head"
    elif -g[0] > 0.3 and head: end = "fell backward (head down, nose up)"
    elif head and feet: end = "stuck: head and feet down"
    else: end = f"on the floor (head {head}, feet {feet}, other {other}, upright {-g[2]:+.2f})"
    return st, t_reach, inv_time, best_inv, end

print("stages: stand 1 s -> fold to the head -> kick up + hold 2 s -> roll back -> stand\n")
for body, com in (("model body", 0.0), ("weight 3 cm back", -0.03)):
    for filt in (False, True):
        for lag in (4, 5, 6, 8):
            st, tr, inv_t, best, end = run(com, lag, filt)
            print(f"{body:17s} | filter {'0.7' if filt else 'off'} | lag {lag*5:2d} ms | "
                  f"head down {('at %.1f s' % tr['fold']) if 'fold' in tr else 'NO':9s} | "
                  f"headstand held 2 s {('YES at %.1f s' % tr['kickup']) if 'kickup' in tr else 'NO ':12s} "
                  f"(upside down on the head alone {inv_t:4.1f} s in total) | "
                  f"back up {('at %.1f s' % tr['roll']) if 'roll' in tr else 'NO':9s} | ends: {end}", flush=True)
print("\nstiffer servos (P 16 instead of 5), same runs:")
for body, com in (("model body", 0.0), ("weight 3 cm back", -0.03)):
    for lag in (4, 6):
        st, tr, inv_t, best, end = run(com, lag, False, kp=16.0)
        print(f"{body:17s} | P16 | lag {lag*5:2d} ms | head down {('at %.1f s' % tr['fold']) if 'fold' in tr else 'NO':9s} | "
              f"headstand held 2 s {('YES at %.1f s' % tr['kickup']) if 'kickup' in tr else 'NO ':12s} (on the head alone {inv_t:4.1f} s) | "
              f"back up {('at %.1f s' % tr['roll']) if 'roll' in tr else 'NO':9s} | ends: {end}", flush=True)
