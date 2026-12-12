"""Compare the pinned Scoot with local MuJoCo physics and the HD-1910 twin."""
from argparse import ArgumentParser, Namespace
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import mujoco
import numpy as np
import onnxruntime as ort

HERE = Path(__file__).resolve().parent
OUR_DUCK = HERE.parents[1]
REPOSITORIES = OUR_DUCK.parent / "02 Repositories"
ROBOT = REPOSITORIES / "microduck_rl-dhruv/src/mjlab_microduck/robot"
SITSTAND = (
    REPOSITORIES
    / "Microduck-kissqy/microduck-hd1910/firmware/policies/sitstand/policy.onnx"
)
SCOOT_SHA256 = "068569fb2a3972fef41138c8060c04a00df912476433af7c973403079d25890d"
SITSTAND_SHA256 = "1c94934c6421ec72ed48079cea74966868a7a59f7d732e0207d0f7bdaeed3c50"
MAX_SEATED_HEIGHT = 0.095
FALL_TILT_DEG = 45.0
RATE_HZ = 50

sys.path.insert(0, str(OUR_DUCK / "twin"))
from twin_body import CONTROL_PERIOD, HOME_POSE, JOINT_NAMES, TIMESTEP, World


def open_policy(path, expected_hash):
    fingerprint = sha256(path.read_bytes()).hexdigest()
    if fingerprint != expected_hash:
        raise ValueError(f"Unexpected SHA-256 for {path}: {fingerprint}")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    policy = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
    (observation,), (action,) = policy.get_inputs(), policy.get_outputs()
    if (observation.name, observation.shape, observation.type) != ("obs", [1, 61], "tensor(float)"):
        raise ValueError(f"Unexpected observation signature for {path}: {observation}")
    if (action.name, action.shape, action.type) != ("actions", [1, 14], "tensor(float)"):
        raise ValueError(f"Unexpected action signature for {path}: {action}")
    return policy


def make_world(com_x, target_clamp):
    return World(Namespace(
        scene=ROBOT / "microduck/scene_allcollisions.xml",
        bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=OUR_DUCK / "twin/config/body_masses_823g.json",
        kp=5.0, vin=7.8, vin_drop_gain=0.1, vin_min=7.0,
        lag=6, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0,
        gyro_noise=0.0, weak=[], friction=[], offset=[], com_shift_x=com_x,
        com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0,
        keyframe="SIT", hold=0, seed=0, clamp_targets=target_clamp,
    ))


def angles_deg(quaternion):
    w, x, y, z = quaternion
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x))))
    yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return np.degrees([roll, pitch, yaw])


def wrap_deg(value):
    return (value + 180) % 360 - 180


def simulate(scoot, indices, offsets, *, com_x=0.0, travel_s=6.0, heading=True,
             sitstand=None, filters=(1.0, 1.0), seat_scale=1.0, skill_scale=1.0,
             target_clamp=False, capture=None):
    world = make_world(com_x, target_clamp)
    world.set_torque(True)
    previous_action = np.zeros(14)
    previous_targets = None
    filter_weights = np.full(14, filters[1])
    filter_weights[5:9] = filters[0]
    begin = 2 * RATE_HZ
    stop = begin + round(travel_s * RATE_HZ)
    handback = stop + round(1.2 * RATE_HZ)
    total = handback + 2 * RATE_HZ if sitstand is not None else stop + 2 * RATE_HZ
    record = []
    clamp_counts = []
    for step in range(total + 1):
        sample = world.sensors()
        attitude = angles_deg(sample["imu"]["quat"])
        if capture is not None and step % 2 == 0:
            capture.append(world.data.qpos.copy())
        record.append([*sample["trunk"], *attitude])
        clamp_counts.append(world.clamps_total)
        if step == total:
            break
        moving = begin <= step < stop
        seated_policy = sitstand is not None and (step < begin or step >= handback)
        pose_command = [1.0, 0.0, 0.0] if seated_policy else [0.0, 0.0, 0.0]
        if moving:
            yaw_error = wrap_deg(record[0][5] - attitude[2])
            yaw_rate = max(-0.3, min(0.3, 0.03 * yaw_error)) if heading else 0.0
            pose_command = [-0.05, 0.0, yaw_rate]
        observation = np.concatenate([
            sample["imu"]["gyro"], sample["imu"]["gravity"],
            np.array(sample["positions"])[indices] - offsets,
            np.array(sample["velocities"])[indices], previous_action,
            pose_command, np.zeros(10),
        ]).astype(np.float32)[None]
        policy = sitstand if seated_policy else scoot
        previous_action = policy.run(["actions"], {"obs": observation})[0][0]
        if not np.isfinite(previous_action).all():
            raise RuntimeError(f"Non-finite policy output at step {step}")
        targets = offsets + (seat_scale if seated_policy else skill_scale) * previous_action
        if previous_targets is not None:
            targets = filter_weights * targets + (1 - filter_weights) * previous_targets
        previous_targets = targets
        wire_targets = np.zeros(len(JOINT_NAMES))
        wire_targets[indices] = targets
        world.set_targets(wire_targets.tolist())
        world.step(round(CONTROL_PERIOD / TIMESTEP))

    trace = np.array(record)
    start, end = trace[begin], trace[stop]
    heading0 = math.radians(start[5])
    forward = np.array([math.cos(heading0), math.sin(heading0)])
    left = np.array([-forward[1], forward[0]])
    travel_cm = (end[:2] - start[:2]) * 100
    zero_end = trace[handback] if sitstand is not None else trace[-1]
    active = trace[begin:stop + 1]
    return {
        "back_cm": -float(travel_cm @ forward),
        "left_cm": float(travel_cm @ left),
        "heading_deg": wrap_deg(end[5] - start[5]),
        "z_min": float(active[:, 2].min()),
        "z_max": float(active[:, 2].max()),
        "roll_deg": float(abs(active[:, 3]).max()),
        "pitch_deg": float(abs(active[:, 4]).max()),
        "zero_cm": float(np.linalg.norm(zero_end[:2] - end[:2]) * 100),
        "handback_cm": float(np.linalg.norm(trace[-1, :2] - zero_end[:2]) * 100),
        "clamped_targets": world.clamps_total,
        "clamped_travel": clamp_counts[stop] - clamp_counts[begin],
        "seated_at_entry": start[2] < MAX_SEATED_HEIGHT,
        "seated_through_end": trace[begin:, 2].max() < MAX_SEATED_HEIGHT,
        "fall_proxy": abs(trace[:, 3:5]).max() > FALL_TILT_DEG,
    }


