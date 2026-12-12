#!/usr/bin/env python3
"""Tests for the floor-baseline logger and checker, against a fake robotd on a local unix socket.

Added 2026-12-07 per Dhruv. Run: python3 test_logger.py   (prints PASS/FAIL per check, exit 1 on any FAIL)
The fake speaks the protocol as read from robotd's source (11 Oct clone) and Studio's rpc.py
(newline-delimited JSON-RPC, robot.subscribe -> robot.state notifications). It proves our own code,
not robotd 0.15.1: the first 10 s on the real duck (./record.sh check) is the real test.
"""
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_log  # noqa: E402

FAILS = []


def ok(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILS.append(name)


def line(obj):
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode()


def fake_robotd(path, pitch_deg=-6.0, pause_at_s=None, pause_s=0.0, fall_at_s=None):
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(path)
    srv.listen(4)

    def handle(conn):
        req = json.loads(conn.makefile("rb").readline())
        hz = req["params"]["hz"]
        conn.sendall(line({"jsonrpc": "2.0", "id": req["id"], "result": {"accepted": True, "walk": "fake-walk"}}))
        gx, gz = math.sin(math.radians(pitch_deg)), -math.cos(math.radians(pitch_deg))
        t, paused = 100.0, False
        while True:
            if pause_at_s is not None and not paused and t - 100.0 >= pause_at_s:
                time.sleep(pause_s)
                t += pause_s
                paused = True
            fallen = fall_at_s is not None and fall_at_s <= t - 100.0 < fall_at_s + 0.5
            frame = {"jsonrpc": "2.0", "method": "robot.state", "params": {
                "t": t, "policy": "walk",
                "safety": {"fallen": fallen, "limp": False, "gravity": [gx, 0.0, gz]},
                "control_loop": {"hz": 50.0, "missed": int((t - 100.0) * 0.5)},
                "movement": {"requested": [0.1, 0.0, 0.0], "applied": [0.1, 0.0, 0.0], "limited_by": []},
                "odom": {"position": [0.1 * (t - 100.0), 0.0], "yaw": 0.0},
                "imu": {"gyro": [0, 0, 0], "quat": [1, 0, 0, 0]},
                "joints": [0.0] * 14, "targets": [0.0] * 14}}
            try:
                conn.sendall(line(frame))
            except OSError:
                return
            t += 1.0 / hz
            time.sleep(1.0 / hz)

    def serve():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=handle, args=(c,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    return srv


def run_logger(sock, seconds, out_path):
    env = dict(os.environ, ROBOTD_SOCK=sock)
    with open(out_path, "wb") as out:
        subprocess.run([sys.executable, os.path.join(HERE, "duck_logger.py"), str(seconds), "50"],
                       env=env, stdout=out, timeout=seconds + 10, check=False)


def main():
    tmp = tempfile.mkdtemp(prefix="dl")  # short path: unix socket paths are limited to ~104 bytes
    try:
        # 1. normal run: every line is JSON, ~50 Hz, lean and fall read back right
        sock = os.path.join(tmp, "a.sock")
        srv = fake_robotd(sock, pitch_deg=-6.0, fall_at_s=1.0)
        out = os.path.join(tmp, "a.jsonl")
        run_logger(sock, 3, out)
        srv.close()
        raw = open(out, "rb").read().splitlines()
        parsed = 0
        for r in raw:
            try:
                json.loads(r); parsed += 1
            except ValueError:
                pass
        ok("every logged line is whole JSON (CPU line never splits a state line)", parsed == len(raw), f"{parsed}/{len(raw)}")
        s = check_log.summarize(out, min_seconds=1)
        ok("about 3 s of frames arrive", 100 <= s["frames"] <= 160, f"{s['frames']} frames")
        ok("rate read from robotd time = 50 Hz", abs(s.get("rate_hz", 0) - 50) < 1, s.get("rate_hz"))
        ok("lean in the first 10 s = -6.0 deg (leaning back)", s.get("lean_first10s_deg") == -6.0, s.get("lean_first10s_deg"))
        ok("one fall counted", s.get("falls") == 1, s.get("falls"))
        ok("clean run is GOOD", check_log.verdict(s) == "GOOD", s["problems"])
        ok("subscribe answer and start/end markers kept", any(b'"k":"start"' in r for r in raw) and any(b'"id":1' in r for r in raw) and any(b'"k":"end"' in r for r in raw))

        # 2. a 0.8 s hole in the feed must make it REDO
        sock = os.path.join(tmp, "b.sock")
        srv = fake_robotd(sock, pause_at_s=1.0, pause_s=0.8)
        out = os.path.join(tmp, "b.jsonl")
        run_logger(sock, 3, out)
        srv.close()
        s = check_log.summarize(out, min_seconds=1)
        ok("0.8 s feed gap -> REDO", check_log.verdict(s) == "REDO" and any("gap" in p for p in s["problems"]), s["problems"])

        # 3. short run must make it REDO at the default 20 s minimum
        s = check_log.summarize(os.path.join(tmp, "a.jsonl"))
        ok("3 s run -> REDO at the 20 s minimum", any("only" in p for p in s["problems"]), s["problems"])

        # 4. no robotd: the logger says so instead of hanging
        out = os.path.join(tmp, "c.jsonl")
        run_logger(os.path.join(tmp, "missing.sock"), 2, out)
        s = check_log.summarize(out, min_seconds=1)
        ok("missing robotd socket -> clear error + REDO", any("could not start" in p for p in s["problems"]), s["problems"])

        # 5. Mac hangs up (record.sh stop): the logger on the duck must exit quickly
        sock = os.path.join(tmp, "d.sock")
        srv = fake_robotd(sock)
        p = subprocess.Popen([sys.executable, os.path.join(HERE, "duck_logger.py"), "60", "50"],
                             env=dict(os.environ, ROBOTD_SOCK=sock), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        p.stdout.close()
        t0 = time.time()
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
        srv.close()
        ok("logger exits within 3 s after the Mac hangs up", time.time() - t0 < 3, f"{time.time() - t0:.2f} s")

        # 6. robotctl health text (exact format seen on the duck 6 Dec 2026)
        sample = ("robot     healthy\n  loop      50.0 of 50.0 Hz · 1579 ticks · 35 missed · last 15 ms ago\n"
                  "  bus       ok\n  imu       ready, 1 stale reads — 1 in 1579\n  battery   8.07 V (92%)\n"
                  "  motors    27 °C max (left_hip_yaw) · 26 °C mean\n  cpu       51 °C\n")
        h = check_log.parse_health(sample)
        ok("health text parsed", h == {"battery_v": 8.07, "motors_max_c": 27.0, "cpu_c": 51.0, "loop_hz": 50.0,
                                       "loop_target_hz": 50.0, "ticks": 1579, "missed": 35}, h)

        # 7. dry run: logger that adds missed ticks must be flagged
        def blk(t, m):
            return sample.replace("1579 ticks · 35 missed", f"{t} ticks · {m} missed")
        good = os.path.join(tmp, "good.health.txt")
        open(good, "w").write("\n".join(["== OFF start", blk(1000, 10), "== OFF +10 s", blk(1500, 12),
                                          "== ON +2 s", blk(1600, 12), "== ON +12 s", blk(2100, 14)]))
        bad = os.path.join(tmp, "bad.health.txt")
        open(bad, "w").write("\n".join(["== OFF start", blk(1000, 10), "== OFF +10 s", blk(1500, 12),
                                         "== ON +2 s", blk(1600, 12), "== ON +12 s", blk(2100, 40)]))
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            # a.jsonl is a ~3 s fake run, so the 5 s minimum of a real 14 s dry run is lowered here
            r_good = check_log.dry_run(good, os.path.join(tmp, "a.jsonl"), min_seconds=1)
            r_bad = check_log.dry_run(bad, os.path.join(tmp, "a.jsonl"), min_seconds=1)
        ok("dry run passes when the logger adds no missed ticks", r_good is True)
        ok("dry run fails when the logger adds missed ticks", r_bad is False)

        # 8. robotd 0.15.1 feed (seen on the duck 7 Dec): "loop" not "control_loop", "move" not "movement", ~34 Hz
        f8 = os.path.join(tmp, "v0151.jsonl")
        with open(f8, "w") as fh:
            fh.write(json.dumps({"k": "start", "hz": 50}) + "\n")
            for i in range(1200):
                fh.write(json.dumps({"jsonrpc": "2.0", "method": "robot.state", "params": {
                    "t": i / 34, "policy": "walk", "safety": {"fallen": False, "gravity": [0, 0, -1]},
                    "loop": {"missed": i // 100}, "move": {"requested": [0, 0, 0]},
                    "odom": {"position": [0, 0], "yaw": 0}}}) + "\n")
        s = check_log.summarize(f8, min_seconds=20)
        ok("0.15.1 feed: missed ticks read from 'loop'", s.get("missed_ticks") == 11, s.get("missed_ticks"))
        ok("0.15.1 feed: 34 Hz is not a REDO", check_log.verdict(s) == "GOOD", s["problems"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
