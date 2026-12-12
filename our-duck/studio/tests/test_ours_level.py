"""Level check (studio/ours/level.py) against the MuJoCo original (added 2026-12-08 per Dhruv; moved from
duckhub's tests/test_level.py, which was deleted with duckhub).

Fixture: twin/imu_mount_check.py on his 7 Dec recordings, computed WITH mujoco on the Spark. The pure-Python
kinematics must give the same expected tilt, the same per-window bias and the same verdict; the quaternion fix
must reproduce the designer's own 12 Oct example.
"""
import json
import math
import unittest
from pathlib import Path

from studio.ours import level

FIX = json.loads((Path(__file__).parent / "fixtures" / "ours-imu-mount-7dec.json").read_text(encoding="utf-8"))
M = [0.7071067811865476, 0.0, 0.7071067811865476, 0.0]          # robotd's default HD-1910 mount


def rot(q, v):
    r = level._qmul(level._qmul(tuple(q), (0.0,) + tuple(v)), (q[0], -q[1], -q[2], -q[3]))
    return r[1:]


def stand(row, seconds, policy="held", gyro=0.0):
    return [{"t": k * 0.02, "policy": policy, "joints": row["joints15"],
             "safety": {"gravity": row["gravity"], "limp": False, "fallen": False},
             "imu": {"gyro": [gyro, 0.0, 0.0]}, "move": {"applied": [0, 0, 0]}} for k in range(int(seconds * 50))]


class OursLevelTest(unittest.TestCase):
    def test_stand_keyframe_reads_level(self):
        s = level.expected_tilt([level.kinematics()["stand_joints"].get(n, 0.0) for n in level.ORDER15])
        self.assertTrue(all(abs(a) < 0.01 for e in s for a in e), s)

    def test_expected_tilt_matches_mujoco(self):
        worst = 0.0
        for r in FIX["rows"]:
            for g, m in zip(level.expected_tilt(r["joints15"]), r["expected_per_foot"]):
                worst = max(worst, abs(g[0] - m[0]), abs(g[1] - m[1]))
        self.assertLess(worst, 0.01)

    def test_measured_tilt_matches_script(self):
        worst = max(max(abs(a - b) for a, b in zip(level.tilt_angles(r["gravity"]), r["measured"])) for r in FIX["rows"])
        self.assertLess(worst, 0.006)

    def test_designer_example_mount(self):
        q = level.corrected_mount(8.54, 1.78, [0.5, 0.5, 0.5, 0.5])
        want = [0.454164155, 0.544101455, 0.527409117, 0.468538313]
        self.assertLess(max(abs(a - b) for a, b in zip(q, want)), 2e-4, q)

    def test_fix_reads_level_afterwards(self):
        dp, dr = 1.2, 1.0
        gx, gy = math.sin(math.radians(dp)), -math.sin(math.radians(dr))
        g_old = (gx, gy, -math.sqrt(1 - gx * gx - gy * gy))
        g_sensor = rot((M[0], -M[1], -M[2], -M[3]), g_old)
        after = level.tilt_angles(rot(level.corrected_mount(dp, dr, M), g_sensor))
        self.assertLess(abs(after[0]), 0.05)
        self.assertLess(abs(after[1]), 0.05)

    def test_his_day_verdict(self):
        frames, t = [], 0.0
        for r in FIX["rows"]:
            for _ in range(60):
                frames.append({"t": t, "policy": "held", "joints": r["joints15"],
                               "safety": {"gravity": r["gravity"], "limp": False, "fallen": False},
                               "imu": {"gyro": [0.0, 0.0, 0.0]}, "move": {"applied": [0, 0, 0]}})
                t += 0.02
            frames.append({"t": t, "policy": "walk", "joints": r["joints15"],
                           "safety": {"gravity": r["gravity"], "limp": True, "fallen": False}, "imu": {"gyro": [0, 0, 0]}})
            t += 0.02
        res = level.check(frames, current_mount=M)
        self.assertEqual(res["found"], len(FIX["rows"]))
        self.assertAlmostEqual(res["bias_nose_down"], 1.16, delta=0.02)
        self.assertAlmostEqual(res["bias_right_down"], 1.03, delta=0.02)
        self.assertEqual(res["verdict"], "recalibrate_soon")
        self.assertEqual(len(res["new_mount_wxyz"]), 4)

    def test_moving_duck_asks_for_still_stand(self):
        self.assertEqual(level.check(stand(FIX["rows"][2], 4, gyro=0.5))["verdict"], "need_stand")

    def test_one_long_stand_is_enough_short_is_not(self):
        r0 = FIX["rows"][2]
        one = level.check(stand(r0, 4))
        self.assertNotEqual(one["verdict"], "need_stand")
        self.assertEqual(one["used"], 1)
        self.assertEqual(level.check(stand(r0, 2))["verdict"], "need_stand")

    def test_find_mount(self):
        self.assertEqual(level.find_mount({"bus": {"calibration": {"calibration": {"imu_mount_quat": M}}}}), M)


if __name__ == "__main__":
    unittest.main()
