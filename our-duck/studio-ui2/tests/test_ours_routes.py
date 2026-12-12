"""Our Duck server additions (added 2026-12-08 per Dhruv): stands agreement, live sampling, the routes' rules,
the hooks into the designer's files, and the bugs found on 8 Dec.
"""
import asyncio
import functools
import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path

from starlette.applications import Starlette

from studio import helper
from studio.ours import level, routes as ours
from studio.updates import Updates

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((Path(__file__).parent / "fixtures" / "ours-imu-mount-7dec.json").read_text(encoding="utf-8"))


def row(bias, at=None):
    return {"at": time.time() if at is None else at, "bias": list(bias), "measured": [0, 0], "expected": [0, 0]}


def lifted_stands(*biases):
    """Stands measured with a lift between each (what the watcher sees when he lifts the duck)."""
    s = ours.Stands()
    for b in biases:
        s.add(row(b))
        s.lifted = True
    return s


class StandsTest(unittest.TestCase):
    def test_needs_three(self):
        s = lifted_stands((1.2, 1.0), (1.3, 1.1))
        out = s.summary([1, 0, 0, 0])
        self.assertFalse(out["agreed"])
        self.assertIn("2 of 3", out["say"])

    def test_disagreeing_stands_give_no_fix(self):
        s = lifted_stands((1.2, 1.0), (2.2, 1.0), (1.3, 1.1))      # 1.0 deg apart: over the designer's 0.7
        out = s.summary([1, 0, 0, 0])
        self.assertFalse(out["agreed"])
        self.assertNotIn("new_mount_wxyz", out)

    def test_agreeing_stands_offer_the_fix(self):
        s = lifted_stands((1.2, 1.0), (1.4, 0.9), (1.3, 1.1))
        m = [0.7071067811865476, 0.0, 0.7071067811865476, 0.0]
        out = s.summary(m)
        self.assertTrue(out["agreed"])
        self.assertEqual(out["verdict"], "fix")
        self.assertAlmostEqual(out["bias_nose_down"], 1.3)
        self.assertAlmostEqual(out["bias_right_down"], 1.0)
        self.assertEqual(out["new_mount_wxyz"], [round(v, 9) for v in level.corrected_mount(1.3, 1.0, m)])

    def test_small_error_is_ok(self):
        s = lifted_stands((0.3, 0.4), (0.2, 0.5), (0.4, 0.3))
        out = s.summary([1, 0, 0, 0])
        self.assertEqual(out["verdict"], "ok")
        self.assertNotIn("new_mount_wxyz", out)

    def test_same_stand_three_times_does_not_agree(self):
        # 8 Dec review: three presses on one stand used to "agree" (last night's double-counted stand, again)
        s = ours.Stands()
        for b in ((1.2, 1.0), (1.2, 1.0), (1.2, 1.0)):
            s.add(row(b))                       # no lift seen in between
        out = s.summary([1, 0, 0, 0])
        self.assertFalse(out["agreed"])
        self.assertEqual([r["counted"] for r in out["stands"]], [True, False, False])
        self.assertIn("not lifted", out["stands"][1]["say"])

    def test_lift_frame(self):
        flat = {"safety": {"gravity": [0.02, 0.01, -1.0]}, "imu": {"gyro": [0.01, 0, 0]}}
        tipped = {"safety": {"gravity": [0.4, 0.0, -0.9]}, "imu": {"gyro": [0, 0, 0]}}
        spun = {"safety": {"gravity": [0.0, 0.0, -1.0]}, "imu": {"gyro": [0, 0, 2.0]}}
        self.assertFalse(ours.lifted_frame(flat))
        self.assertTrue(ours.lifted_frame(tipped))
        self.assertTrue(ours.lifted_frame(spun))

    def test_old_stands_drop_out(self):
        s = ours.Stands()
        s.add(row((1.0, 1.0), at=time.time() - ours.KEEP_S - 5))
        s.add(row((1.0, 1.0)))
        self.assertEqual(len(s.summary()["stands"]), 1)


class FakeSample:
    def __init__(self):
        self.value, self.at = None, None


class FakeRobotd:
    """Studio's Robotd as the sampler sees it: a state Sample that a 10 Hz stream refreshes."""
    def __init__(self, frames):
        self.state = FakeSample()
        self.force_subscribe = False
        self._wake_stream = asyncio.Event()
        self.frames, self.i, self.seen_force = frames, 0, False

    def tick(self):
        self.seen_force = self.seen_force or self.force_subscribe
        self.state.value = dict(self.frames[self.i % len(self.frames)], t=self.i * 0.1)
        self.state.at = self.i * 0.1 + 1
        self.i += 1


