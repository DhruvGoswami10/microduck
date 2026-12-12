#!/usr/bin/env python3
"""Drive the twin like Dhruv drives the duck, and record it like duck_logger.py records the duck.

Added 2026-12-08 per Dhruv. Talks only to robotd's IPC (unix socket JSON-RPC, the same calls the
Studio web pad makes: robot.init, robot.move) plus the twin's own test op for "his hands"
(hold/lift/release, pushes, battery volts, tick loss).

    twin_drive.py --sock run/a/duck.sock --port 7801 --out rec.jsonl --scenario scen.json
    twin_drive.py ... --replay real.jsonl --start 100 --end 280     # his exact commands, same timing

Scenario JSON: {"name": ..., "steps": [{"dur": 2.0, "cmd": [vx, vy, vyaw]}, {"dur": 1, "push": [0.3, 0]},
               {"dur": 3, "vin": 7.4}, {"dur": 5, "tick_loss": 0.05}, ...]}
Output: robotd's robot.state lines verbatim (as the real logger) + {"k": "truth", ...} lines with the
simulator's true trunk pose (no robot can measure that; it checks odometry) + start/end markers.
"""
from __future__ import annotations

import argparse
import json
import socket
import threading
import time


def rpc(sock_path: str, method: str, params: dict | None = None, timeout: float = 10.0) -> dict:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    s.connect(sock_path)
    f = s.makefile("rw")
    f.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}) + "\n")
    f.flush()
    answer = json.loads(f.readline())
    s.close()
    return answer


def twin(port: int, **kw) -> dict:
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    f = s.makefile("rw")
    f.write(json.dumps({"op": "twin", **kw}) + "\n")
    f.flush()
    answer = json.loads(f.readline())
    s.close()
    return answer


class Recorder:
    def __init__(self, sock_path: str, port: int, out_path: str, hz: int = 50):
        self.sock_path, self.port, self.hz = sock_path, port, hz
        self.out = open(out_path, "w")
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.frames = 0

    def write(self, obj) -> None:
        line = obj if isinstance(obj, str) else json.dumps(obj, separators=(",", ":"))
        with self.lock:
            if not self.out.closed:
                self.out.write(line.rstrip("\n") + "\n")

    def state_loop(self) -> None:
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.sock_path)
        f = s.makefile("rw")
        f.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "robot.subscribe", "params": {"hz": self.hz}}) + "\n")
        f.flush()
        s.settimeout(1.0)
        while not self.stop.is_set():
            try:
                line = f.readline()
            except (socket.timeout, OSError):
                continue
            if not line:
                break
            self.write(line)
            if '"robot.state"' in line:
                self.frames += 1

    def truth_loop(self) -> None:
        while not self.stop.is_set():
            try:
                t = twin(self.port)
                self.write({"k": "truth", "wall": time.time(), "sim_time": t["sim_time"], "trunk": t["trunk"],
                            "vin": t["vin"], "tick_loss": t["tick_loss"], "held": t["trunk_held"]})
            except OSError:
                pass
            time.sleep(0.05)

    def start(self) -> None:
        for target in (self.state_loop, self.truth_loop):
            threading.Thread(target=target, daemon=True).start()

    def close(self) -> None:
        self.stop.set()
        time.sleep(0.3)
        with self.lock:
            self.out.close()


def move(sock_path: str, cmd) -> None:
    vx, vy, vyaw = cmd
    rpc(sock_path, "robot.move", {"vx": float(vx), "vy": float(vy), "vyaw": float(vyaw)}, timeout=2)


def bring_up(args, rec: Recorder) -> None:
    """His Start: hold it in the air, robot.init (torque on, 2 s ramp to HOME), put it down."""
    twin(args.port, hold=True, lift=args.lift)
    rec.write({"k": "event", "wall": time.time(), "what": "lift", "z": args.lift})
    answer = rpc(args.sock, "robot.init")
    rec.write({"k": "event", "wall": time.time(), "what": "robot.init", "answer": answer})
    time.sleep(3.0)
    # His "start walking" press, made while he still holds it (7 Dec: 开始走 is refused unless every
    # joint is within 5 deg of HOME and tilt <= 10 deg, so he lifts it first)
    answer = rpc(args.sock, "robot.enable", {"on": True})
    rec.write({"k": "event", "wall": time.time(), "what": "robot.enable", "answer": answer})
    if not answer.get("result", {}).get("accepted"):
        print("robot.enable refused:", answer)
    time.sleep(1.0)
    twin(args.port, hold=False)
    rec.write({"k": "event", "wall": time.time(), "what": "release"})
    time.sleep(args.settle)


