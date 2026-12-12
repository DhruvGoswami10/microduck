"""Our Duck additions to Studio's web server (added 2026-12-08 per Dhruv: "our version" of the duck).

Everything here only READS the duck. Writing a corrected IMU mount is not done here or from our page (8 Dec: the
write path, Studio's checklist step 3, rewrites the whole calibration file and restarts robotd; it is done together,
with the duck held, until it is proven on the real duck).

  GET  /api/ours/info                 which build this is, demo or real duck (for the page's banner)
  GET  /api/ours/qr.svg?text=URL      QR code for "open on your phone" (only http(s) addresses on this duck)
  GET  /api/ours/level                the stands measured so far + whether they agree
  POST /api/ours/level/stand          measure one still stand now ({"seconds": 3-15}, default 6)
  POST /api/ours/level/clear          forget the stands
Same login and CSRF rules as Studio's own endpoints.
"""
import asyncio
import io
import math
import time
from urllib.parse import urlsplit

from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from . import level

BASE = {"studio": "2026.12.3", "source_revision": "9b4accc967e1d7b90bee81684221356a2c105801"}
OURS_VERSION = "2026.12.8-ours.1"
AGREE_DEG = 0.7          # the designer's rule: stands must agree within 0.7 deg before the mount is trusted
LIFT_TILT_DEG = 15.0     # a stand only counts if the duck was lifted (tilted this much, or spun) since the last one
LIFT_GYRO = 1.5          # rad/s; otherwise three presses on one stand would "agree" (8 Dec review)
WATCH_S = 120            # how long we watch for the lift after a stand (short: the stream costs robotd CPU, and heat)
NEED_STANDS = 3
KEEP_S = 30 * 60         # stands older than 30 min are dropped (the duck may have been bumped since)
NO_STORE = {"Cache-Control": "no-store"}


class Stands:
    """Still stands measured on this duck since Studio started (memory only). A stand counts towards agreement
    only if the duck was lifted between it and the previous counted stand (`lifted` is set by the watcher)."""

    def __init__(self):
        self.rows = []
        self.lifted = True       # the first stand needs no lift before it

    def add(self, row):
        row["counted"] = bool(self.lifted)
        if not row["counted"]:
            row["say"] = "Not counted: the duck was not lifted since the last stand. Lift it, put it down, check again."
        self.rows.append(row)
        self.lifted = False
        self.prune()

    def prune(self, now=None):
        now = time.time() if now is None else now
        self.rows = [r for r in self.rows if now - r["at"] <= KEEP_S][-10:]

    def clear(self):
        self.rows = []
        self.lifted = True

    def summary(self, current_mount=None):
        self.prune()
        good = [r for r in self.rows if r.get("bias") and r.get("counted", True)]
        out = {"stands": self.rows, "need": NEED_STANDS, "agree_deg": AGREE_DEG, "agreed": False}
        if len(good) < NEED_STANDS:
            out["say"] = f"{len(good)} of {NEED_STANDS} stands. Lift the duck, put it down again, hands off, check again."
            return out
        last = good[-NEED_STANDS:]
        spread_p = max(r["bias"][0] for r in last) - min(r["bias"][0] for r in last)
        spread_r = max(r["bias"][1] for r in last) - min(r["bias"][1] for r in last)
        out["spread"] = [round(spread_p, 2), round(spread_r, 2)]
        if max(spread_p, spread_r) > AGREE_DEG:
            out["say"] = (f"The last {NEED_STANDS} stands disagree by {max(spread_p, spread_r):.1f} deg "
                          f"(must be within {AGREE_DEG} deg). Check the floor is flat and the duck is still, "
                          "then measure again. Nothing to fix until they agree.")
            return out
        bp = sorted(r["bias"][0] for r in last)[1]
        br = sorted(r["bias"][1] for r in last)[1]
        size = math.hypot(bp, br)
        out.update(agreed=True, bias_nose_down=round(bp, 2), bias_right_down=round(br, 2), size_deg=round(size, 2))
        if size <= level.OK_DEG:
            out.update(verdict="ok", say=f"IMU level within {level.OK_DEG:.0f} deg on {NEED_STANDS} stands: nothing to fix.")
        else:
            out.update(verdict="fix", say=(f"IMU reads {bp:+.1f} deg nose-down and {br:+.1f} deg right-down more than the "
                                           "legs explain, on 3 stands that agree. Writing the corrected mount is a "
                                           "step we do together, with the duck held: robotd checks it itself."))
            if current_mount and len(current_mount) == 4:
                out["current_mount_wxyz"] = [float(v) for v in current_mount]
                out["new_mount_wxyz"] = [round(v, 9) for v in level.corrected_mount(bp, br, current_mount)]
        return out


def _mount_of(imu):
    """(source, quat) robotd uses now, from Studio's IMU view."""
    try:
        view = imu.view() if imu is not None else {}
    except Exception:  # noqa: BLE001
        return None, None
    m = view.get("mount") if isinstance(view.get("mount"), dict) else {}
    q = m.get("quat")
    if not (isinstance(q, list) and len(q) == 4):
        q = None
    return view.get("source"), q


def hold_stream(robotd, on):
    """Keep Studio's live state stream on while we sample. A counter, not save/restore: the lift watcher and a
    measurement overlap when a new stand starts (cancelling the watcher must not switch the stream off under the
    measurement). Studio itself never writes force_subscribe; we are its only writer."""
    n = getattr(robotd, "_ours_stream_holds", 0) + (1 if on else -1)
    robotd._ours_stream_holds = max(0, n)
    robotd.force_subscribe = robotd._ours_stream_holds > 0
    wake = getattr(robotd, "_wake_stream", None)
    if on and wake is not None:
        wake.set()


