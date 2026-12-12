#!/usr/bin/env python3
"""lean_analysis.py must give the same answer at the duck's ~34 Hz and the twin's 50 Hz.

Added 2026-12-08 per Dhruv. The bug: windows were frame counts (40 frames = "1.2 s", 15 = "0.45 s"),
true only at ~34 Hz. Run: python3 test_lean_analysis.py   (exit 1 on failure)
"""
import contextlib
import io
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lean_analysis  # noqa: E402


def feed(hz):
    """12 s: walk 2 s, stop 1.0 s (too short to count), walk 2 s, stop 4 s, walk 2 s, stop 1 s.
    While stopped after the long stop the duck leans back 3 deg and moves back 0.45 s later."""
    frames, x = [], 0.0
    n = int(12 * hz)
    for k in range(n):
        t = k / hz
        walking = t < 2 or 3.0 <= t < 5 or 9 <= t < 11
        lean = -3.0 if 5.5 <= t < 7.0 else 0.0
        v = 0.1 if walking else (-0.08 if 5.95 <= t < 7.45 else 0.0)
        x += v / hz
        g = [math.sin(math.radians(lean)), 0.0, -math.cos(math.radians(lean))]
        frames.append({"t": t, "policy": "walk", "move": {"requested": [0.3 if walking else 0.0, 0.0, 0.0]},
                       "safety": {"gravity": g}, "odom": {"position": [x, 0.0], "yaw": 0.0},
                       "joints": [0.0] * 15, "targets": [0.0] * 15})
    return frames


def run(hz):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        for p in feed(hz):
            f.write(json.dumps({"jsonrpc": "2.0", "method": "robot.state", "params": p}) + "\n")
        path = f.name
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        lean_analysis.main(path)
    os.unlink(path)
    return out.getvalue()


def main():
    a, b = run(34), run(50)
    fails = []
    for text, hz in ((a, 34), (b, 50)):
        if "forward stops followed by at least ~1 s of no command: 1" not in text:
            fails.append(f"{hz} Hz: expected exactly 1 qualifying stop\n{text}")
        if "after leaning back" not in text:
            fails.append(f"{hz} Hz: lean->speed pairing missing\n{text}")
    print("PASS same stop count and lean pairing at 34 and 50 Hz" if not fails else "FAIL\n" + "\n".join(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
