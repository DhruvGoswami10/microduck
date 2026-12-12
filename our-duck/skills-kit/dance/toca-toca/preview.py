"""Render the Toca Toca choreography using the local HD-1910 physics twin."""
from argparse import ArgumentParser, Namespace
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import mujoco
import numpy as np
import onnxruntime as ort

from choreography import BEAT_S, BEATS, BPM, DURATION_S, SHUFFLES, sample

HERE = Path(__file__).resolve().parent
OUR_DUCK = HERE.parents[2]
LAB = OUR_DUCK.parent
ROBOT = LAB / "02 Repositories/microduck_rl-dhruv/src/mjlab_microduck/robot"
WALK = LAB / "02 Repositories/Microduck-kissqy/microduck-hd1910/firmware/policies/walk"
WALK_SHA = "1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f"
CONTROL_HZ = 50
SETTLE_S = 2.0
TAIL_S = 2.0
NOMINAL_VOLTAGE = 7.4
FILTERS = np.array([0.7] * 5 + [0.5] * 4 + [0.7] * 5)
WIDTH, HEIGHT, FPS = 960, 540, 25

sys.path.insert(0, str(OUR_DUCK / "twin"))
sys.path.insert(0, str(LAB / "03 Simulation"))
from appearance import apply_palette
from twin_body import HOME_POSE, JOINT_NAMES, MOUTH_INDEX, TIMESTEP, World


def make_world(voltage, com_shift_x):
    return World(Namespace(
        scene=ROBOT / "microduck/scene_backlash.xml",
        bam_json=ROBOT / "hd1910/1910_m6.json",
        masses=OUR_DUCK / "twin/config/body_masses_823g.json",
        kp=5.0, vin=voltage, vin_drop_gain=0.1, vin_min=7.0,
        lag=6, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0,
        gyro_noise=0.0, weak=[], friction=[], offset=[], com_shift_x=com_shift_x,
        com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0,
        keyframe="HOME", hold=0, seed=0, clamp_targets=True,
    ))


def load_walk():
    policy_path = WALK / "policy.onnx"
    if sha256(policy_path.read_bytes()).hexdigest() != WALK_SHA:
        raise ValueError(f"Unexpected Walk model SHA-256 at {policy_path}")
    contract = json.loads((WALK / "deployment-contract.json").read_text())
    indices = np.array([JOINT_NAMES.index(name) for name in contract["runtime_joint_order"]])
    offsets = np.array(contract["runtime_home_rad"])
    if indices.tolist() != [i for i in range(len(JOINT_NAMES)) if i != MOUTH_INDEX]:
        raise ValueError("Walk contract joint order differs from the twin")
    if not np.allclose(offsets, np.array(HOME_POSE)[indices], atol=0.0001):
        raise ValueError("Walk contract offsets differ from the twin")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    policy = ort.InferenceSession(str(policy_path), options, providers=["CPUExecutionProvider"])
    (input_,), (output,) = policy.get_inputs(), policy.get_outputs()
    if input_.shape != [1, 61] or output.shape != [1, 14]:
        raise ValueError("Unexpected Walk model observation or action width")
    return policy, input_.name, output.name, indices, offsets


def heading(quat):
    w, x, y, z = quat
    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


