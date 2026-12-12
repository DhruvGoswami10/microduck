"""Demo data from HIS duck for the computer demo (added 2026-12-08 per Dhruv: "a UI I can view even with the duck off").

Studio's fake robotd (dev/fake_robotd.py) replays a fixture: robotd's replies (hello, health, busStatus, policies,
calibration) plus a loop of robot.state frames. This keeps the designer's replies (labelled sample data on the page)
and puts in the robot.state frames his duck sent on 7 Dec 2026 (joints, IMU, odometry), cut to 10 Hz, so the 3D duck
and every live number move the way his duck really moved.

    python3 ours-tools/make_his_fixture.py TEMPLATE.jsonl RECORDING.jsonl OUT.jsonl [--from T0 --to T1]
"""
import argparse
import json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("template")
    ap.add_argument("recording")
    ap.add_argument("out")
    ap.add_argument("--from", dest="t0", type=float, default=None, help="robot time to start (s)")
    ap.add_argument("--to", dest="t1", type=float, default=None)
    ap.add_argument("--hz", type=float, default=10.0)
    a = ap.parse_args()
    frames, last = [], None
    with open(a.recording, encoding="utf-8") as f:
        for line in f:
            if '"robot.state"' not in line:
                continue
            p = json.loads(line).get("params") or {}
            t = p.get("t")
            if t is None or (a.t0 is not None and t < a.t0) or (a.t1 is not None and t > a.t1):
                continue
            if last is not None and t - last < 1.0 / a.hz - 1e-6:
                continue
            last = t
            frames.append(p)
    out = []
    with open(a.template, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d.get("kind") == "notify" and (d.get("msg") or {}).get("method") == "robot.state":
                continue
            if d.get("kind") == "meta":
                d = {"kind": "meta", "label": "his-duck-7dec", "at": "2026-12-07",
                     "note": f"robot.state from {a.recording.split('/')[-1]} ({len(frames)} frames, {a.hz:g} Hz); other replies from {a.template.split('/')[-1]}"}
            out.append(d)
    for p in frames:
        out.append({"kind": "notify", "dt": round(1.0 / a.hz, 3), "msg": {"jsonrpc": "2.0", "method": "robot.state", "params": p}})
    with open(a.out, "w", encoding="utf-8") as f:
        for d in out:
            f.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")
    span = frames[-1]["t"] - frames[0]["t"] if frames else 0
    print(f"wrote {a.out}: {len(frames)} frames over {span:.1f} s")


if __name__ == "__main__":
    main()