def render_preview(poses, output):
    world = make_world(com_x=0.0, target_clamp=True)
    model, data = world.model, world.data
    width, height, fps = 960, 540, RATE_HZ // 2
    model.vis.global_.offwidth = width
    model.vis.global_.offheight = height
    camera = mujoco.MjvCamera()
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.lookat[:] = (poses[0][:3] + poses[-1][:3]) / 2
    camera.distance = 0.66
    camera.azimuth = 125
    camera.elevation = -14
    with tempfile.TemporaryDirectory(prefix=".scoot-preview-", dir=output.parent) as folder:
        video = Path(folder) / output.name
        with subprocess.Popen([
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
            "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video),
        ], stdin=subprocess.PIPE) as encoder:
            with mujoco.Renderer(model, height=height, width=width) as renderer:
                for pose in poses:
                    data.qpos[:] = pose
                    mujoco.mj_forward(model, data)
                    renderer.update_scene(data, camera=camera)
                    encoder.stdin.write(renderer.render().tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("ffmpeg could not encode the Scoot preview")
        video.replace(output)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, help="Render the two-second seated handoff with heading feedback")
    args = parser.parse_args()
    config = json.loads((HERE / "upstream/config.json").read_text())
    indices = np.array([JOINT_NAMES.index(name) for name in config["joint_names"]])
    offsets = np.array(config["joint_offset_rad"])
    if (
        config["control_frequency_hz"] != RATE_HZ
        or CONTROL_PERIOD != 1.0 / RATE_HZ
        or config["action_scale"] != 1.0
        or tuple(config["joint_names"]) != tuple(name for name in JOINT_NAMES if name != "mouth")
        or not np.array_equal(offsets, np.array(HOME_POSE)[indices])
    ):
        raise ValueError("Unsupported Scoot and twin joint mapping or sample rate")
    scoot = open_policy(HERE / "upstream/policy.onnx", SCOOT_SHA256)
    sitstand = open_policy(SITSTAND, SITSTAND_SHA256)
    print(f"MuJoCo {mujoco.__version__}; NumPy {np.__version__}; ONNX Runtime {ort.__version__}")
    print("HD-1910 twin, 823 g, P5, 30 ms lag, −0.05 m/s, SIT keyframe, 50 Hz")
    print("Back/left relative to heading at start; positive left is robot left")
    print("Seat height threshold 0.095 m; fall proxy >45° absolute roll or pitch")
    cases = [
        ("Published mapping, heading held, 6 s", {}),
        ("Published mapping, heading held, COM −3 cm, 6 s", {"com_x": -0.03}),
        ("Published mapping, zero yaw command, 6 s", {"heading": False}),
        ("Seated handoff, zero yaw command, nominal mapping, 2 s",
         {"heading": False, "sitstand": sitstand, "travel_s": 2.0}),
        ("Seated handoff, zero yaw command, filtered/clamped mapping, 2 s",
         {"heading": False, "sitstand": sitstand, "travel_s": 2.0,
          "filters": (0.5, 0.7), "seat_scale": 0.9437, "skill_scale": 1.0208,
          "target_clamp": True}),
        ("Seated handoff, heading held, filtered/clamped mapping, 2 s",
         {"sitstand": sitstand, "travel_s": 2.0,
          "filters": (0.5, 0.7), "seat_scale": 0.9437, "skill_scale": 1.0208,
          "target_clamp": True}),
    ]
    poses = [] if args.video else None
    selected_cases = cases[-1:] if args.video else cases
    for label, case in selected_cases:
        result = simulate(scoot, indices, offsets, capture=poses, **case)
        print(f"\n{label}")
        print("  Back {back_cm:+.1f} cm; left {left_cm:+.1f} cm; heading {heading_deg:+.1f}°; "
              "active height {z_min:.3f}–{z_max:.3f} m; peak roll {roll_deg:.1f}°, "
              "pitch {pitch_deg:.1f}°".format(**result))
        print("  Zero-command travel {zero_cm:.2f} cm; after SitStand handback {handback_cm:.2f} cm; "
              "clamped target values {clamped_travel} while moving, {clamped_targets} overall".format(**result))
        print("  Seated at entry {seated_at_entry}; seated through end {seated_through_end}; "
              "fall proxy {fall_proxy}".format(**result))
    if args.video:
        render_preview(poses, args.video)


if __name__ == "__main__":
    main()
