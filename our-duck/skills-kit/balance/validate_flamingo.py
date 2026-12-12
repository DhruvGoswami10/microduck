"""Run the public Flamingo policy in the local MuJoCo model, with no robot I/O."""

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import mujoco
import numpy as np
import onnxruntime as ort


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2] / "02 Repositories" / "microduck_rl-skills"
MODEL = HERE / "flamingo-cycle.onnx"
MODEL_SHA256 = "df77929c39d7695092bdaf810c2075e20a9ba91abd8192b4073d3de593d56904"
STOCK_WALK = REPO.parent / "Microduck-kissqy/microduck-hd1910/firmware/policies/walk/policy.onnx"
STOCK_WALK_SHA256 = "1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f"
SCENE = "src/mjlab_microduck/robot/microduck/scene_allcollisions.xml"
DT = 0.02
HOLD_START = 3.5
LOWER_AT = 6.5
END_AT = 9.5


def local_simulator():
    spec = importlib.util.spec_from_file_location("duck_simulator", REPO / "scripts" / "infer_policy.py")
    simulator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(simulator)
    return simulator


def make_trial(simulator, hardware, lag):
    with contextlib.redirect_stdout(io.StringIO()):
        if hardware == "xl330":
            motor = simulator.load_bam_model(simulator.BAM_KP_FW, 7.4, None)
            model, data, controller, _ = simulator.load_mujoco_with_bam(
                SCENE, motor, DT / 4, 0.1, simulator.BAM_VIN_MIN,
            )
        else:
            body = simulator.load_dhruv_body()
            settings = body.HD1910_SETTINGS
            motor = simulator.load_bam_model(settings["kp_fw"], 7.4, None, settings["json_path"])
            masses = body.load_body_masses()
            model, data, controller, _ = simulator.load_mujoco_with_bam(
                SCENE, motor, DT / 4, 0.1, settings["vin_min"],
                edit_spec=lambda model_spec: body.apply_body_masses(model_spec, masses),
            )
        policy = simulator.PolicyInference(
            model, data, walking_onnx_path=str(MODEL), action_scale=1.0, bam_ctrl=controller,
            delay_min_lag=lag, delay_max_lag=lag, use_projected_gravity=True, new_cmd_obs=True,
        )
    assert policy.ort_session.get_inputs()[0].shape[-1] == 61
    assert policy.ort_session.get_outputs()[0].shape[-1] == 14
    data.qpos[:7] = (0, 0, 0.125, 1, 0, 0, 0)
    data.qpos[policy.joint_qpos_indices] = policy.default_pose
    controller.reset(data.qpos)
    if hardware == "hd1910":
        controller.model.actuator.q_target_smooth = np.array(controller.q_target, dtype=float).copy()
    policy.set_position_targets(policy.default_pose)
    mujoco.mj_forward(model, data)
    return model, data, controller, policy


def floor_forces(model, data, floor_geom, foot_bodies):
    forces = np.zeros(3)
    wrench = np.zeros(6)
    for index in range(data.ncon):
        contact = data.contact[index]
        if floor_geom not in (contact.geom1, contact.geom2):
            continue
        other = contact.geom2 if contact.geom1 == floor_geom else contact.geom1
        body = model.geom_bodyid[other]
        mujoco.mj_contactForce(model, data, index, wrench)
        category = foot_bodies.get(body, 2)
        forces[category] += float(wrench[0])
    return forces


def sole_clearance(model, data, geom):
    mesh = model.geom_dataid[geom]
    start, count = model.mesh_vertadr[mesh], model.mesh_vertnum[mesh]
    vertices = model.mesh_vert[start:start + count]
    z_axis = data.geom_xmat[geom].reshape(3, 3)[2]
    return float(np.min(vertices @ z_axis) + data.geom_xpos[geom, 2])