def run_scenario(args, rec: Recorder, steps) -> None:
    period = 1.0 / args.cmd_hz
    ramp = None
    if args.stop_ramp > 0:
        # Sender-side stop ramp (added 2026-12-11 per Dhruv): the SAME module the app uses
        # (studio-ui2/studio/ours/stop_ramp.py, copied next to this file on the Spark), so this run tests the
        # app's arithmetic through stock robotd. Off by default = the 8 Dec driver.
        import stop_ramp
        ramp = stop_ramp.StopRamp(args.stop_ramp, args.yaw_stop_ramp)
    for step in steps:
        rec.write({"k": "event", "wall": time.time(), "what": "step", "step": step})
        knobs = {k: step[k] for k in ("vin", "tick_loss") if k in step}
        if knobs:
            twin(args.port, **knobs)
        if "push" in step:
            twin(args.port, push=step["push"])
        cmd = step.get("cmd")
        start = time.time()
        end = start + float(step["dur"])
        zero_until = None
        while time.time() < end:
            if ramp is not None:
                out = ramp.step(cmd if cmd is not None else (0.0, 0.0, 0.0), period)
                if cmd is not None or any(out):
                    move(args.sock, out)           # the eased command, resent every tick like the pad
                    zero_until = None
                else:                              # ramp finished: the pad's explicit zero, then silence
                    zero_until = zero_until or time.time() + 0.2
                    if time.time() < zero_until:
                        move(args.sock, (0.0, 0.0, 0.0))
            elif cmd is not None:
                move(args.sock, cmd)   # resent like the pad; robotd's deadman zeroes 500 ms after the last
            elif time.time() - start < 0.2:
                # his web pad on release: an explicit zero, then silence (robotd's requested goes to 0
                # in the 7 Dec logs, and the deadman trips 500 ms later)
                move(args.sock, (0.0, 0.0, 0.0))
            time.sleep(min(period, max(0.0, end - time.time())))


def replay_steps(path: str, start: float, end: float):
    """His exact command timeline from a real recording: robot.state move.requested over time."""
    frames = []
    for line in open(path, "rb"):
        if b'"robot.state"' not in line:
            continue
        try:
            p = json.loads(line)["params"]
        except ValueError:
            continue
        frames.append((p["t"], ((p.get("move") or {}).get("requested") or [0, 0, 0])))
    t0 = frames[0][0]
    frames = [(t - t0, c) for t, c in frames if start <= t - t0 <= end]
    steps = []
    for (t, c), (t2, _) in zip(frames, frames[1:]):
        steps.append({"dur": max(t2 - t, 0.0), "cmd": c if any(abs(v) > 1e-6 for v in c) else None})
    merged = []   # equal consecutive commands merged: timing stays exact, sends stay at cmd_hz
    for s in steps:
        if merged and merged[-1]["cmd"] == s["cmd"]:
            merged[-1]["dur"] += s["dur"]
        else:
            merged.append(dict(s))
    return merged


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sock", required=True)
    ap.add_argument("--port", type=int, default=7801)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenario")
    ap.add_argument("--replay")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=1e9)
    ap.add_argument("--lift", type=float, default=0.135)
    ap.add_argument("--settle", type=float, default=4.0)
    ap.add_argument("--cmd-hz", type=float, default=20.0)
    ap.add_argument("--no-bringup", action="store_true")
    ap.add_argument("--stop-ramp", type=float, default=0.0,
                    help="ease stops on the sending side: speed may fall by at most this many m/s^2 (0 = off, "
                         "the command snaps to zero as his web pad does today). Added 2026-12-11 per Dhruv")
    ap.add_argument("--yaw-stop-ramp", type=float, default=3.0, help="same for the turn rate, rad/s^2")
    args = ap.parse_args()
    if bool(args.scenario) == bool(args.replay):
        raise SystemExit("one of --scenario or --replay")
    steps = json.load(open(args.scenario))["steps"] if args.scenario else replay_steps(args.replay, args.start, args.end)
    rec = Recorder(args.sock, args.port, args.out)
    rec.write({"k": "start", "wall": time.time(), "scenario": args.scenario, "replay": args.replay,
               "window": [args.start, args.end], "steps": len(steps),
               "stop_ramp": args.stop_ramp, "yaw_stop_ramp": args.yaw_stop_ramp if args.stop_ramp > 0 else None})
    rec.start()
    try:
        if not args.no_bringup:
            bring_up(args, rec)
        run_scenario(args, rec, steps)
        time.sleep(1.0)
    finally:
        rec.write({"k": "end", "wall": time.time(), "frames": rec.frames})
        rec.close()
    print(f"recorded {rec.frames} frames -> {args.out}")


if __name__ == "__main__":
    main()
