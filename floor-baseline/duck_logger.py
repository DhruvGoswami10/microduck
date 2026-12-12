# Read-only floor-baseline logger for the duck.
# Added 2026-12-07 per Dhruv ("you just log it and save it locally so that we don't lose it").
#
# On the duck it ONLY:
#   1. subscribes to robotd's state feed (robot.subscribe -- the same feed the Studio page uses), and
#   2. reads the CPU temperature and clock from /sys once a second.
# It sends no commands and writes no files on the duck. Every line goes to stdout, i.e. straight
# to the Mac over ssh, so a dropped battery cannot lose what already arrived.
#
# Run from the Mac (record.sh does this):
#   ssh radxa@duck-7c42.local 'python3 - <max_seconds> <hz>' < duck_logger.py > run.jsonl
# Lines out: robotd's own JSON lines, verbatim (whatever robotd 0.15.1 sends), plus
#   {"k":"start"|"cpu"|"silence"|"end"|"error", ...} lines of our own.
import json
import os
import socket
import sys
import threading
import time

SOCK = os.environ.get("ROBOTD_SOCK", "/run/robotd.sock")
MAX_S = float(sys.argv[1]) if len(sys.argv) > 1 else 900.0
HZ = int(sys.argv[2]) if len(sys.argv) > 2 else 50
OUT = sys.stdout.buffer
LOCK = threading.Lock()
STOP = threading.Event()


def line(obj):
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode()


def emit(data, flush=False):
    """Write whole lines only, so the 1 Hz CPU line never lands inside a state line."""
    with LOCK:
        try:
            if data:
                OUT.write(data)
            if flush:
                OUT.flush()
        except (BrokenPipeError, OSError):  # the Mac side hung up (record.sh stop): finish
            STOP.set()


def read_int(path):
    try:
        with open(path) as fh:
            return int(fh.read().strip())
    except (OSError, ValueError):
        return None


def cpu_reader():
    base = "/sys/class/thermal"
    zones = sorted(z for z in os.listdir(base) if z.startswith("thermal_zone")) if os.path.isdir(base) else []
    while not STOP.is_set():
        emit(line({"k": "cpu", "wall": time.time(),
                   "temp_mC": [read_int(f"{base}/{z}/temp") for z in zones],
                   "khz": read_int("/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq")}), flush=True)
        STOP.wait(1.0)


def main():
    emit(line({"k": "start", "wall": time.time(), "sock": SOCK, "hz": HZ, "max_s": MAX_S}), flush=True)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(SOCK)
        sock.sendall(line({"jsonrpc": "2.0", "id": 1, "method": "robot.subscribe", "params": {"hz": HZ}}))
    except OSError as e:
        emit(line({"k": "error", "wall": time.time(), "error": f"{type(e).__name__}: {e}"}), flush=True)
        return 3
    sock.settimeout(1.0)
    threading.Thread(target=cpu_reader, daemon=True).start()
    end = time.monotonic() + MAX_S
    pending = b""
    last_flush = time.monotonic()
    why = None
    while why is None:
        if STOP.is_set():
            why = "mac hung up"
            break
        if time.monotonic() >= end:
            why = "max seconds"
            break
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            emit(line({"k": "silence", "wall": time.time()}), flush=True)
            continue
        except OSError as e:
            why = f"feed error {type(e).__name__}"
            break
        if not chunk:
            why = "robotd closed the feed"
            break
        pending += chunk
        cut = pending.rfind(b"\n")
        if cut >= 0:
            emit(pending[:cut + 1])
            pending = pending[cut + 1:]
        if time.monotonic() - last_flush > 0.2:
            emit(b"", flush=True)
            last_flush = time.monotonic()
    sock.close()
    STOP.set()
    emit(line({"k": "end", "wall": time.time(), "why": why}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
