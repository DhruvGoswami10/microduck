# Read-only servo status poller (added 2026-12-07 per Dhruv: "watch the head and every servo").
# Asks robotd for robot.busStatus once a second. robotd answers from its cached bus snapshot
# (robotd main.rs, robot.busStatus handler), so this adds no traffic on the servo bus. Sends no commands.
# Run from the Mac: ssh radxa@duck-7c42.local 'python3 - <seconds>' < bus_poll.py > bus.jsonl
import json, socket, sys, time
SOCK = '/run/robotd.sock'
end = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 60)
rid = 0
while time.time() < end:
    rid += 1
    t0 = time.time()
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(2.0); s.connect(SOCK)
        s.sendall((json.dumps({"jsonrpc": "2.0", "id": rid, "method": "robot.busStatus", "params": {}}) + "\n").encode())
        f = s.makefile('rb'); line = f.readline(); s.close()
        sys.stdout.write(json.dumps({"k": "bus", "wall": t0, "r": json.loads(line).get("result")}, separators=(",", ":")) + "\n")
    except Exception as e:
        sys.stdout.write(json.dumps({"k": "error", "wall": t0, "error": f"{type(e).__name__}: {e}"}) + "\n")
    sys.stdout.flush()
    time.sleep(max(0.0, 1.0 - (time.time() - t0)))