def evaluate(simulator, hardware, side, lag, stock_walk=None, on_frame=None):
    model, data, controller, policy = make_trial(simulator, hardware, lag)
    geom_id = lambda name: mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, name)
    floor = geom_id("floor")
    soles = [geom_id("left_foot_collision"), geom_id("right_foot_collision")]
    foot_bodies = {model.geom_bodyid[geom]: index for index, geom in enumerate(soles)}
    support = 0 if side == "left" else 1
    swing = 1 - support
    sign = -1 if support == 0 else 1
    hold = []
    settle = []
    final_walk_settle = []
    tip_peak = 0.0
    peak_other_force = 0.0
    flamingo = policy.ort_session
    previous_target = policy.default_pose.copy()
    lowpass = np.array([0.7] * 5 + [0.5] * 4 + [0.7] * 5)
    end = END_AT + 1.5 if stock_walk is not None else END_AT
    for frame in range(round(end / DT)):
        t = frame * DT
        flag = float(2 <= t < LOWER_AT)
        if stock_walk is not None:
            policy.ort_session = stock_walk if t < 2 or t >= END_AT else flamingo
            policy.input_name = policy.ort_session.get_inputs()[0].name
            policy.output_name = policy.ort_session.get_outputs()[0].name
        policy.vel_cmd[:] = (flag, sign if stock_walk is None or flag else 0, 0)
        policy._update_command()
        policy.apply_action(policy.infer())
        if stock_walk is not None:
            previous_target = lowpass * controller.q_target + (1 - lowpass) * previous_target
            controller.q_target[:] = previous_target
        for _ in range(4):
            controller.update()
            mujoco.mj_step(model, data)

        if on_frame is not None:
            on_frame(model, data, frame)

        forces = floor_forces(model, data, floor, foot_bodies)
        tilt = math.degrees(math.acos(np.clip(-policy.get_projected_gravity()[2], -1, 1)))
        tip_peak = max(tip_peak, tilt)
        peak_other_force = max(peak_other_force, forces[2])
        if HOLD_START <= t < LOWER_AT:
            height = sole_clearance(model, data, soles[swing])
            passes = forces[support] >= 0.5 and forces[swing] < 0.05 and forces[2] < 0.05 and height >= 0.01 and tilt <= 35
            hold.append((passes, height))
        settled = min(forces[0:2]) >= 0.5 and forces[2] < 0.05 and tilt <= 12
        if END_AT - 0.5 <= t < END_AT:
            settle.append(settled)
        if stock_walk is not None and t >= end - 0.5:
            final_walk_settle.append(settled)

    passed_frames = int(sum(passed for passed, _ in hold))
    settled_frames = int(sum(settle))
    result = {
        "servo_simulation": hardware,
        "support_foot": side,
        "command_delay_ms": round(lag * DT * 1000),
        "result": "pass" if passed_frames == len(hold) and settled_frames == len(settle)
        and all(final_walk_settle) else "fail",
        "one_foot_hold_frames": passed_frames,
        "one_foot_hold_window_frames": len(hold),
        "median_swing_clearance_mm": round(1000 * float(np.median([height for _, height in hold])), 1),
        "settled_two_feet_frames": settled_frames,
        "settle_window_frames": len(settle),
        "peak_trunk_tilt_deg": round(tip_peak, 1),
        "peak_nonfoot_floor_force_n": round(peak_other_force, 2),
    }
    if stock_walk is not None:
        result["gait_handoff_settle_frames"] = int(sum(final_walk_settle))
        result["gait_handoff_window_frames"] = len(final_walk_settle)
    return result


def render_preview(model, poses, output):
    sys.path.insert(0, str(REPO.parents[1] / "03 Simulation"))
    from appearance import apply_palette

    width, height, fps = 960, 540, 25
    model.vis.global_.offwidth = width
    model.vis.global_.offheight = height
    model.mat_reflectance[:] = 0
    apply_palette(model)
    data = mujoco.MjData(model)
    camera = mujoco.MjvCamera()
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.lookat[:] = [0, 0, 0.13]
    camera.distance = 0.64
    camera.azimuth = 155
    camera.elevation = -12
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
        "-pixel_format", "rgb24", "-video_size", f"{width}x{height}",
        "-framerate", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "19",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        with mujoco.Renderer(model, height=height, width=width) as renderer:
            for pose in poses:
                data.qpos[:] = pose
                mujoco.mj_forward(model, data)
                renderer.update_scene(data, camera=camera)
                encoder.stdin.write(renderer.render().tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("ffmpeg could not encode the Flamingo preview")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("xl330", "hd1910", "both"), default="both")
    parser.add_argument("--lag", type=int, choices=range(5), default=1, help="command delay in 20 ms frames")
    parser.add_argument("--studio-handoff", action="store_true", help="simulate a timed Studio action and return to stock gait")
    parser.add_argument("--side", choices=("left", "right"), help="the supporting foot, defaulting to both trials")
    parser.add_argument("--video", type=Path, help="save the selected trial as a 25 fps MP4")
    args = parser.parse_args()
    if args.video and (args.profile == "both" or args.side is None):
        parser.error("--video needs one --profile and --side")
    output = args.video.resolve() if args.video else None
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != MODEL_SHA256:
        raise SystemExit("Unexpected Flamingo model SHA-256")
    simulator = local_simulator()
    os.chdir(REPO)
    stock_walk = None
    if args.studio_handoff:
        if hashlib.sha256(STOCK_WALK.read_bytes()).hexdigest() != STOCK_WALK_SHA256:
            raise SystemExit("Unexpected stock walk SHA-256")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        stock_walk = ort.InferenceSession(str(STOCK_WALK), options, providers=["CPUExecutionProvider"])
    profiles = ("xl330", "hd1910") if args.profile == "both" else (args.profile,)
    sides = (args.side,) if args.side else ("left", "right")
    model = None
    poses = []

    def capture(trial_model, data, frame):
        nonlocal model
        if frame % 2 == 0:
            model = trial_model
            poses.append(data.qpos.copy())

    trials = [evaluate(simulator, hardware, side, args.lag, stock_walk, capture if output else None)
              for hardware in profiles for side in sides]
    print(json.dumps(trials, indent=2), flush=True)
    if output:
        render_preview(model, poses, output)


if __name__ == "__main__":
    main()
