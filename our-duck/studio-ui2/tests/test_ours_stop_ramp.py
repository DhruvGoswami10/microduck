"""Tests for the stop ramp (ours 2026-12-11 per Dhruv). Pure arithmetic, no duck needed.

    python3 -m unittest tests.test_ours_stop_ramp -v        (from the app folder)
"""
import importlib.util
import math
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "stop_ramp", Path(__file__).resolve().parents[1] / "studio" / "ours" / "stop_ramp.py")
stop_ramp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stop_ramp)
StopRamp = stop_ramp.StopRamp
DT = 0.04       # the pad backend's 25 Hz tick


def run(ramp, target, ticks, dt=DT):
    return [ramp.step(target, dt) for _ in range(ticks)]


class Stop(unittest.TestCase):
    def test_a_stop_from_full_speed_takes_half_a_second_not_one_tick(self):
        r = StopRamp(decel=0.6)
        self.assertEqual(r.step((0.3, 0.0, 0.0), DT), (0.3, 0.0, 0.0))            # speeding up: straight through
        out = run(r, (0.0, 0.0, 0.0), 20)
        speeds = [o[0] for o in out]
        self.assertAlmostEqual(speeds[0], 0.3 - 0.6 * DT, places=9)               # first tick: a small step down
        self.assertTrue(all(a >= b for a, b in zip(speeds, speeds[1:])), "speed went up during a stop")
        self.assertTrue(all(a - b <= 0.6 * DT + 1e-9 for a, b in zip([0.3] + speeds, speeds)), "dropped too fast")
        first_zero = next(i for i, v in enumerate(speeds) if v == 0.0)
        self.assertAlmostEqual((first_zero + 1) * DT, 0.5, delta=DT)               # 0.3 / 0.6 = 0.5 s
        self.assertEqual(out[-1], (0.0, 0.0, 0.0))
        self.assertFalse(r.easing((0.0, 0.0, 0.0)))

    def test_it_ends_on_an_exact_zero(self):
        r = StopRamp(decel=0.7)
        r.step((0.3, 0.0, 0.0), DT)
        out = run(r, (0.0, 0.0, 0.0), 40)
        self.assertEqual(out[-1], (0.0, 0.0, 0.0))
        self.assertTrue(all(v[0] >= 0.0 for v in out), "overshot below zero")

    def test_speeding_up_and_reversing_are_never_delayed(self):
        r = StopRamp()
        self.assertEqual(r.step((0.1, 0.0, 0.0), DT), (0.1, 0.0, 0.0))
        self.assertEqual(r.step((0.3, 0.0, 0.0), DT), (0.3, 0.0, 0.0))
        self.assertEqual(r.step((0.0, 0.0, 1.0), DT)[2], 1.0)                      # a turn starts at once
        self.assertEqual(r.step((0.0, 0.0, -1.0), DT)[2], -1.0)                    # a flip of side: at once

    def test_sideways_stop_keeps_its_direction_while_slowing(self):
        r = StopRamp(decel=0.6)
        r.step((0.3, -0.3, 0.0), DT)
        out = run(r, (0.0, 0.0, 0.0), 30)
        for vx, vy, _ in out:
            if vx or vy:
                self.assertAlmostEqual(vx, -vy, places=9)                          # still the same diagonal
        self.assertEqual(out[-1], (0.0, 0.0, 0.0))

    def test_slowing_to_a_lower_speed_is_eased_and_lands_on_it(self):
        r = StopRamp(decel=0.6)
        r.step((0.3, 0.0, 0.0), DT)
        out = run(r, (0.1, 0.0, 0.0), 20)
        self.assertGreater(out[0][0], 0.1)
        self.assertEqual(out[-1], (0.1, 0.0, 0.0))

    def test_turn_stop_is_eased(self):
        r = StopRamp(yaw_decel=3.0)
        r.step((0.0, 0.0, 1.0), DT)
        out = [o[2] for o in run(r, (0.0, 0.0, 0.0), 15)]
        self.assertAlmostEqual(out[0], 1.0 - 3.0 * DT, places=9)
        self.assertEqual(out[-1], 0.0)
        self.assertTrue(all(a >= b for a, b in zip(out, out[1:])))

    def test_a_new_command_during_the_ramp_wins_at_once_if_it_is_faster(self):
        r = StopRamp(decel=0.6)
        r.step((0.3, 0.0, 0.0), DT)
        run(r, (0.0, 0.0, 0.0), 3)                                                  # ramp under way (0.228)
        self.assertEqual(r.step((0.3, 0.0, 0.0), DT), (0.3, 0.0, 0.0))             # W pressed again
        r.reset()
        r.step((0.3, 0.0, 0.0), DT)
        run(r, (0.0, 0.0, 0.0), 3)
        back = r.step((-0.2, 0.0, 0.0), DT)                                         # S pressed mid-ramp
        self.assertLessEqual(back[0], 0.0, "kept walking forward after a backward command")

    def test_reset_forgets_the_motion(self):
        """Go limp / Stop / deadman: the caller sends zero itself and resets; nothing is ramped afterwards."""
        r = StopRamp()
        r.step((0.3, 0.0, 1.0), DT)
        r.reset()
        self.assertEqual(r.sent, (0.0, 0.0, 0.0))
        self.assertEqual(r.step((0.0, 0.0, 0.0), DT), (0.0, 0.0, 0.0))
        self.assertEqual(r.time_to_stop(), 0.0)

    def test_time_to_stop(self):
        r = StopRamp(decel=0.6, yaw_decel=3.0)
        r.step((0.3, 0.0, 0.3), DT)
        self.assertAlmostEqual(r.time_to_stop(), 0.5, places=6)

    def test_any_tick_length_gives_the_same_stop_time(self):
        for dt in (0.02, 0.04, 0.05, 0.1):
            r = StopRamp(decel=0.6)
            r.step((0.3, 0.0, 0.0), dt)
            n = 0
            while r.step((0.0, 0.0, 0.0), dt) != (0.0, 0.0, 0.0):
                n += 1
                self.assertLess(n, 200)
            self.assertAlmostEqual((n + 1) * dt, 0.5, delta=dt + 1e-9)

    def test_bad_settings_are_refused(self):
        with self.assertRaises(ValueError):
            StopRamp(decel=0)
        with self.assertRaises(ValueError):
            StopRamp(yaw_decel=-1)
        with self.assertRaises(ValueError):
            StopRamp().step((0.0, 0.0, 0.0), 0)


if __name__ == "__main__":
    unittest.main()
