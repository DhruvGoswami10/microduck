#!/usr/bin/env python3
"""Twin body: Dhruv's MicroDuck (Feetech HD-1910 servos, 823 g) in MuJoCo, served to the real robotd.

Added 2026-12-08 per Dhruv ("run full setup in the simulator ... mimic exactly the issues we are
facing, and then fix it").

    python twin_body.py --port 7801                      # then: robotd --sim 127.0.0.1:7801

Based on Pollen's microduck_rl `mjlab_microduck/sim/body_server.py` (Apache-2.0): the same wire
protocol (1), joint order, home pose and gravity/gyro conventions, so the unchanged robotd cannot
tell it from Pollen's body. What differs, on purpose, so it is HIS duck and not Pollen's:

- **Servos.** The BAM model of the HD-1910 that kissqy's walk (sha 1cbf8730) was trained with:
  LuwuDynamics' `1910_m6.json`, P = 5, no D. That is exactly what the duck's robotd writes when it
  arms (journal, 7 Dec: "temporary P confirmed from model contract; RAM D=0 and limit=1000"). robotd's
  `gain` requests are ignored, as the real Feetech driver ignores them ("XL330 gain requests are not
  written").
- **Encoder through the gear play.** The walk's training model has a passive ±1° backlash joint per
  servo and its encoder reads motor + backlash; this reads the same.
- **Body masses** from his scale (823 g total) via `body_masses.json` (mass set, inertia scaled by the
  same ratio, centre of mass kept — what `tasks/dhruv_duck.py` does in training).
- **Actuation delay** in 5 ms physics steps (training samples 3-6).
- **Heat case.** `--tick-loss P` makes a fraction of sensor reads answer late, so robotd misses control
  ticks the way the hot, throttled board did (1.6 -> 4.6 % on 7 Dec).
- **Labelled asymmetry.** `--weak right_knee=0.85`, `--friction left_hip_roll=0.05`,
  `--offset right_knee=-4` exist to test hypotheses. Anything they produce is INJECTED and is reported
  as such, never as "the sim reproduces it".
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import random
import socket
import socketserver
import threading
import time
from pathlib import Path

import mujoco
import numpy as np

PROTOCOL = 1
TIMESTEP = 0.005          # kissqy's walk training: sim.mujoco.timestep 0.005, decimation 4 -> 50 Hz
CONTROL_PERIOD = 0.02
HOME_TRUNK_Z = 0.125
NOMINAL_TEMP_C = 35.0

# duck_ipc_proto::JOINT_NAMES (protocol: every positional array on the wire is indexed by it)
JOINT_NAMES = (
    "left_hip_yaw", "left_hip_roll", "left_hip_pitch", "left_knee", "left_ankle",
    "neck_pitch", "head_pitch", "head_yaw", "head_roll", "mouth",
    "right_hip_yaw", "right_hip_roll", "right_hip_pitch", "right_knee", "right_ankle",
)
MOUTH_INDEX = JOINT_NAMES.index("mouth")
# duck_control::DEFAULT_POSITION with the mouth; the right leg is mirrored.
HOME_POSE = (
    0.0, -0.0873, -0.4579, -0.0049, 0.4530,
    0.3491, 0.3491, 0.0, 0.0, 0.0,
    0.0, 0.0873, 0.4579, 0.0049, -0.4530,
)
# The BAM stiff friction constraint the training uses (bam.mjlab stiff_frictionloss=True).
STIFF_SOLREF_FRICTION = (-5.0e4, -2.0e2)
STIFF_SOLIMP_FRICTION = (0.99, 0.9999, 0.001, 0.5, 2.0)


def gravity_in_trunk(quat: np.ndarray) -> np.ndarray:
    """World gravity in the trunk frame; upright is [0, 0, -1] (as body_server.py)."""
    rotation = np.zeros(9)
    mujoco.mju_quat2Mat(rotation, quat)
    return -rotation.reshape(3, 3).T[:, 2]


def imu_tilt_matrix(pitch_deg: float, roll_deg: float) -> np.ndarray:
    """Trunk frame -> tilted IMU frame: pitch about y first, then roll about x (signs as --imu-pitch-bias /
    --imu-roll-bias: a level trunk then reads +pitch nose-down and +roll right-side-down)."""
    a, b = math.radians(pitch_deg), math.radians(roll_deg)
    pitch = np.array([[math.cos(a), 0.0, -math.sin(a)], [0.0, 1.0, 0.0], [math.sin(a), 0.0, math.cos(a)]])
    roll = np.array([[1.0, 0.0, 0.0], [0.0, math.cos(b), math.sin(b)], [0.0, -math.sin(b), math.cos(b)]])
    return roll @ pitch


def quat_mul(a, b) -> np.ndarray:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return np.array([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw])


def quat_from_matrix(m: np.ndarray) -> np.ndarray:
    """Rotation matrix -> unit quaternion (w, x, y, z). Only used for small tilts, so w is far from zero."""
    w = math.sqrt(max(0.0, 1.0 + m[0, 0] + m[1, 1] + m[2, 2])) / 2.0
    return np.array([w, (m[2, 1] - m[1, 2]) / (4 * w), (m[0, 2] - m[2, 0]) / (4 * w), (m[1, 0] - m[0, 1]) / (4 * w)])


def parse_joint_map(items: list[str], what: str) -> dict[str, float]:
    out = {}
    for item in items or []:
        name, _, value = item.partition("=")
        if name not in JOINT_NAMES or not value:
            raise SystemExit(f"--{what} wants JOINT=value with a joint from {JOINT_NAMES}, got {item!r}")
        out[name] = float(value)
    return out


class World:
    """Physics + HD-1910 BAM servos for one duck."""

    def __init__(self, args):
        from bam.model import load_model

        self.args = args
        self.lock = threading.Lock()
        self.bam = load_model(str(args.bam_json))
        act = self.bam.actuator
        act.kp = float(args.kp)
        act.vin = float(args.vin)
        act.max_current = None
        kt, resistance = self.bam.kt.value, self.bam.R.value
        force_limit = act.vin * kt / resistance

        spec = mujoco.MjSpec.from_file(str(args.scene))
        self.act_names = []
        for actuator in spec.actuators:
            target = actuator.target if isinstance(actuator.target, str) else getattr(actuator.target, "name", str(actuator.target))
            if target.startswith("passive_"):
                continue
            actuator.set_to_motor()
            actuator.forcelimited = True
            actuator.forcerange = (-force_limit, force_limit)
            actuator.ctrllimited = False
            actuator.gear = [1.0, 0, 0, 0, 0, 0]
            self.act_names.append(actuator.name)
            for joint in spec.joints:
                if joint.name == target:
                    joint.damping = np.zeros((3, 1))
                    joint.frictionloss = 0.0
                    joint.solref_friction = STIFF_SOLREF_FRICTION
                    joint.solimp_friction = STIFF_SOLIMP_FRICTION
                    break
        self.model = spec.compile()
        self.model.opt.timestep = TIMESTEP
        self.data = mujoco.MjData(self.model)
        self.mass_report = self._apply_masses(args.masses) if args.masses else "Pollen masses (no --masses)"

        m = self.model
        self.act_ids = np.array([m.actuator(n).id for n in self.act_names])
        self.jnt_ids = np.array([m.actuator(n).trnid[0] for n in self.act_names])
        self.qpos_adr = m.jnt_qposadr[self.jnt_ids]
        self.dof_adr = m.jnt_dofadr[self.jnt_ids]
        joint_names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_JOINT, j) for j in self.jnt_ids]
        self.wire_index = np.array([JOINT_NAMES.index(n) for n in joint_names])
        # passive backlash joint per servo, if the scene has them
        self.backlash_qpos = np.full(len(joint_names), -1)
        self.backlash_dof = np.full(len(joint_names), -1)
        for i, name in enumerate(joint_names):
            jid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, f"passive_{name}_backlash")
            if jid >= 0:
                self.backlash_qpos[i] = m.jnt_qposadr[jid]
                self.backlash_dof[i] = m.jnt_dofadr[jid]
        m.dof_armature[self.dof_adr] = act.get_extra_inertia()
        mujoco.mj_setConst(m, self.data)

        # The duck's Feetech driver clamps each target to that joint's calibrated limits before it reaches the
        # servo (feetech.rs target_raw); the walk was trained with no such clamp (contract: actions.clip null).
        # The twin had no clamp until 2026-12-11 (added per Dhruv). The model's joint ranges stand in for the
        # duck's calibration limits (ASSUMED equal; the calibration file is on the duck).
        self.clamp_targets = bool(getattr(args, "clamp_targets", 0))
        self.target_lo = m.jnt_range[self.jnt_ids, 0].copy()
        self.target_hi = m.jnt_range[self.jnt_ids, 1].copy()
        self.clamps_total = 0
        self.clamps_by_joint = np.zeros(len(joint_names), dtype=int)
        self.joint_names = joint_names

        weak = parse_joint_map(args.weak, "weak")
        friction = parse_joint_map(args.friction, "friction")
        offset = parse_joint_map(args.offset, "offset")
        self.torque_scale = np.array([weak.get(n, 1.0) for n in joint_names])
        self.extra_friction = np.array([friction.get(n, 0.0) for n in joint_names])
        self.encoder_offset = np.radians([offset.get(n, 0.0) for n in joint_names])
        self.injected = {"weak": weak, "friction": friction, "offset_deg": offset}
        if getattr(args, "gyro_bias", None):
            if len(args.gyro_bias) != 3:
                raise SystemExit("--gyro-bias wants three numbers: roll,pitch,yaw in deg/s")
            self.injected["gyro_bias_deg_s"] = list(args.gyro_bias)
        if args.imu_pitch_bias or args.imu_roll_bias:   # labelled like every injected factor (2026-12-08 per Dhruv)
            self.injected["imu_bias_deg"] = {"nose_down": args.imu_pitch_bias, "right_down": args.imu_roll_bias}

        self.com_report = "COM as modelled"
        shift_y = float(getattr(args, "com_shift_y", 0.0))   # sideways, added 2026-12-11 per Dhruv
        if args.com_shift_x or args.com_shift_z or shift_y:
            # Move the trunk's centre of mass by (dx, dz) in WORLD axes at the home pose (x forward,
            # z up). The battery hangs off the back of the real duck; how far back is unmeasured.
            bid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "trunk_base")
            probe = mujoco.MjData(m)
            mujoco.mj_forward(m, probe)
            rot = probe.xmat[bid].reshape(3, 3)
            m.body_ipos[bid] += rot.T @ np.array([args.com_shift_x, shift_y, args.com_shift_z])
            self.com_report = (f"INJECTED trunk COM shift x {args.com_shift_x * 100:+.1f} cm, z {args.com_shift_z * 100:+.1f} cm"
                               + (f", y {shift_y * 100:+.1f} cm (+ = left)" if shift_y else ""))
        trunk_joint = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, "trunk_base_freejoint")
        self.trunk = int(m.jnt_qposadr[trunk_joint])
        self.trunk_dof = int(m.jnt_dofadr[trunk_joint])

        rng = random.Random(args.seed)
        self.lag = args.lag if args.lag is not None else rng.randint(args.lag_min, args.lag_max)
        self.rng = np.random.default_rng(args.seed)
        self.commanded = np.array([HOME_POSE[w] for w in self.wire_index], dtype=float)
        self.history = collections.deque([self.commanded.copy()] * (self.lag + 1), maxlen=self.lag + 1)
        self.q_target = self.commanded.copy()
        self.prev_torque = np.zeros(len(joint_names))
        self.last_t = 0.0
        self.torque_on = False
        self.trunk_held = bool(args.hold)
        self.held_trunk = None
        self.pushes = 0
        self.vin_eff = act.vin
        self.place(args.keyframe)

    # ── setup ──────────────────────────────────────────────────────────────
    def _apply_masses(self, path: Path) -> str:
        table = json.load(open(path))["bodies"]
        m = self.model
        before = float(m.body_mass.sum())
        missing = []
        for name, grams in table.items():
            bid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, name)
            if bid < 0:
                missing.append(name)
                continue
            new = grams / 1000.0
            if m.body_mass[bid] > 0:
                m.body_inertia[bid] *= new / m.body_mass[bid]
            m.body_mass[bid] = new
        after = float(m.body_mass.sum())
        if missing:
            raise SystemExit(f"body_masses.json names bodies the model lacks: {missing}")
        return f"masses {before * 1000:.1f} g -> {after * 1000:.1f} g from {path.name}"

    def place(self, keyframe: str) -> None:
        m, d = self.model, self.data
        mujoco.mj_resetData(m, d)
        pose, trunk_z = None, HOME_TRUNK_Z
        if keyframe.upper() != "HOME":
            names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_KEY, i) for i in range(m.nkey)]
            if keyframe not in names:
                raise SystemExit(f"no keyframe {keyframe!r}; the scene has {names}")
            k = names.index(keyframe)
            d.qpos[:] = m.key_qpos[k]
            trunk_z = float(d.qpos[self.trunk + 2])
            pose = True
        if pose is None:
            d.qpos[self.trunk:self.trunk + 3] = [0.0, 0.0, trunk_z]
            d.qpos[self.trunk + 3:self.trunk + 7] = [1.0, 0.0, 0.0, 0.0]
            for i, w in enumerate(self.wire_index):
                d.qpos[self.qpos_adr[i]] = HOME_POSE[w]
        d.qvel[:] = 0.0
        mujoco.mj_forward(m, d)
        self.commanded = self.encoder().copy()
        self.history = collections.deque([self.commanded.copy()] * (self.lag + 1), maxlen=self.lag + 1)
        self.q_target = self.commanded.copy()
        self.held_trunk = d.qpos[self.trunk:self.trunk + 7].copy()
        self.last_t = d.time
        # BAM's Feetech controller only creates its goal limiter in load_log(); seed it here
        # (the training does the same in actuator/feetech_bam.py)
        self.bam.actuator.q_target_smooth = self.q_target.copy()

    # ── the servo, one physics step ─────────────────────────────────────────
    def encoder(self) -> np.ndarray:
        d = self.data
        q = d.qpos[self.qpos_adr].copy()
        has = self.backlash_qpos >= 0
        q[has] += d.qpos[self.backlash_qpos[has]]
        return q

    def encoder_vel(self) -> np.ndarray:
        d = self.data
        v = d.qvel[self.dof_adr].copy()
        has = self.backlash_dof >= 0
        v[has] += d.qvel[self.backlash_dof[has]]
        return v

    def servo_update(self) -> None:
        """BAM's MujocoController.update, with the encoder read through the backlash."""
        m, d = self.model, self.data
        act = self.bam.actuator
        self.history.append(self.commanded.copy())
        self.q_target = self.history[0]
        q = self.encoder()
        dq = self.encoder_vel()
        vin = float(self.args.vin)
        if self.args.vin_drop_gain:
            vin = max(vin - self.args.vin_drop_gain * float(np.abs(self.prev_torque).sum()), self.args.vin_min)
        act.vin = vin
        self.vin_eff = vin
        dt = d.time - self.last_t
        self.last_t = d.time
        if self.torque_on:
            control = act.compute_control(self.q_target, q, dq, dt)
            torque = np.atleast_1d(act.compute_torque(control, True, q, dq)) * self.torque_scale
        else:
            torque = np.zeros(len(self.act_ids))
        act.vin = float(self.args.vin)
        self.prev_torque = torque.copy()
        d.ctrl[self.act_ids] = torque
        # BAM friction model on the motor joint, plus any injected friction
        torque_external = -d.qfrc_bias[self.dof_adr] + d.qfrc_constraint[self.dof_adr]
        frictionloss, damping = self.bam.compute_frictions(d.qfrc_actuator[self.dof_adr], torque_external, dq)
        m.dof_frictionloss[self.dof_adr] = np.asarray(frictionloss) + self.extra_friction
        m.dof_damping[self.dof_adr] = damping

    def step(self, times: int) -> None:
        with self.lock:
            for _ in range(times):
                self.servo_update()
                mujoco.mj_step(self.model, self.data)
                if self.trunk_held:
                    # his hands: the trunk is held still, the legs move under their servos
                    self.data.qpos[self.trunk:self.trunk + 7] = self.held_trunk
                    self.data.qvel[self.trunk_dof:self.trunk_dof + 6] = 0.0

    # ── what the daemon sees ────────────────────────────────────────────────
    def sensors(self) -> dict:
        d = self.data
        with self.lock:
            enc = self.encoder() + self.encoder_offset
            vel = self.encoder_vel()
            torque = self.prev_torque.copy()
            quat = d.qpos[self.trunk + 3:self.trunk + 7].copy()
            gyro = d.qvel[self.trunk_dof + 3:self.trunk_dof + 6].copy()
            trunk = [float(v) for v in d.qpos[self.trunk:self.trunk + 3]]
            sim_time = float(d.time)
        if self.args.gyro_noise:
            gyro = gyro + self.rng.normal(0.0, self.args.gyro_noise, 3)
        bias = getattr(self.args, "gyro_bias", None)
        if bias:
            # A turn-rate sensor that reads a steady offset while the duck is still (added 2026-12-11 per Dhruv).
            # His duck, measured on 7 and 11 Dec in 8 recordings, hot and cold: roll -0.85, pitch +0.23,
            # yaw -0.08 deg/s. The firmware does not remove it. Given in deg/s: roll (x), pitch (y), yaw (z).
            gyro = gyro + np.radians(np.array(bias, dtype=float))
        gravity = gravity_in_trunk(quat)
        if self.args.imu_pitch_bias or self.args.imu_roll_bias:
            # An IMU mounted (or calibrated) tilted: pitch about the trunk's y axis (+ = reads nose-DOWN when
            # level), then roll about x (+ = reads RIGHT-side-down when level, the designer's 右倾 sign).
            # robotd's IMU mount quaternion is the real knob (the designer set 8.54 deg on theirs).
            # `tilt` maps a vector in the trunk frame to the tilted IMU frame.
            tilt = imu_tilt_matrix(self.args.imu_pitch_bias, self.args.imu_roll_bias)
            gravity = tilt @ gravity
            # Fixed 2026-12-11 per Dhruv: a tilted IMU also reports its turn rates and its orientation in the
            # tilted frame. Until then only gravity was rotated (gyro and quat stayed in the trunk frame): a
            # small inconsistency (a 1.5 deg tilt mixes 2.6 % of one turn rate into another). A/B on 11 Dec,
            # body H, his commands, 6 runs each way: 9.8 step-backs of 23 before, 9.2 after: no difference.
            # The old gravity-only path and its temporary --imu-bias-mode switch were deleted the same day.
            gyro = tilt @ gyro
            quat = quat_mul(quat, quat_from_matrix(tilt.T))
        pos = [0.0] * len(JOINT_NAMES)
        vels = [0.0] * len(JOINT_NAMES)
        cur = [0.0] * len(JOINT_NAMES)
        for i, w in enumerate(self.wire_index):
            pos[w] = float(enc[i])
            vels[w] = float(vel[i])
            cur[w] = abs(float(torque[i])) * 100.0
        return {
            "positions": pos, "velocities": vels, "currents_ma": cur,
            "trunk_z": trunk[2], "trunk": trunk, "sim_time": sim_time,
            "imu": {"gyro": [float(v) for v in gyro],
                    "gravity": [float(v) for v in gravity],
                    "quat": [float(v) for v in quat]},
        }

    def slow_sensors(self) -> dict:
        return {"volts": round(self.vin_eff, 2), "temps_c": [NOMINAL_TEMP_C] * len(JOINT_NAMES)}

    def set_targets(self, wire_targets: list[float]) -> None:
        if len(wire_targets) != len(JOINT_NAMES):
            raise ValueError(f"expected {len(JOINT_NAMES)} targets, got {len(wire_targets)}")
        with self.lock:
            target = np.array([wire_targets[w] for w in self.wire_index], dtype=float)
            if self.clamp_targets:   # as the duck's driver does, before the servo sees the target
                bounded = np.clip(target, self.target_lo, self.target_hi)
                hit = bounded != target
                self.clamps_total += int(np.count_nonzero(hit))
                self.clamps_by_joint += hit.astype(int)
                target = bounded
            # the servo works in its own encoder frame: a calibration offset shifts where it goes
            self.commanded = target - self.encoder_offset

    def set_torque(self, on: bool) -> None:
        with self.lock:
            if on and not self.torque_on:
                self.commanded = self.encoder().copy()
                self.history = collections.deque([self.commanded.copy()] * (self.lag + 1), maxlen=self.lag + 1)
                self.bam.actuator.q_target_smooth = self.commanded.copy()
            self.torque_on = bool(on)


class Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        world: World = self.server.world
        args = world.args
        print("== daemon connected", flush=True)
        for raw in self.rfile:
            try:
                request = json.loads(raw)
                op = request.get("op")
                if op == "hello":
                    if request.get("protocol") != PROTOCOL:
                        raise ValueError(f"daemon protocol {request.get('protocol')} != {PROTOCOL}")
                    answer = {"protocol": PROTOCOL}
                elif op == "read":
                    if args.tick_loss and world.rng.random() < args.tick_loss:
                        time.sleep(args.tick_loss_ms / 1000.0)
                        self.server.late_reads += 1
                    answer = world.sensors()
                elif op == "write":
                    world.set_targets(request["targets"])
                    answer = {}
                elif op == "gain":
                    self.server.gain_requests += 1       # ignored: the HD-1910 keeps P from the contract
                    answer = {}
                elif op == "torque":
                    world.set_torque(bool(request["on"]))
                    answer = {}
                elif op == "slow":
                    answer = world.slow_sensors()
                elif op == "twin":
                    # test driver only (robotd never sends this): his hands and the bench knobs
                    with world.lock:
                        if "hold" in request:
                            world.trunk_held = bool(request["hold"])
                            world.held_trunk = world.data.qpos[world.trunk:world.trunk + 7].copy()
                        if "lift" in request:   # put the held trunk at a height (m), upright
                            world.held_trunk[2] = float(request["lift"])
                            world.held_trunk[3:7] = [1.0, 0.0, 0.0, 0.0]
                        if "push" in request:   # trunk velocity kick [vx, vy] m/s, world frame
                            vx, vy = request["push"]
                            world.data.qvel[world.trunk_dof] += vx
                            world.data.qvel[world.trunk_dof + 1] += vy
                            world.pushes += 1
                    if "vin" in request:
                        args.vin = float(request["vin"])
                    if "tick_loss" in request:
                        args.tick_loss = float(request["tick_loss"])
                    answer = {"trunk_held": world.trunk_held, "vin": args.vin, "tick_loss": args.tick_loss,
                              "trunk": [float(v) for v in world.data.qpos[world.trunk:world.trunk + 7]],
                              "sim_time": float(world.data.time), "lag_steps": world.lag}
                elif op == "tof":
                    answer = {"rows": 8, "cols": 8, "distance_mm": [0] * 64, "status": [255] * 64}
                else:
                    raise ValueError(f"unknown op {op!r}")
            except Exception as error:   # a bad frame must not take the simulator down
                answer = {"error": str(error)}
            self.wfile.write((json.dumps(answer) + "\n").encode())
            self.wfile.flush()
        print("== daemon disconnected", flush=True)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def run_physics(world: World, stop: threading.Event, status_path: Path | None) -> None:
    """Real time, like the robot: robotd's loop is wall-clock, so the world must keep pace."""
    batch = int(round(CONTROL_PERIOD / TIMESTEP))
    next_t = time.perf_counter()
    behind = 0
    started = time.perf_counter()
    last_status = 0.0
    while not stop.is_set():
        world.step(batch)
        next_t += CONTROL_PERIOD
        slack = next_t - time.perf_counter()
        if slack > 0:
            time.sleep(slack)
        elif slack < -0.2:
            behind += 1
            next_t = time.perf_counter()
        now = time.perf_counter()
        if status_path and now - last_status > 1.0:
            last_status = now
            wall = now - started
            status_path.write_text(json.dumps({
                "sim_time": world.data.time, "wall": wall,
                "realtime_factor": world.data.time / wall if wall > 0 else 0,
                "behind_resets": behind, "lag_steps": world.lag, "vin_eff": world.vin_eff,
                "torque_on": world.torque_on, "trunk_z": float(world.data.qpos[world.trunk + 2]),
                "clamp_targets": world.clamp_targets, "clamps_total": world.clamps_total,
                "clamps_by_joint": {n: int(c) for n, c in zip(world.joint_names, world.clamps_by_joint) if c},
            }))


