"""Send the selected Toca Toca choreography to the duck from the local dashboard."""

import json
import math
import os
from pathlib import Path
import select
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from collections import deque


HOST = "radxa@192.168.8.78"
SOCKET = "/run/robotd.sock"
WALK_SHA = "1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f"
HZ = 25
MOVE_CAPS = (0.16, 0.13, 0.28)
TILT_LIMIT = 9.0
HEAD_KEYS = ("neck_pitch", "head_pitch", "head_yaw", "head_roll")
ZERO_MOVE = (0.0, 0.0, 0.0)
ZERO_FRAME = ZERO_MOVE + (0.0,) * 5
MAX_PAYLOAD_BYTES = 60_000


class StopRun(RuntimeError):
    pass


def report(message):
    try:
        print(message, flush=True)
    except BrokenPipeError:
        pass


def finite_vector(values, size):
    return len(values) == size and all(type(x) in (int, float) and math.isfinite(x) for x in values)


def validate_plan(plan):
    if plan["bpm"] != 126 or not 0.0 < plan["duration"] <= 15.0:
        raise StopRun("The dance length or tempo is outside the live routine.")
    frames = plan["frames"]
    if len(frames) != math.ceil(plan["duration"] * HZ):
        raise StopRun("The dance frame count is invalid.")
    for frame in frames:
        if (not finite_vector(frame, 8) or max(map(abs, frame[3:7])) > 0.30
                or not 0.0 <= frame[7] <= 1.0):
            raise StopRun("The dance contains an out-of-bounds movement or gesture.")
    peaks = tuple(max(abs(frame[index]) for frame in frames) for index in range(3))
    if (tuple(plan["move_peaks"]) != peaks
            or any(peak > cap + 1e-8 for peak, cap in zip(peaks, MOVE_CAPS))):
        raise StopRun("The dance exceeds the live movement limits.")
    return plan


def build_plan():
    from choreography import BPM, DURATION_S, sample

    frames = []
    for index in range(math.ceil(DURATION_S * HZ)):
        command = sample(index / HZ)
        frames.append(tuple(command["move"]) + tuple(command["head"]) + (command["mouth"],))
    peaks = tuple(max(abs(frame[index]) for frame in frames) for index in range(3))
    return validate_plan({"bpm": BPM, "duration": DURATION_S,
                          "move_peaks": peaks, "frames": frames})


def packet(method, params, request_id=None):
    request = {"jsonrpc": "2.0", "method": method, "params": params}
    if request_id is not None:
        request["id"] = request_id
    return json.dumps(request, separators=(",", ":"), allow_nan=False).encode() + b"\n"


class Robot:
    def __init__(self, control):
        self.control = control

    def call(self, method, **params):
        # A timed-out status read must not leave the stop/Stand connection unusable.
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as request:
            request.settimeout(0.40)
            request.connect(SOCKET)
            request.sendall(packet(method, params, 1))
            with request.makefile("rb") as reader:
                response = json.loads(reader.readline())
        if response.get("id") != 1 or "error" in response:
            raise StopRun(f"The controller could not confirm {method}.")
        return response["result"]

    def output(self, frame, center_pose=False):
        vx, vy, yaw, *gestures = frame
        head = dict(zip(HEAD_KEYS, gestures[:4]))
        commands = packet("robot.move", {"vx": vx, "vy": vy, "vyaw": yaw})
        if center_pose:
            commands += packet("robot.pose", {"active": False})
        commands += packet("robot.head", head) + packet("robot.mouth", {"open": gestures[4]})
        self.control.sendall(commands)

    def clear(self):
        try:
            self.output(ZERO_FRAME, center_pose=True)
        except OSError:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as recovery:
                recovery.settimeout(0.40)
                recovery.connect(SOCKET)
                Robot(recovery).output(ZERO_FRAME, center_pose=True)


