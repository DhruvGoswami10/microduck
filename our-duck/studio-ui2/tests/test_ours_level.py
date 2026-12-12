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


# ── floor slope: stands facing different ways (added 2026-12-11 per Dhruv) ──────────────────────────────────
# The bug these guard: the 8 Dec Level check asked for three stands that agree within 0.7 deg. On a sloping
# floor three stands facing the SAME way agree perfectly and the slope would be written into the IMU as a mount
# error; and a pair turned right around (the way to cancel the slope) was refused as "disagreeing".
def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return [[1, 0, 0], [0, c, -s], [0, s, c]]


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]]


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def _mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _tv(A, v):                       # transpose(A) @ v
    return [sum(A[k][i] * v[k] for k in range(3)) for i in range(3)]


def reading(heading_deg, floor=(0.0, 0.0), mount=(0.0, 0.0)):
    """What the Level check would call the IMU error for one stand: a full 3-D model, independent of
    fit_facings' algebra. x forward, y left, z up; heading + = turned left; floor and mount tilts in degrees
    (about y, about x). Joints are at the model pose, so 'the legs explain' zero."""
    body = _mul(_mul(_ry(math.radians(floor[0])), _rx(math.radians(floor[1]))), _rz(math.radians(heading_deg)))
    g_body = _tv(body, [0.0, 0.0, -1.0])
    imu = _mul(_ry(math.radians(mount[0])), _rx(math.radians(mount[1])))
    return list(level.tilt_angles(_tv(imu, g_body)))


def stands_at(headings, floor=(0.0, 0.0), mount=(0.0, 0.0), start=37.0):
    return [{"bias": reading(h + start, floor, mount), "yaw_deg": level._wrap_deg(h + start)} for h in headings]


class FloorSlopeTest(unittest.TestCase):
    FLOOR = (0.6, -0.5)              # a floor sloping 0.78 deg
    MOUNT = (1.2, -1.0)              # the IMU error we want back

    def truth(self):
        return reading(0.0, mount=self.MOUNT)            # what a level floor would read

    def test_three_stands_the_same_way_on_a_slope_agree_and_are_wrong(self):
        """THE TRAP, shown with the old rule's own numbers: they agree, and the answer contains the floor."""
        rows = stands_at([0, 0, 0], self.FLOOR, self.MOUNT)
        spread = max(max(r["bias"][i] for r in rows) - min(r["bias"][i] for r in rows) for i in (0, 1))
        self.assertLess(spread, 0.01)                                             # "agree within 0.7 deg": yes
        wrong = math.hypot(rows[0]["bias"][0] - self.truth()[0], rows[0]["bias"][1] - self.truth()[1])
        self.assertGreater(wrong, 0.7)                                            # and off by the whole slope

    def test_same_way_stands_never_offer_a_fix(self):
        for n in (1, 3, 4, 6):
            res = level.fit_facings(stands_at([0] * n, self.FLOOR, self.MOUNT), current_mount=M)
            self.assertEqual(res["verdict"], "need_turn", n)
            self.assertNotIn("new_mount_wxyz", res)
            self.assertNotIn("bias_nose_down", res)
            self.assertIn("turned right around", res["say"])

    def test_turned_right_around_gives_the_imu_error_without_the_floor(self):
        for headings in ([0, 180, 0, 180], [0, 0, 180, 180], [0, 150, 10, 200], [0, 90, 180, 270], [0, 170, -170, 5]):
            res = level.fit_facings(stands_at(headings, self.FLOOR, self.MOUNT), current_mount=M)
            self.assertEqual(res["verdict"], "fix", (headings, res))
            self.assertAlmostEqual(res["bias_nose_down"], self.truth()[0], delta=0.03, msg=str(headings))
            self.assertAlmostEqual(res["bias_right_down"], self.truth()[1], delta=0.03, msg=str(headings))
            self.assertAlmostEqual(res["floor_slope_deg"], math.hypot(*self.FLOOR), delta=0.03, msg=str(headings))
            self.assertLess(res["leftover_max_deg"], 0.05)
            want = level.corrected_mount(res["bias_nose_down"], res["bias_right_down"], M)
            for a, b in zip(res["new_mount_wxyz"], want):      # the mount is made from the unrounded error
                self.assertAlmostEqual(a, b, delta=1e-4)

    def test_a_level_floor_is_reported_as_level(self):
        res = level.fit_facings(stands_at([0, 180, 0, 180], (0.0, 0.0), self.MOUNT))
        self.assertEqual(res["verdict"], "fix")
        self.assertLess(res["floor_slope_deg"], 0.05)
        self.assertIn("level within", res["say"])

    def test_small_error_on_a_slope_is_ok_not_a_fix(self):
        res = level.fit_facings(stands_at([0, 180, 0, 180], self.FLOOR, (0.3, 0.2)), current_mount=M)
        self.assertEqual(res["verdict"], "ok")
        self.assertNotIn("new_mount_wxyz", res)
        self.assertIn("slopes 0.8 deg", res["say"])

    def test_a_stand_that_does_not_fit_stops_the_fix_and_is_named(self):
        rows = stands_at([0, 180, 0, 180], self.FLOOR, self.MOUNT)
        rows[2]["bias"][0] += 2.5                          # third stand: a foot on something
        res = level.fit_facings(rows, current_mount=M)
        self.assertEqual(res["verdict"], "disagree")
        self.assertNotIn("new_mount_wxyz", res)
        # stands 1 and 3 face the same way: the fit cannot tell which of the two is wrong, so it names both
        self.assertEqual(res["disagree_stands"], [1, 3])
        self.assertIn("Stands 1 and 3", res["say"])
        three = stands_at([0, 180, 0, 180, 0], self.FLOOR, self.MOUNT)
        three[2]["bias"][0] += 2.5                         # with a third stand that way, the bad one stands out
        self.assertEqual(level.fit_facings(three)["disagree_stands"], [3])

    def test_too_small_a_turn_is_refused(self):
        res = level.fit_facings(stands_at([0, 20, 40, 10], self.FLOOR, self.MOUNT))
        self.assertEqual(res["verdict"], "need_turn")
        self.assertEqual(res["turn_deg"], 40.0)

    def test_heading_wraps_at_180(self):
        res = level.fit_facings(stands_at([0, 0, 180, 180], self.FLOOR, self.MOUNT, start=175.0))
        self.assertEqual(res["verdict"], "fix")
        self.assertAlmostEqual(res["turn_deg"], 180.0, delta=0.2)

    def test_stands_without_a_heading_are_counted_out_loud(self):
        rows = stands_at([0, 180, 0, 180], self.FLOOR, self.MOUNT) + [{"bias": [1.0, 1.0], "yaw_deg": None}]
        res = level.fit_facings(rows)
        self.assertEqual((res["used"], res["found"], res["no_heading"]), (4, 5, 1))

    def test_check_reports_each_stands_heading(self):
        row = FIX["rows"][0]
        frames = stand(row, 4.0)
        for f in frames:
            f["odom"] = {"yaw": math.radians(-170.0)}
        r = level.check(frames)["windows"][0]
        self.assertAlmostEqual(r["yaw_deg"], -170.0, places=1)
        self.assertIsNone(level.check(stand(row, 4.0))["windows"][0]["yaw_deg"])      # no odometry: says so


if __name__ == "__main__":
    unittest.main()