def main() -> None:
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--scene", type=Path, required=True, help="microduck scene (scene_backlash.xml = the walk's training model)")
    p.add_argument("--bam-json", type=Path, required=True, help="HD-1910 BAM parameters (Luwu 1910_m6.json)")
    p.add_argument("--masses", type=Path, default=None, help="body_masses.json (his 823 g)")
    p.add_argument("--port", type=int, default=7801)
    p.add_argument("--kp", type=float, default=5.0, help="servo P (the duck: 5 from the walk contract)")
    p.add_argument("--vin", type=float, default=7.8, help="battery volts (7 Dec runs: 8.07 -> 7.70)")
    p.add_argument("--vin-drop-gain", type=float, default=0.1, help="sag V per N·m (training samples 0-0.2)")
    p.add_argument("--vin-min", type=float, default=7.0)
    p.add_argument("--lag", type=int, default=None, help="fixed actuation delay in 5 ms steps")
    p.add_argument("--lag-min", type=int, default=3)
    p.add_argument("--lag-max", type=int, default=6)
    p.add_argument("--tick-loss", type=float, default=0.0, help="fraction of reads answered late")
    p.add_argument("--tick-loss-ms", type=float, default=30.0)
    p.add_argument("--gyro-noise", type=float, default=0.0, help="gyro noise std, rad/s")
    p.add_argument("--gyro-bias", type=lambda s: [float(v) for v in s.split(",")], default=None,
                   help="INJECTED: steady turn-rate offset 'roll,pitch,yaw' in deg/s (his duck: -0.85,0.23,-0.08)")
    p.add_argument("--weak", action="append", default=[], help="INJECTED: JOINT=torque scale, e.g. right_knee=0.85")
    p.add_argument("--friction", action="append", default=[], help="INJECTED: JOINT=extra frictionloss N·m")
    p.add_argument("--offset", action="append", default=[], help="INJECTED: JOINT=encoder zero offset, degrees")
    p.add_argument("--com-shift-x", type=float, default=0.0, help="INJECTED: trunk COM shift, m, + = forward")
    p.add_argument("--com-shift-z", type=float, default=0.0, help="INJECTED: trunk COM shift, m, + = up")
    p.add_argument("--com-shift-y", type=float, default=0.0,
                   help="INJECTED: trunk COM shift sideways, m, + = left (added 2026-12-11 per Dhruv: does more "
                        "weight on the right leg explain the right knee's short push?)")
    p.add_argument("--imu-pitch-bias", type=float, default=0.0,
                   help="reported gravity tilted about trunk y, deg (+ = reads nose-down when level)")
    p.add_argument("--imu-roll-bias", type=float, default=0.0,
                   help="reported gravity tilted about trunk x, deg (+ = reads right-side-down when level)")
    p.add_argument("--clamp-targets", type=int, default=0,
                   help="1 = clamp every joint target to the joint's model limits before the servo, as the duck's "
                        "Feetech driver does (feetech.rs target_raw; 1,014 clamps in 180 s on 7 Dec). 0 = the twin "
                        "as it ran on 8 Dec (no clamp). Added 2026-12-11 per Dhruv")
    p.add_argument("--keyframe", default="HOME")
    p.add_argument("--hold", type=int, default=1, help="start with the trunk held (his hands), 1/0")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--status", type=Path, default=None, help="write a status json here every second")
    args = p.parse_args()

    world = World(args)
    print(f"== twin body: {args.scene.name}, {len(world.act_names)} HD-1910 servos (BAM {args.bam_json.name}), "
          f"P={args.kp:g}, vin={args.vin} V (sag {args.vin_drop_gain}/N·m, floor {args.vin_min}), "
          f"lag {world.lag} steps ({world.lag * TIMESTEP * 1000:.0f} ms), {world.mass_report}, "
          f"backlash joints {int((world.backlash_qpos >= 0).sum())}, tick loss {args.tick_loss:g}, "
          f"INJECTED {world.injected}, {world.com_report}, "
          f"target clamp {'ON (like the duck)' if world.clamp_targets else 'off'}", flush=True)
    server = Server(("127.0.0.1", args.port), Handler)
    server.world = world
    server.late_reads = 0
    server.gain_requests = 0
    stop = threading.Event()
    physics = threading.Thread(target=run_physics, args=(world, stop, args.status), daemon=True)
    physics.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        print(f"== stopped; late reads {server.late_reads}, ignored gain requests {server.gain_requests}", flush=True)


if __name__ == "__main__":
    main()