def simulate(voltage, com_shift_x, capture=False):
    world = make_world(voltage, com_shift_x)
    policy, input_name, output_name, indices, offsets = load_walk()
    world.set_torque(True)
    previous_action = np.zeros(14, dtype=np.float32)
    previous_targets = offsets.copy()
    wire_targets = np.zeros(len(JOINT_NAMES))
    ticks_before = round(SETTLE_S * CONTROL_HZ)
    ticks_after = math.ceil((DURATION_S + TAIL_S) * CONTROL_HZ)
    rows, poses = [], []
    for tick in range(-ticks_before, ticks_after + 1):
        elapsed = tick / CONTROL_HZ
        command = sample(elapsed)
        state = world.sensors()
        imu = state["imu"]
        tilt = math.degrees(math.acos(float(np.clip(-imu["gravity"][2], -1.0, 1.0))))
        rows.append([elapsed, *state["trunk"], tilt, heading(imu["quat"]), world.vin_eff])
        if capture and tick >= 0 and tick % (CONTROL_HZ // FPS) == 0:
            poses.append((elapsed, world.data.qpos.copy(), command["mouth"]))
        if tick == ticks_after:
            break
        observation = np.concatenate([
            imu["gyro"], imu["gravity"], np.asarray(state["positions"])[indices] - offsets,
            np.asarray(state["velocities"])[indices], previous_action,
            command["move"], command["head"], np.zeros(6),
        ]).astype(np.float32)[None]
        previous_action = policy.run([output_name], {input_name: observation})[0][0]
        if not np.isfinite(previous_action).all():
            raise RuntimeError(f"Non-finite Walk action at t={elapsed:.2f}")
        # Robot's observed uniform target scale 1.0, then native voltage compensation.
        scale = NOMINAL_VOLTAGE / np.clip(world.vin_eff, 6.0, 9.5)
        targets = offsets + scale * previous_action
        previous_targets = FILTERS * targets + (1.0 - FILTERS) * previous_targets
        wire_targets[indices] = previous_targets
        world.set_targets(wire_targets.tolist())
        world.step(round(1 / CONTROL_HZ / TIMESTEP))

    trace = np.asarray(rows)
    live = trace[trace[:, 0] >= 0]
    start = live[0]
    stop = live[np.searchsorted(live[:, 0], DURATION_S)]
    forward = np.array([math.cos(start[5]), math.sin(start[5])])
    left = np.array([-forward[1], forward[0]])
    relative_xy = live[:, 1:3] - start[1:3]
    yaw_rad = np.unwrap(live[:, 5])
    heading_deg = np.degrees(yaw_rad - start[5])
    step_yaw = (yaw_rad[:-1] + yaw_rad[1:]) / 2
    step_forward = np.column_stack((np.cos(step_yaw), np.sin(step_yaw)))
    step_left = np.column_stack((-np.sin(step_yaw), np.cos(step_yaw)))
    step_xy = np.diff(live[:, 1:3], axis=0)
    forward_travel_cm = np.sum(step_xy * step_forward, axis=1) * 100
    lateral_travel_cm = np.sum(step_xy * step_left, axis=1) * 100
    lateral = relative_xy @ left
    shuffles = []
    for start_beat, sign in SHUFFLES:
        first = max(0, np.searchsorted(live[:, 0], start_beat * BEAT_S) - 1)
        last = np.searchsorted(live[:, 0], (start_beat + 4) * BEAT_S)
        shuffles.append({
            "requested_direction": "forward" if sign > 0 else "backward",
            "actual_side_cm_left_positive": round(float(lateral_travel_cm[first:last].sum()), 2),
            "actual_fore_aft_cm_forward_positive": round(
                float(forward_travel_cm[first:last].sum()), 2
            ),
            "actual_yaw_change_deg_left_positive": round(float(heading_deg[last] - heading_deg[first]), 2),
        })
    end_offset = np.linalg.norm(live[-1, 1:3] - stop[1:3])
    summary = {
        "policy_sha256": WALK_SHA,
        "body_mass_g": round(float(world.model.body_mass.sum() * 1000), 2),
        "model_scene": world.args.scene.name,
        "model_speed_hz": CONTROL_HZ,
        "actuator_lag_ms": 30,
        "head_lowpass": 0.5,
        "legs_lowpass": 0.7,
        "nominal_action_scale": 1.0,
        "effective_voltage_range_v": [round(float(live[:, 6].min()), 3),
                                      round(float(live[:, 6].max()), 3)],
        "injected_trunk_com_x_cm": com_shift_x * 100,
        "routine_duration_s": round(DURATION_S, 3),
        "beats_per_minute": BPM,
        "tail_s": TAIL_S,
        "peak_trunk_tilt_deg": round(float(live[:, 4].max()), 2),
        "minimum_trunk_height_m": round(float(live[:, 3].min()), 4),
        "peak_heading_change_deg": round(float(abs(heading_deg).max()), 2),
        "peak_lateral_excursion_cm": round(float(abs(lateral).max() * 100), 2),
        "peak_fore_aft_excursion_cm": round(float(abs(relative_xy @ forward).max() * 100), 2),
        "peak_distance_from_start_cm": round(float(np.linalg.norm(relative_xy, axis=1).max() * 100), 2),
        "end_distance_from_start_cm": round(float(np.linalg.norm(relative_xy[-1]) * 100), 2),
        "travel_after_routine_cm": round(float(end_offset * 100), 2),
        "total_path_cm": round(float(np.linalg.norm(np.diff(live[:, 1:3], axis=0), axis=1).sum() * 100), 2),
        "target_clamps": {name: int(count) for name, count in zip(world.joint_names, world.clamps_by_joint)
                          if count},
        "fell_in_model": bool((live[:, 4] > 45).any() or (live[:, 3] < 0.08).any()),
        "each_shuffle_moved_in_requested_direction": all(
            sign * result["actual_fore_aft_cm_forward_positive"] >= 2.0
            for (_, sign), result in zip(SHUFFLES, shuffles)
        ),
        "mouth_is_visual_only": True,
        "shuffles": shuffles,
    }
    return world, poses, summary


def draw_mouth_preview(world, jaw_id, reference, amount):
    if jaw_id < 0:
        return
    # The twin has no mouth actuator. Move the lower beak mesh only for viewing.
    # Physics already ran on the original model, with the beak fixed.
    pos, quat, pivot, axis = reference
    rotation = np.empty(4)
    mujoco.mju_axisAngle2Quat(rotation, axis, math.radians(35 * amount))
    rotation_matrix = np.empty(9)
    mujoco.mju_quat2Mat(rotation_matrix, rotation)
    world.model.geom_pos[jaw_id] = pivot + rotation_matrix.reshape(3, 3) @ (pos - pivot)
    mujoco.mju_mulQuat(world.model.geom_quat[jaw_id], rotation, quat)


def jaw_preview_reference(world):
    model = world.model
    jaw_mesh = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_MESH, "jaw")
    ids = np.flatnonzero((model.geom_dataid == jaw_mesh) & (model.geom_contype == 0) &
                         (model.geom_conaffinity == 0))
    if not len(ids):
        return -1, None
    geom = int(ids[0])
    body = int(model.geom_bodyid[geom])
    # At HOME, use the trunk axes in the beak parent's frame. The beak tip is
    # the farthest-forward mesh vertex. Put the viewing hinge behind it.
    orientation = world.data.xmat[body].reshape(3, 3).copy()
    trunk_body = model.body("trunk_base").id
    trunk_orientation = world.data.xmat[trunk_body].reshape(3, 3)
    forward = orientation.T @ trunk_orientation[:, 0]
    width_axis = orientation.T @ trunk_orientation[:, 1]
    geom_quat = model.geom_quat[geom].copy()
    mesh_matrix = np.empty(9)
    mujoco.mju_quat2Mat(mesh_matrix, geom_quat)
    begin = model.mesh_vertadr[jaw_mesh]
    end = begin + model.mesh_vertnum[jaw_mesh]
    vertices = model.mesh_vert[begin:end] @ mesh_matrix.reshape(3, 3).T + model.geom_pos[geom]
    fr = vertices @ forward
    pivot = np.mean(vertices[fr <= np.quantile(fr, 0.3)], axis=0)
    return geom, (model.geom_pos[geom].copy(), geom_quat, pivot, width_axis)


