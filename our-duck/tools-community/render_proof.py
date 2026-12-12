"""Turn a twin run (proof_traj.py .npz) or a stretch of a REAL duck recording (record.sh .jsonl) into a video.
Added 2026-12-12 per Dhruv: "I want the actual video, evidence, proof".
  twin : render_proof.py twin  RUN.npz OUT.mp4
  real : render_proof.py real  RECORDING.jsonl OUT.mp4 --from 60 --to 75     (seconds from the start of the recording)
The real mode is a replay: the duck's own joint angles, body tilt and its own position estimate, drawn on the model.
It is not camera footage. Run with the Mac simulator python (06 Training/mac-sim/.venv)."""
import argparse, json, math, subprocess, sys
from pathlib import Path
import numpy as np, mujoco
LAB = Path(__file__).resolve().parents[2]
SCENE = LAB / "02 Repositories/microduck_rl-dhruv/src/mjlab_microduck/robot/microduck/scene_allcollisions.xml"
WIRE = ['left_hip_yaw', 'left_hip_roll', 'left_hip_pitch', 'left_knee', 'left_ankle', 'neck_pitch', 'head_pitch', 'head_yaw',
        'head_roll', 'mouth', 'right_hip_yaw', 'right_hip_roll', 'right_hip_pitch', 'right_knee', 'right_ankle']
p = argparse.ArgumentParser(); p.add_argument("mode", choices=["twin", "real"]); p.add_argument("src"); p.add_argument("out")
p.add_argument("--from", dest="t0", type=float, default=0.0); p.add_argument("--to", dest="t1", type=float, default=1e9)
p.add_argument("--fixed", action="store_true", help="camera stays put (shows how far the duck travels)"); p.add_argument("--azimuth", type=float, default=115.0); p.add_argument("--distance", type=float, default=0.62)
a = p.parse_args()
m = mujoco.MjModel.from_xml_path(str(SCENE)); d = mujoco.MjData(m)
tj = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, "trunk_base_freejoint"); tq = int(m.jnt_qposadr[tj])
frames = []; fps = 50
if a.mode == "twin":
    z = np.load(a.src, allow_pickle=True); Q = z["qpos"]
    if Q.shape[1] != m.nq: sys.exit(f"the run has {Q.shape[1]} values per frame, this model wants {m.nq}")
    frames = [q for q in Q]
else:
    adr = {}
    for n in WIRE:
        j = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)
        if j >= 0: adr[n] = int(m.jnt_qposadr[j])
    t_first = None; times = []
    for line in open(a.src):
        if '"robot.state"' not in line: continue
        s = json.loads(line)["params"]
        if t_first is None: t_first = s["t"]
        t = s["t"] - t_first
        if t < a.t0: continue
        if t > a.t1: break
        q = np.zeros(m.nq); q[tq:tq + 3] = s["odom"]["position"]; q[tq + 3:tq + 7] = s["imu"]["quat"]
        # the duck's position estimate carries its heading; the IMU quaternion carries tilt + its own heading.
        yaw = s["odom"]["yaw"]; w, x, y, zq = s["imu"]["quat"]
        yaw_imu = math.atan2(2 * (w * zq + x * y), 1 - 2 * (y * y + zq * zq)); dy = (yaw - yaw_imu) / 2
        cz, sz = math.cos(dy), math.sin(dy)      # rotate the IMU attitude about the vertical so both headings agree
        q[tq + 3:tq + 7] = [cz * w - sz * zq, cz * x - sz * y, cz * y + sz * x, cz * zq + sz * w]
        for i, n in enumerate(WIRE):
            if n in adr: q[adr[n]] = s["joints"][i]
        frames.append(q); times.append(t)
    if len(times) > 1: fps = max(1, round((len(times) - 1) / (times[-1] - times[0])))
W, H = 640, 480
r = mujoco.Renderer(m, H, W); cam = mujoco.MjvCamera(); cam.type = mujoco.mjtCamera.mjCAMERA_FREE
cam.distance = a.distance; cam.azimuth = a.azimuth; cam.elevation = -14
ff = subprocess.Popen(["/opt/homebrew/bin/ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                       "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
look = None
if a.fixed:
    xy = np.array([[q[tq], q[tq + 1]] for q in frames]); look = np.array([xy[:, 0].mean(), xy[:, 1].mean(), 0.09])
for q in frames:
    d.qpos[:] = q; mujoco.mj_forward(m, d)
    target = np.array([q[tq], q[tq + 1], 0.09])
    if not a.fixed: look = target if look is None else 0.9 * look + 0.1 * target      # the camera follows smoothly
    cam.lookat[:] = look
    r.update_scene(d, cam); ff.stdin.write(r.render().tobytes())
ff.stdin.close(); ff.wait()
print(f"{a.out}: {len(frames)} frames at {fps} per second = {len(frames)/fps:.1f} s")