def lifted_frame(p):
    """True when this robot.state frame shows the duck lifted or turned by hand (tilted or spinning)."""
    s = p.get("safety") or {}
    g = s.get("gravity")
    if g and len(g) == 3:
        n = math.sqrt(sum(c * c for c in g)) or 1.0
        if math.degrees(math.acos(max(-1.0, min(1.0, -g[2] / n)))) >= LIFT_TILT_DEG:
            return True
    gyro = (p.get("imu") or {}).get("gyro")
    return bool(gyro) and math.sqrt(sum(v * v for v in gyro)) >= LIFT_GYRO


async def watch_lift(robotd, stands, seconds=WATCH_S, sleep=asyncio.sleep, clock=time.monotonic):
    """After a stand: watch the live state until the duck is lifted (then the next stand may count) or time runs out."""
    hold_stream(robotd, True)
    last_at = None
    try:
        end = clock() + seconds
        while clock() < end and not stands.lifted:
            s = robotd.state
            if s.at is not None and s.at != last_at and isinstance(s.value, dict):
                last_at = s.at
                if lifted_frame(s.value):
                    stands.lifted = True
                    break
            await sleep(0.1)
    finally:
        hold_stream(robotd, False)


async def measure(robotd, seconds, sleep=asyncio.sleep, clock=time.monotonic):
    """Collect robot.state frames for `seconds` (Studio's 10 Hz stream), keeping the stream on meanwhile."""
    frames, last_at = [], None
    hold_stream(robotd, True)
    try:
        end = clock() + seconds
        while clock() < end:
            s = robotd.state
            if s.at is not None and s.at != last_at and isinstance(s.value, dict):
                last_at = s.at
                f = level.small_frame(s.value)
                if f is not None:
                    frames.append(f)
            await sleep(0.05)
    finally:
        hold_stream(robotd, False)
    return frames


def routes(*, robotd, imu, session_of, origin_ok, log, demo=None):
    stands = Stands()
    watcher = {"task": None}

    def stop_watch():
        t = watcher["task"]
        if t is not None and not t.done():
            t.cancel()
        watcher["task"] = None

    def need_session(request, write=False):
        _, sess = session_of(request)
        if not sess:
            return None, JSONResponse({"ok": False, "error": "Log in first"}, status_code=401, headers=NO_STORE)
        if write and (not origin_ok(request) or request.headers.get("x-csrf") != sess["csrf"]):
            return None, JSONResponse({"ok": False, "error": "Request check failed: reload the page"}, status_code=403,
                                      headers=NO_STORE)
        return sess, None

    async def info(request):
        return JSONResponse({"ok": True, "ours": OURS_VERSION, "base": BASE, "demo": demo}, headers=NO_STORE)

    async def qr(request):
        _, err = need_session(request)
        if err:
            return err
        text = request.query_params.get("text", "")
        u = urlsplit(text)
        if u.scheme not in ("http", "https") or not u.netloc or len(text) > 300:
            return JSONResponse({"ok": False, "error": "Only a web address on this duck"}, status_code=400, headers=NO_STORE)
        import segno
        buf = io.BytesIO()
        segno.make(text, error="m").save(buf, kind="svg", scale=6, border=2, dark="#111111", light="#ffffff")
        return Response(buf.getvalue(), media_type="image/svg+xml", headers=NO_STORE)

    async def level_get(request):
        _, err = need_session(request)
        if err:
            return err
        _, q = _mount_of(imu)
        return JSONResponse({"ok": True, **stands.summary(q)}, headers=NO_STORE)

    async def level_stand(request):
        _, err = need_session(request, write=True)
        if err:
            return err
        try:
            body = await request.json()
        except ValueError:
            body = {}
        seconds = body.get("seconds", 6) if isinstance(body, dict) else 6
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or not 3 <= seconds <= 15:
            return JSONResponse({"ok": False, "error": "seconds must be 3-15"}, status_code=400, headers=NO_STORE)
        stop_watch()
        frames = await measure(robotd, float(seconds))
        res = level.check(frames)
        row = {"at": time.time(), "frames": len(frames), "still_s": res.get("still_s", 0.0),
               "verdict": res.get("verdict")}
        if res.get("verdict") == "need_stand":
            row["say"] = ("Not a still stand: the duck must stand (HOME or walk with no command), hands off, on a flat "
                          f"floor, for {int(seconds)} s." if frames else
                          "No live data from robotd: is the duck on and standing?")
        else:
            row["bias"] = [res["bias_nose_down"], res["bias_right_down"]]
            w = max(res["windows"], key=lambda r: r["span_s"])
            row.update(measured=w["measured"], expected=w["expected"], feet_disagree_deg=w["feet_disagree_deg"])
            stands.add(row)
            watcher["task"] = asyncio.create_task(watch_lift(robotd, stands))
        log.info("Level check: one stand measured", cat="IMU", ctx={k: v for k, v in row.items() if k != "say"})
        _, q = _mount_of(imu)
        return JSONResponse({"ok": True, "stand": row, **stands.summary(q)}, headers=NO_STORE)

    async def level_clear(request):
        _, err = need_session(request, write=True)
        if err:
            return err
        stop_watch()
        stands.clear()
        return JSONResponse({"ok": True, **stands.summary()}, headers=NO_STORE)

    return [
        Route("/api/ours/info", info),
        Route("/api/ours/qr.svg", qr),
        Route("/api/ours/level", level_get),
        Route("/api/ours/level/stand", level_stand, methods=["POST"]),
        Route("/api/ours/level/clear", level_clear, methods=["POST"]),
    ]