class StateFeed:
    def __init__(self, connection):
        self.connection = connection
        self.latest = None
        self.max_tilt = 0.0
        connection.sendall(packet("robot.subscribe", {"hz": 50}, 1))
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        try:
            with self.connection.makefile("rb") as stream:
                for line in stream:
                    message = json.loads(line)
                    if message.get("method") == "robot.state":
                        frame = message["params"]
                        self.max_tilt = max(self.max_tilt, tilt(frame))
                        self.latest = time.monotonic(), frame
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def state(self):
        record = self.latest
        if record is None or time.monotonic() - record[0] > 0.30:
            raise StopRun("Joint telemetry is unavailable or stale.")
        return record[1]

    def close(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.reader.join(0.3)


class Lease:
    def __init__(self, fd):
        self.last = time.monotonic()
        self.reason = None
        self.operator_stop = False
        self.finished = threading.Event()
        self.reader = threading.Thread(target=self.read, args=(fd,), daemon=True)
        self.reader.start()

    def read(self, fd):
        pending = b""
        while not self.finished.is_set():
            if not select.select([fd], [], [], 0.12)[0]:
                continue
            chunk = os.read(fd, 1024)
            if not chunk:
                self.reason = "The dashboard connection closed."
                return
            *lines, pending = (pending + chunk).split(b"\n")
            for line in lines:
                if line == b"hold":
                    self.last = time.monotonic()
                elif line == b"stop":
                    self.operator_stop = True
                    self.reason = "Stop requested from the dashboard."
                    return

    def check(self):
        if self.reason or time.monotonic() - self.last > 0.60:
            raise StopRun(self.reason or "The dashboard heartbeat stopped.")

    def close(self):
        self.finished.set()
        self.reader.join(0.3)


def tilt(frame):
    gravity = frame["safety"]["gravity"]
    if not finite_vector(gravity, 3) or not 0.9 < math.hypot(*gravity) < 1.1:
        raise ValueError("Invalid IMU attitude")
    return math.degrees(math.acos(max(-1.0, min(1.0, -gravity[2]))))


def neutral(frame):
    return all(math.hypot(*frame["move"][key]) < 0.005 for key in ("requested", "applied"))


def check_frame(frame, policies):
    safety = frame["safety"]
    angle = tilt(frame)
    if safety.get("fallen") is not False or safety.get("limp") is not False or angle > TILT_LIMIT:
        raise StopRun(f"The duck left the upright envelope at {angle:.1f}° tilt.")
    if frame.get("policy") not in policies:
        raise StopRun("Another action changed the duck's motion mode.")


def check_bus(robot, active):
    bus = robot.call("robot.busStatus")
    native = bus.get("native") or {}
    if (bus.get("mode") != "motion" or bus.get("phase") != "control"
            or bus.get("homed") is not True or bus.get("startup_pose_ready") is not True
            or bus.get("all_joints_fresh") is not True or len(native.get("joints", [])) != 15
            or native.get("imu_ready") is not True or native.get("imu_mount_verified") is not True
            or native.get("calibration_complete") is not True
            or native.get("torque_state_confirmed") is not True):
        raise StopRun("The servo bus, torque, and IMU are not ready for this dance.")
    if bus.get("policy_enabled") is not active:
        raise StopRun("The duck's motion mode changed. It must start in Stand.")
    walk = (bus.get("loaded_models") or {}).get("walk") or {}
    model = (bus.get("active_model") or {}) if active else walk
    if walk.get("sha256") != WALK_SHA or model.get("sha256") != WALK_SHA:
        raise StopRun("The duck is using a different walk model than the preview.")
    if not active and (bus.get("home_start_guard") or {}).get("ready") is not True:
        raise StopRun("The duck's actual joints have not settled at HOME.")


def count_in(plan, robot, feed, lease):
    beat_time = 60 / plan["bpm"]
    check_bus(robot, active=False)
    start = time.monotonic()
    for beat in range(4):
        lease.check()
        report(f"Count-in {beat + 1} of 4")
        end = start + (beat + 1) * beat_time
        while time.monotonic() < end:
            lease.check()
            frame = feed.state()
            check_frame(frame, {"held"})
            if not neutral(frame):
                raise StopRun("Another controller is asking for movement.")
            time.sleep(0.02)
    check_bus(robot, active=False)


def wait_for_walk(robot, feed, lease):
    deadline = time.monotonic() + 0.85
    while time.monotonic() < deadline:
        lease.check()
        frame = feed.state()
        check_frame(frame, {"held", "walk"})
        if not neutral(frame):
            raise StopRun("Another controller is asking for movement.")
        if frame["policy"] == "walk":
            check_bus(robot, active=True)
            return frame
        time.sleep(0.02)
    raise StopRun("The Walk policy did not become ready.")


def play(plan, robot, feed, lease, initial):
    start = time.monotonic()
    yaw0 = initial["odom"]["yaw"]
    xy0 = initial["odom"]["position"][:2]
    beat_reported = last_index = -1
    status_at = start + 0.20
    sent = deque([(start, ZERO_MOVE)])
    turns = [0.0]
    for command in plan["frames"]:
        turns.append(turns[-1] + command[2] / HZ)
    feed.max_tilt = tilt(initial)
    report("Dance started")
    while True:
        lease.check()
        now = time.monotonic()
        elapsed = now - start
        if elapsed >= plan["duration"]:
            return
        state = feed.state()
        check_frame(state, {"walk"})
        if feed.max_tilt > TILT_LIMIT:
            raise StopRun(f"The duck reached {feed.max_tilt:.1f}° tilt during the dance.")
        index = int(elapsed * HZ)
        delta = state["odom"]["yaw"] - yaw0 - turns[index]
        position = state["odom"]["position"][:2]
        if abs(math.atan2(math.sin(delta), math.cos(delta))) > math.radians(35) or math.dist(xy0, position) > 0.25:
            raise StopRun("The duck drifted past the dance's heading or floor limit.")
        while len(sent) > 1 and now - sent[0][0] > 0.16:
            sent.popleft()
        requested = state["move"]["requested"]
        if not any(math.dist(requested, move) < 0.003 for _, move in sent):
            raise StopRun("Another controller changed the velocity command.")
        if now >= status_at:
            check_bus(robot, active=True)
            status_at = now + 0.20
        if index != last_index:
            command = plan["frames"][index]
            robot.output(command)
            sent.append((now, command[:3]))
            last_index = index
        beat = int(elapsed * plan["bpm"] / 60)
        if beat != beat_reported:
            report(f"Beat {beat + 1} of {round(plan['duration'] * plan['bpm'] / 60)}")
            beat_reported = beat
        time.sleep(0.012)


def return_to_stand(robot, feed):
    """Clear live intents immediately and hand to fixed HOME once upright and settled."""
    report("Clearing movement and waiting for a steady stance")
    robot.clear()
    deadline = time.monotonic() + 2.2
    settled_at = None
    while time.monotonic() < deadline:
        state = feed.state()
        if state["policy"] == "held" and not state["safety"]["limp"] and tilt(state) <= TILT_LIMIT:
            report("Stand confirmed")
            return True
        if state["policy"] != "walk" or state["safety"]["limp"]:
            break
        settled = (not state["safety"]["fallen"] and tilt(state) <= TILT_LIMIT
                   and neutral(state) and math.hypot(*state["imu"]["gyro"]) < 0.45)
        settled_at = (settled_at or time.monotonic()) if settled else None
        if settled_at is not None and time.monotonic() - settled_at >= 0.20:
            bus = robot.call("robot.busStatus")
            if bus.get("mode") != "motion" or bus.get("phase") != "control":
                break
            result = robot.call("robot.enable", on=False, toggle=False)
            if result.get("accepted") is not True:
                break
            deadline = time.monotonic() + 1.05
            steady_at = None
            while time.monotonic() < deadline:
                current = feed.state()
                steady = (current["policy"] == "held" and tilt(current) <= TILT_LIMIT
                          and not current["safety"]["fallen"] and not current["safety"]["limp"]
                          and math.hypot(*current["imu"]["gyro"]) < 0.45)
                steady_at = (steady_at or time.monotonic()) if steady else None
                if steady_at is not None and time.monotonic() - steady_at >= 0.28:
                    report("Stand confirmed")
                    return True
                time.sleep(0.025)
            break
        time.sleep(0.025)
    report("Movement was zeroed. Stand was not confirmed; check the duck beside you.")
    return False


def execute_plan(plan, robot, feed, lease):
    armed = False
    completed = False
    restored = False
    try:
        deadline = time.monotonic() + 1.5
        while feed.latest is None and time.monotonic() < deadline:
            lease.check()
            time.sleep(0.02)
        count_in(plan, robot, feed, lease)
        lease.check()
        robot.output(ZERO_FRAME, center_pose=True)
        armed = True
        result = robot.call("robot.enable", on=True, toggle=False)
        if result.get("accepted") is not True:
            armed = False
            raise StopRun(f"Walk refused. {result.get('reason') or 'Check Stand and HOME.'}")
        initial = wait_for_walk(robot, feed, lease)
        play(plan, robot, feed, lease, initial)
        completed = True
    except (StopRun, OSError, ValueError, TypeError, KeyError) as error:
        report(str(error))
    finally:
        if armed:
            try:
                restored = return_to_stand(robot, feed)
            except (StopRun, OSError, ValueError, TypeError, KeyError) as error:
                report(f"Stand could not be verified. {error}")
    if completed and restored:
        report("Dance complete")
        return 0
    if lease.operator_stop and (not armed or restored):
        report("Dance stopped")
        return 130
    return 1


def remote_main():
    stream = sys.stdin.buffer
    plan = validate_plan(json.loads(stream.readline(MAX_PAYLOAD_BYTES + 1)))
    lease = Lease(stream.fileno())

    def stop(signum, _frame):
        lease.reason = f"Controller shutdown requested ({signum})."

    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, stop)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as control, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as states:
            control.settimeout(0.40)
            states.settimeout(0.40)
            control.connect(SOCKET)
            states.connect(SOCKET)
            states.settimeout(None)
            feed = StateFeed(states)
            try:
                return execute_plan(plan, Robot(control), feed, lease)
            finally:
                feed.close()
    finally:
        lease.close()