class MeasureTest(unittest.TestCase):
    def test_measure_keeps_the_stream_on_and_restores_it(self):
        r0 = FIX["rows"][2]
        frame = {"policy": "held", "joints": r0["joints15"], "safety": {"gravity": r0["gravity"]},
                 "imu": {"gyro": [0, 0, 0]}, "move": {"applied": [0, 0, 0]}}
        rd = FakeRobotd([frame])
        clock = {"t": 0.0}

        async def sleep(dt):
            clock["t"] += dt
            if round(clock["t"] / 0.05) % 2 == 0:
                rd.tick()

        frames = asyncio.run(ours.measure(rd, 6.0, sleep=sleep, clock=lambda: clock["t"]))
        self.assertTrue(rd.seen_force)
        self.assertFalse(rd.force_subscribe)
        self.assertGreater(len(frames), 50)
        res = level.check(frames)
        self.assertNotEqual(res["verdict"], "need_stand")

    def test_no_data_means_no_stand(self):
        rd = FakeRobotd([{}])
        clock = {"t": 0.0}

        async def sleep(dt):
            clock["t"] += dt

        frames = asyncio.run(ours.measure(rd, 3.0, sleep=sleep, clock=lambda: clock["t"]))
        self.assertEqual(frames, [])
        self.assertEqual(level.check(frames)["verdict"], "need_stand")


class WatchTest(unittest.TestCase):
    def test_watcher_marks_the_lift_and_releases_the_stream(self):
        tipped = {"safety": {"gravity": [0.5, 0.0, -0.85]}, "imu": {"gyro": [0, 0, 0]}}
        rd = FakeRobotd([{"safety": {"gravity": [0, 0, -1]}}] * 5 + [tipped])
        st = ours.Stands()
        st.lifted = False
        clock = {"t": 0.0}

        async def sleep(dt):
            clock["t"] += dt
            rd.tick()

        asyncio.run(ours.watch_lift(rd, st, seconds=30, sleep=sleep, clock=lambda: clock["t"]))
        self.assertTrue(st.lifted)
        self.assertFalse(rd.force_subscribe)

    def test_cancelled_watcher_does_not_switch_off_a_running_measurement(self):
        # the race the counter fixes: watcher started, then a new measurement starts and cancels it
        rd = FakeRobotd([{}])
        ours.hold_stream(rd, True)      # watcher
        ours.hold_stream(rd, True)      # measurement
        ours.hold_stream(rd, False)     # watcher cancelled
        self.assertTrue(rd.force_subscribe)
        ours.hold_stream(rd, False)     # measurement done
        self.assertFalse(rd.force_subscribe)


class RoutesTest(unittest.TestCase):
    def setUp(self):
        class Log:
            def info(self, *a, **k):
                pass
        self.sess = {"csrf": "tok"}
        self.routes = ours.routes(robotd=FakeRobotd([{}]), imu=None, log=Log(),
                                  session_of=lambda req: ("t", self.sess), origin_ok=lambda req: True, demo="demo text")
        self.by = {r.path: r for r in self.routes}

    def call(self, path, method="GET", query="", body=None, headers=None):
        app = Starlette(routes=self.routes)
        out = {}

        async def run():
            sent = []
            hdrs = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
            scope = {"type": "http", "method": method, "path": path, "query_string": query.encode(), "headers": hdrs,
                     "scheme": "http", "server": ("x", 80), "client": ("127.0.0.1", 1), "root_path": "", "http_version": "1.1"}
            payload = json.dumps(body).encode() if body is not None else b""

            async def receive():
                return {"type": "http.request", "body": payload, "more_body": False}

            async def send(m):
                sent.append(m)
            await app(scope, receive, send)
            out["status"] = next(m["status"] for m in sent if m["type"] == "http.response.start")
            out["body"] = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
        asyncio.run(run())
        return out

    def test_info_says_demo(self):
        r = self.call("/api/ours/info")
        self.assertEqual(r["status"], 200)
        self.assertEqual(json.loads(r["body"])["demo"], "demo text")

    def test_qr_only_web_addresses(self):
        self.assertEqual(self.call("/api/ours/qr.svg", query="text=javascript:alert(1)")["status"], 400)
        r = self.call("/api/ours/qr.svg", query="text=http%3A%2F%2F10.42.0.1%3A8000%2Fm")
        self.assertEqual(r["status"], 200)
        self.assertIn(b"<svg", r["body"])

    def test_writes_need_csrf(self):
        self.assertEqual(self.call("/api/ours/level/clear", method="POST", body={})["status"], 403)
        self.assertEqual(self.call("/api/ours/level/clear", method="POST", body={}, headers={"x-csrf": "tok"})["status"], 200)

    def test_stand_seconds_bounded(self):
        r = self.call("/api/ours/level/stand", method="POST", body={"seconds": 60}, headers={"x-csrf": "tok"})
        self.assertEqual(r["status"], 400)

    def test_login_needed(self):
        self.sess = None
        self.assertEqual(self.call("/api/ours/level")["status"], 401)


