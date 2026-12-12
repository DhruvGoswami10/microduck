#!/usr/bin/env python3
"""Tests for duck_metrics.py's stop detection. Added 2026-12-11 per Dhruv with the bug they guard:
a stop was recognised only when the LAST driven frame still asked for more than 0.05 m/s, so every eased
(ramped) stop was dropped and a whole stop-ramp run scored as "no stops".

    python3 -m unittest test_duck_metrics -v        (pure Python; run it next to duck_metrics.py)
"""
import json
import tempfile
import unittest
from pathlib import Path

import duck_metrics

HZ = 32


def frame(t, cmd, x=0.0):
    return {"jsonrpc": "2.0", "method": "robot.state", "params": {
        "t": t, "policy": "walk", "move": {"requested": list(cmd), "applied": list(cmd)},
        "safety": {"gravity": [0.0, 0.0, -1.0], "fallen": False, "limp": False},
        "odom": {"position": [x, 0.0, 0.12], "yaw": 0.0},
        "joints": [0.0] * 15, "targets": [0.0] * 15, "imu": {"gyro": [0.0, 0.0, 0.0]}, "loop": {"hz": 50, "missed": 0}}}


def recording(schedule, back_after_stop=0.0):
    """schedule: list of (seconds, cmd or 'ramp'). 'ramp' eases the last command to zero over 0.5 s.
    back_after_stop: metres the duck drifts back in the 2 s after each stop (to check step-backs)."""
    t, x, last, lines = 0.0, 0.0, (0.0, 0.0, 0.0), []
    since_stop = None
    for seconds, cmd in schedule:
        n = int(seconds * HZ)
        for k in range(n):
            if cmd == "ramp":
                f = max(0.0, 1.0 - (k + 1) / n)
                c = tuple(v * f for v in last)
            else:
                c = cmd
            if any(abs(v) > 0.01 for v in c):
                x += c[0] / HZ
                since_stop = None
            else:
                since_stop = 0.0 if since_stop is None else since_stop + 1.0 / HZ
                if since_stop < 2.0:
                    x -= back_after_stop / (2.0 * HZ)
            lines.append(json.dumps(frame(t, c, x)))
            t += 1.0 / HZ
        if cmd != "ramp":
            last = cmd
    return "\n".join(lines) + "\n"


def score(text):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "run.jsonl"
        p.write_text(text)
        return duck_metrics.metrics(str(p))


W = (0.3, 0.0, 0.0)
E = (0.0, 0.0, -1.0)
Q = (0.0, 0.0, 1.0)
REST = (4.0, (0.0, 0.0, 0.0))


class Stops(unittest.TestCase):
    def test_snapped_stops_are_counted_as_before(self):
        m = score(recording([REST, (2.0, W), REST, (2.0, W), REST]))
        self.assertEqual(m["stops"], 2)
        self.assertEqual(m["stop_stepped_back"], "0/2")

    def test_eased_stops_are_counted_too(self):
        """THE BUG: the old rule counted 0 stops here."""
        m = score(recording([REST, (2.0, W), (0.5, "ramp"), REST, (2.0, W), (0.5, "ramp"), REST]))
        self.assertEqual(m["stops"], 2)

    def test_a_step_back_after_an_eased_stop_is_seen(self):
        m = score(recording([REST, (2.0, W), (0.5, "ramp"), REST, (2.0, W), (0.5, "ramp"), REST], back_after_stop=0.05))
        self.assertEqual(m["stop_stepped_back"], "2/2")

    def test_a_creep_that_never_walked_is_not_a_forward_stop(self):
        m = score(recording([REST, (2.0, (0.03, 0.0, 0.0)), REST]))
        self.assertEqual(m["stops"], 0)

    def test_turn_stops_snapped_and_eased_pick_the_right_side(self):
        m = score(recording([REST, (1.5, E), REST, (1.5, Q), (0.4, "ramp"), REST, (1.5, E), (0.4, "ramp"), REST]))
        self.assertEqual(m.get("afterturn_E_n"), 2)
        self.assertEqual(m.get("afterturn_Q_n"), 1)

    def test_walking_while_turning_is_not_a_turn_in_place(self):
        m = score(recording([REST, (1.5, (0.3, 0.0, -1.0)), REST]))
        self.assertIsNone(m.get("afterturn_E_n"))
        self.assertEqual(m["stops"], 1)


if __name__ == "__main__":
    unittest.main()
