#!/usr/bin/env python3
"""Tiny robotd JSON-RPC client for the twin (added 2026-12-08 per Dhruv).
  duckrpc.py SOCK METHOD [JSON_PARAMS]      one call, prints the answer
"""
import json, socket, sys
sock, method = sys.argv[1], sys.argv[2]
params = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
s = socket.socket(socket.AF_UNIX); s.settimeout(10); s.connect(sock)
f = s.makefile("rw")
f.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n"); f.flush()
print(f.readline().strip()[:4000])