class HooksTest(unittest.TestCase):
    """Our hooks in the designer's files. An upstream merge must not drop them silently."""

    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_boot_runs_first_on_both_pages(self):
        self.assertTrue(self.read("web/app.js").startswith("import './ours/boot.js';"))
        self.assertTrue(self.read("web/m/app.js").startswith("import '../ours/boot.js';"))

    def test_vendor_exports_options(self):
        self.assertIn(",n as options};", self.read("web/vendor/preact-htm.module.js"))

    def test_our_css_loads_last(self):
        # ours 2026-12-08 per Dhruv (ui2): our sheets are ours.css plus ours/ui2/*.css; every one of them must come after
        # every designer sheet, so our overrides win ties. (The old check allowed only ours.css at the very end.)
        for page in ("web/index.html", "web/m.html"):
            html = self.read(page)
            self.assertIn('href="ours/ours.css"', html)
            sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
            ours = [i for i, h in enumerate(sheets) if h.startswith('ours/')]
            theirs = [i for i, h in enumerate(sheets) if not h.startswith('ours/') and not h.startswith('http')]
            self.assertTrue(ours)
            self.assertGreater(min(ours), max(theirs), f"{page}: a designer sheet loads after ours: {sheets}")

    def test_routes_before_static_mount(self):
        s = self.read("studio/app.py")
        self.assertLess(s.index("*ours_routes("), s.index('Mount("/", AppStatic('))

    def test_no_cdn_or_external_urls_in_our_web(self):
        for p in (ROOT / "web" / "ours").glob("*.*"):
            if p.suffix in (".js", ".css", ".html"):
                self.assertIsNone(re.search(r"https?://(?!www\.w3\.org)", p.read_text(encoding="utf-8")), p.name)


class MacDevRootTest(unittest.TestCase):
    """Bug 8 Dec: on a Mac /var is a symlink, so the update guard 'failed closed' and every command was refused
    as 'software update in progress'. With --dev-duck-root the guard reads the fake duck's files instead."""

    def test_dev_root_update_guard_is_idle(self):
        with tempfile.TemporaryDirectory() as d:
            u = Updates(native_state=functools.partial(helper.native_update_state, root=d))
            self.assertFalse(u.native_state().get("active"))

    def test_main_passes_dev_root_to_updates(self):
        s = (ROOT / "studio" / "__main__.py").read_text(encoding="utf-8")
        self.assertIn("functools.partial(_helper.native_update_state, root=a.dev_duck_root)", s)
        self.assertIn("updates=updates)", s)


if __name__ == "__main__":
    unittest.main()


class UpdateBlockTest(unittest.TestCase):
    """Our Duck refuses the update steps that would switch the designer's Studio release (it would not reach the
    running app). Only when installed on the duck (/opt/our-duck/...); checks and driver updates stay open."""

    def run_op(self, body, installed):
        from studio import updates as up

        class Req:
            method = "POST"
            url = type("U", (), {"path": "/api/updates"})()
            headers = {"x-csrf": "c"}

            async def stream(self):
                yield json.dumps(body).encode()

        class FakeUpdates:
            async def request(self, op, **kw):
                return {"ok": True, "op": op}

        orig = up.ours_installed
        up.ours_installed = lambda: installed
        try:
            return asyncio.run(up.handle(Req(), FakeUpdates(), {"csrf": "c"}, True, False, True))
        except up.UpdateError as e:
            return {"error": e.code, "status": e.status}
        finally:
            up.ours_installed = orig

    def test_installed_refuses_switching(self):
        for op in ({"op": "install"}, {"op": "rollback"}, {"op": "online", "version": "2026.12.9"}):
            self.assertEqual(self.run_op(op, True), {"error": "our_duck", "status": 409}, op)

    def test_installed_still_checks(self):
        self.assertEqual(self.run_op({"op": "check"}, True), {"ok": True, "op": "check"})

    def test_source_tree_unchanged(self):
        self.assertEqual(self.run_op({"op": "install"}, False), {"ok": True, "op": "install"})

    def test_detection_is_by_install_path(self):
        from studio import updates as up
        self.assertFalse(up.ours_installed())        # tests run from the source tree