def send_payload(fd, payload, stopping):
    deadline = time.monotonic() + 6.0
    remaining = memoryview(payload)
    while remaining and not stopping.is_set():
        if time.monotonic() > deadline:
            raise StopRun("The verified SSH connection did not accept the dance in time.")
        if select.select([], [fd], [], 0.10)[1]:
            try:
                written = os.write(fd, remaining)
            except BlockingIOError:
                continue
            remaining = remaining[written:]


def local_main():
    payload = json.dumps(build_plan(), separators=(",", ":"), allow_nan=False).encode() + b"\n"
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise StopRun("The dance has too many command bytes.")
    stopping = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda _signum, _frame: stopping.set())
    command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "HostKeyAlias=duck-7c42.local", "-o", "ConnectTimeout=4",
               "-o", "ServerAliveInterval=2", "-o", "ServerAliveCountMax=2", HOST,
               "python3 -u -c " + shlex.quote(Path(__file__).read_text()) + " --worker"]
    report("Connecting to duck-7c42 using its saved SSH host key")
    process = subprocess.Popen(command, stdin=subprocess.PIPE, bufsize=0, start_new_session=True)
    fd = process.stdin.fileno()
    os.set_blocking(fd, False)
    try:
        send_payload(fd, payload, stopping)
        deadline = time.monotonic() + 30.0
        while not stopping.is_set() and process.poll() is None:
            if time.monotonic() > deadline:
                raise StopRun("The controller run exceeded its time limit.")
            try:
                os.write(fd, b"hold\n")
            except BlockingIOError:
                pass
            stopping.wait(0.12)
    except BrokenPipeError:
        pass
    finally:
        if process.poll() is None:
            try:
                os.write(fd, b"stop\n")
            except (BlockingIOError, BrokenPipeError):
                pass
        process.stdin.close()
        try:
            process.wait(timeout=4.5)
        except subprocess.TimeoutExpired:
            report("The SSH task did not acknowledge stop. Check the duck beside you.")
            process.terminate()
            try:
                process.wait(timeout=0.35)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    return process.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(remote_main() if sys.argv[1:] == ["--worker"] else local_main())
    except (StopRun, OSError, ValueError, TypeError, KeyError) as error:
        report(str(error))
        raise SystemExit(1)
