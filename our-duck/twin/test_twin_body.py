#!/usr/bin/env python3
"""Tests for twin_body.py's target clamp. Added 2026-12-11 per Dhruv.

Why: the real duck's Feetech driver clamps every joint target to the joint's limits before the servo sees it
(1,014 clamped targets in 180 s on 7 Dec). The twin had no such clamp, so the twin and the duck disagreed
whenever the walk asked a joint for more than its limit. `--clamp-targets 1` closes that gap.

    cd ~/our-duck/twin && ~/microduck-lab-gpu/microduck_rl-dhruv/.venv/bin/python -m unittest test_twin_body -v
(needs mujoco + bam: the training venv on the Spark)
"""
import argparse
import math
import os
import unittest
from pathlib import Path

import numpy as np

import twin_body

RL = Path(os.environ.get("MICRODUCK_RL", Path.home() / "microduck-lab-gpu" / "microduck_rl-dhruv"))
ROBOT = RL / "src" / "mjlab_microduck" / "robot"
HERE = Path(__file__).resolve().parent


def world(clamp: int, **extra):
    args = argparse.Namespace(
        scene=ROBOT / "microduck" / "scene_backlash.xml", bam_json=ROBOT / "hd1910" / "1910_m6.json",
        masses=HERE / "config" / "body_masses_823g.json", port=0, kp=5.0, vin=7.8, vin_drop_gain=0.1, vin_min=7.0,
        lag=6, lag_min=3, lag_max=6, tick_loss=0.0, tick_loss_ms=30.0, gyro_noise=0.0, weak=[], friction=[],
        offset=[], com_shift_x=0.0, com_shift_z=0.0, imu_pitch_bias=0.0, imu_roll_bias=0.0,
        clamp_targets=clamp, keyframe="HOME", hold=1, seed=0, status=None)
    for k, v in extra.items():
        setattr(args, k, v)
    return twin_body.World(args)


def wire(w, **deg):
    """A full wire-order target list at HOME, with the named joints set to the given degrees."""
    out = list(twin_body.HOME_POSE)
    for name, d in deg.items():
        out[twin_body.JOINT_NAMES.index(name)] = math.radians(d)
    return out


def commanded(w, name):
    i = w.joint_names.index(name)
    return math.degrees(w.commanded[i])


class TargetClamp(unittest.TestCase):
    def test_model_limits_are_the_ones_the_duck_reported(self):
        w = world(1)
        lim = {n: (round(math.degrees(lo)), round(math.degrees(hi)))
               for n, lo, hi in zip(w.joint_names, w.target_lo, w.target_hi)}
        self.assertEqual(lim["left_hip_roll"], (-22, 22))
        self.assertEqual(lim["right_hip_roll"], (-22, 22))
        self.assertEqual(lim["left_hip_yaw"], (-25, 30))
        self.assertEqual(lim["right_hip_yaw"], (-30, 25))
        self.assertEqual(lim["head_roll"], (-25, 25))
        self.assertEqual(lim["neck_pitch"], (-90, 60))
        self.assertEqual(lim["left_knee"], (-90, 90))

    def test_off_passes_targets_through_as_on_8_dec(self):
        w = world(0)
        w.set_targets(wire(w, left_hip_roll=-60.0, neck_pitch=85.0))
        self.assertAlmostEqual(commanded(w, "left_hip_roll"), -60.0, places=6)
        self.assertAlmostEqual(commanded(w, "neck_pitch"), 85.0, places=6)
        self.assertEqual(w.clamps_total, 0)

    def test_on_clamps_to_the_joint_limits_and_counts(self):
        w = world(1)
        w.set_targets(wire(w, left_hip_roll=-60.0, neck_pitch=85.0, right_knee=30.0))
        self.assertAlmostEqual(commanded(w, "left_hip_roll"), -22.0, places=4)
        self.assertAlmostEqual(commanded(w, "neck_pitch"), 60.0, places=4)
        self.assertAlmostEqual(commanded(w, "right_knee"), 30.0, places=6)      # inside its limit: untouched
        self.assertEqual(w.clamps_total, 2)
        by = dict(zip(w.joint_names, w.clamps_by_joint))
        self.assertEqual((by["left_hip_roll"], by["neck_pitch"], by["right_knee"]), (1, 1, 0))
        w.set_targets(wire(w, left_hip_roll=-60.0))
        self.assertEqual(w.clamps_total, 3)

    def test_a_target_exactly_at_the_limit_is_not_counted(self):
        """Uses the model's own limit value: the file stores -22 deg rounded to 6 decimals of a radian."""
        w = world(1)
        at_limit = math.degrees(w.target_lo[w.joint_names.index("left_hip_roll")])
        w.set_targets(wire(w, left_hip_roll=at_limit))
        self.assertEqual(w.clamps_total, 0)
        w.set_targets(wire(w, left_hip_roll=at_limit - 0.01))
        self.assertEqual(w.clamps_total, 1)

    def test_clamp_happens_before_the_encoder_offset(self):
        """The duck clamps the joint angle, then converts to raw with the calibration zero."""
        w = world(1, offset=["left_hip_roll=3"])
        w.set_targets(wire(w, left_hip_roll=-60.0))
        self.assertAlmostEqual(commanded(w, "left_hip_roll"), -22.0 - 3.0, places=4)