def make_click_track(path, duration):
    rate = 48000
    sound = np.zeros(round(duration * rate), dtype=np.float64)
    envelope = np.exp(-np.arange(900) / 145.0)
    for beat in range(BEATS):
        start = round(beat * BEAT_S * rate)
        frequency = 1200 if beat % 4 == 0 else 820
        click = 0.24 * envelope * np.sin(2 * np.pi * frequency * np.arange(900) / rate)
        sound[start:start + len(click)] += click
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(np.rint(sound * 32767).astype("<i2").tobytes())


def render(world, poses, output):
    model, data = world.model, world.data
    model.vis.global_.offwidth = WIDTH
    model.vis.global_.offheight = HEIGHT
    model.mat_reflectance[:] = 0
    apply_palette(model)
    data.qpos[:] = poses[0][1]
    mujoco.mj_forward(model, data)
    jaw, jaw_reference = jaw_preview_reference(world)

    camera = mujoco.MjvCamera()
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.lookat[:] = data.qpos[:3] + [0.0, 0.0, 0.015]
    camera.distance = 0.63
    camera.azimuth = 153
    camera.elevation = -14

    with tempfile.TemporaryDirectory(prefix="microduck-dance-") as folder:
        click = Path(folder) / "timing.wav"
        make_click_track(click, len(poses) / FPS)
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
            "-r", str(FPS), "-i", "-", "-i", str(click),
            "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(output),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            with mujoco.Renderer(model, height=HEIGHT, width=WIDTH) as renderer:
                for elapsed, pose, mouth in poses:
                    data.time = elapsed
                    data.qpos[:] = pose
                    draw_mouth_preview(world, jaw, jaw_reference, mouth)
                    mujoco.mj_forward(model, data)
                    renderer.update_scene(data, camera=camera)
                    encoder.stdin.write(renderer.render().tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("ffmpeg could not encode the preview")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--measure-only", action="store_true")
    parser.add_argument("--voltage", type=float, default=7.85)
    parser.add_argument("--com-shift-x", type=float, default=0.0, help="injected trunk shift in metres")
    args = parser.parse_args()
    routine_path = HERE / "choreography.py"
    routine_hash = sha256(routine_path.read_bytes()).hexdigest()
    world, poses, result = simulate(args.voltage, args.com_shift_x, capture=not args.measure_only)
    result["passed"] = (
        not result["fell_in_model"]
        and result["each_shuffle_moved_in_requested_direction"]
        and result["peak_trunk_tilt_deg"] <= 10
        and result["minimum_trunk_height_m"] >= 0.10
        and result["peak_distance_from_start_cm"] <= 16
    )
    result["choreography_sha256"] = routine_hash
    print(json.dumps(result, indent=2), flush=True)
    if not args.measure_only:
        with tempfile.TemporaryDirectory(prefix=".preview-", dir=HERE) as folder:
            video = Path(folder) / "preview.mp4"
            check = Path(folder) / "preview-check.json"
            render(world, poses, video)
            if sha256(routine_path.read_bytes()).hexdigest() != routine_hash:
                raise RuntimeError("Choreography changed during render. Run the preview again.")
            check.write_text(json.dumps(result, indent=2) + "\n")
            video.replace(HERE / video.name)
            check.replace(HERE / check.name)


if __name__ == "__main__":
    main()
