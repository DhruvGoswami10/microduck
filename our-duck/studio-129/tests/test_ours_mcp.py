"""Our Duck MCP server (ours-mcp/duck_mcp.py, added 2026-12-08 per Dhruv): tool list, the read-only rule, and
that go-limp goes through Studio's own command path. A fake Studio stands in for the duck.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ours-mcp"))
import duck_mcp  # noqa: E402
from studio_client import StudioError  # noqa: E402

STATE = {"t": "state", "robotd_ok": True, "mode": "motion", "phase": "control", "posture": "holding",
         "battery": {"pct": 59, "volts": 7.6, "warn": False, "low_volt": False}, "cpu": {"c": 81.0, "hot": True, "throttled": False},
         "loop": {"hz": 49.96, "missed": 12}, "servos": {"online": 15, "total": 15, "hottest": {"name": "mouth", "c": 44.0}, "stale": []},
         "imu": {"status": "ok", "source": "lsm6dsv16x"}, "tilt_deg": 1.234, "estop": {"state": "ready"},
         "todo": [{"key": "cpu", "level": "warn"}], "onboarding": {"rows": [{"n": 1, "key": "servo", "title": "zero", "state": "ok"}]},
         "duck": {"ours_demo": None}}


class FakeStudio:
    def __init__(self):
        self.calls = []

    def state(self, wait=6.0):
        self.calls.append(("state",))
        return STATE

    def get(self, path):
        self.calls.append(("get", path))
        return {"ok": True, "items": [1, 2, 3]} if path.startswith("/api/logs") else {"ok": True, "stands": []}

    def post(self, path, body=None):
        self.calls.append(("post", path, body))
        return {"ok": True}

    def command(self, name, args=None, wait=10.0):
        self.calls.append(("cmd", name, args))
        return {"t": "result", "ok": True, "reason": None}


def call(srv, name, args=None, mid=1):
    return srv.handle({"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {"name": name, "arguments": args or {}}})


class McpTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeStudio()
        self.srv = duck_mcp.Server(self.fake)

    def test_tools_are_read_only_plus_go_limp(self):
        names = {t["name"] for t in self.srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]}
        self.assertEqual(names, {"duck_status", "duck_state", "duck_logs", "duck_level", "duck_level_measure", "duck_relax"})
        self.assertFalse(any("drive" in n or "move" in n or "walk" in n for n in names))

    def test_status_summary(self):
        r = call(self.srv, "duck_status")["result"]
        self.assertFalse(r["isError"])
        self.assertIn('"board_hot": true', r["content"][0]["text"])
        self.assertIn('"loop_hz": 50.0', r["content"][0]["text"])

    def test_relax_uses_studio_command(self):
        call(self.srv, "duck_relax")
        self.assertIn(("cmd", "relax", None), self.fake.calls)

    def test_level_measure_bounds(self):
        r = call(self.srv, "duck_level_measure", {"seconds": 30})["result"]
        self.assertTrue(r["isError"])
        call(self.srv, "duck_level_measure", {"seconds": 6})
        self.assertIn(("post", "/api/ours/level/stand", {"seconds": 6.0}), self.fake.calls)

    def test_unknown_tool_is_an_error_not_a_crash(self):
        self.assertTrue(call(self.srv, "duck_drive", {"vx": 0.3})["result"]["isError"])

    def test_studio_errors_reach_the_agent(self):
        class Down(FakeStudio):
            def state(self, wait=6.0):
                raise StudioError("Can't reach Studio")
        r = call(duck_mcp.Server(Down()), "duck_status")["result"]
        self.assertTrue(r["isError"])
        self.assertIn("Can't reach", r["content"][0]["text"])

    def test_notifications_get_no_reply(self):
        self.assertIsNone(self.srv.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))


if __name__ == "__main__":
    unittest.main()
