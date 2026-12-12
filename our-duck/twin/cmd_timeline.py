#!/usr/bin/env python3
"""Print each change of (policy, requested command) in a recording. Added 2026-12-08 per Dhruv."""
import json, sys
prev = None
t0 = None
for line in open(sys.argv[1], "rb"):
    if b'"robot.state"' not in line:
        continue
    d = json.loads(line)["params"]
    if t0 is None:
        t0 = d["t"]
    move = d.get("move") or {}
    r = tuple(round(v, 3) for v in move.get("requested", [0, 0, 0]))
    key = (d.get("policy"), r)
    if key != prev:
        print("%7.2fs policy=%s requested=%s limited=%s" % (d["t"] - t0, d.get("policy"), r, move.get("limited_by")))
        prev = key