class SidewaysWeight(unittest.TestCase):
    """--com-shift-y (added 2026-12-11 per Dhruv): the trunk's centre of mass moves sideways, + = left."""

    def trunk_y(self, w):
        import mujoco
        bid = mujoco.mj_name2id(w.model, mujoco.mjtObj.mjOBJ_BODY, "trunk_base")
        probe = mujoco.MjData(w.model)
        mujoco.mj_forward(w.model, probe)
        return float(probe.xipos[bid][1]), float(probe.xipos[bid][0])

    def test_zero_is_the_8_dec_body(self):
        a, b = world(0), world(0, com_shift_y=0.0)
        self.assertEqual(self.trunk_y(a), self.trunk_y(b))
        self.assertEqual(b.com_report, "COM as modelled")

    def test_minus_moves_the_weight_to_the_right_and_only_sideways(self):
        base, right = world(0), world(0, com_shift_y=-0.02)
        (y0, x0), (y1, x1) = self.trunk_y(base), self.trunk_y(right)
        self.assertAlmostEqual(y1 - y0, -0.02, places=5)
        self.assertAlmostEqual(x1 - x0, 0.0, places=5)
        self.assertIn("y -2.0 cm", right.com_report)
        self.assertIn("INJECTED", right.com_report)


class ImuTilt(unittest.TestCase):
    """--imu-pitch-bias / --imu-roll-bias (fixed 2026-12-11 per Dhruv: gyro and orientation follow the tilt;
    before, only gravity was tilted and the reported orientation disagreed with the reported gravity)."""

    def sensors(self, **extra):
        w = world(0, **extra)
        return w, w.sensors()["imu"]

    def test_level_duck_reads_the_tilt_in_gravity_with_the_documented_signs(self):
        _, imu = self.sensors(imu_pitch_bias=2.0, imu_roll_bias=1.0)
        g = imu["gravity"]
        self.assertAlmostEqual(math.degrees(math.asin(g[0])), 2.0, places=2)       # + = nose-down
        self.assertAlmostEqual(math.degrees(math.asin(-g[1])), 1.0, places=2)      # + = right-side-down

    def test_same_gravity_as_the_8_dec_formula(self):
        """The rewrite must not change what gravity reads (the 8 Dec runs used this formula)."""
        a, b = math.radians(1.5), math.radians(0.7)
        g = np.array([0.0, 0.0, -1.0])
        g = np.array([g[0] * math.cos(a) - g[2] * math.sin(a), g[1], g[0] * math.sin(a) + g[2] * math.cos(a)])
        g = np.array([g[0], g[1] * math.cos(b) + g[2] * math.sin(b), -g[1] * math.sin(b) + g[2] * math.cos(b)])
        np.testing.assert_allclose(twin_body.imu_tilt_matrix(1.5, 0.7) @ np.array([0.0, 0.0, -1.0]), g, atol=1e-12)

    def test_reported_orientation_agrees_with_reported_gravity(self):
        """THE BUG: gravity worked out from the reported orientation must equal the reported gravity."""
        _, imu = self.sensors(imu_pitch_bias=2.0, imu_roll_bias=1.0)
        np.testing.assert_allclose(twin_body.gravity_in_trunk(np.array(imu["quat"])), imu["gravity"], atol=1e-6)

    def test_turn_rates_are_tilted_too(self):
        w = world(0, imu_pitch_bias=10.0)
        w.data.qvel[w.trunk_dof + 3:w.trunk_dof + 6] = [0.0, 0.0, 1.0]                # pure yaw rate
        gyro = w.sensors()["imu"]["gyro"]
        self.assertAlmostEqual(gyro[2], math.cos(math.radians(10.0)), places=4)
        self.assertAlmostEqual(abs(gyro[0]), math.sin(math.radians(10.0)), places=4)   # some of it shows as roll rate

    def test_no_tilt_reports_the_trunk_frame_untouched(self):
        w, imu = self.sensors()
        np.testing.assert_allclose(imu["gravity"], twin_body.gravity_in_trunk(np.array(imu["quat"])), atol=1e-9)
        self.assertEqual(w.injected.get("imu_bias_deg"), None)


class GyroBias(unittest.TestCase):
    """--gyro-bias (added 2026-12-11 per Dhruv): his duck's turn-rate sensor reads roll -0.85 deg/s while still."""

    def test_still_duck_reports_exactly_the_offset(self):
        w = world(0, gyro_bias=[-0.85, 0.23, -0.08])
        gyro = w.sensors()["imu"]["gyro"]
        for got, want in zip(gyro, (-0.85, 0.23, -0.08)):
            self.assertAlmostEqual(math.degrees(got), want, places=6)
        self.assertEqual(w.injected["gyro_bias_deg_s"], [-0.85, 0.23, -0.08])

    def test_it_adds_to_real_turning_and_leaves_gravity_alone(self):
        a, b = world(0), world(0, gyro_bias=[-0.85, 0.0, 0.0])
        for w in (a, b):
            w.data.qvel[w.trunk_dof + 3:w.trunk_dof + 6] = [0.2, 0.0, 0.0]
        ga, gb = a.sensors()["imu"], b.sensors()["imu"]
        self.assertAlmostEqual(gb["gyro"][0] - ga["gyro"][0], math.radians(-0.85), places=9)
        self.assertEqual(ga["gravity"], gb["gravity"])

    def test_none_changes_nothing(self):
        self.assertEqual(world(0).sensors()["imu"], world(0, gyro_bias=None).sensors()["imu"])
        self.assertNotIn("gyro_bias_deg_s", world(0).injected)


if __name__ == "__main__":
    unittest.main()
