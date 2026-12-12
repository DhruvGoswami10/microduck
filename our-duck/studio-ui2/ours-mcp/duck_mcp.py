#!/usr/bin/env python3
"""MCP server for Our Duck (rewritten 2026-12-08 per Dhruv; replaces the old duckhub MCP, which was deleted with
duckhub). It is a headless Studio page: it sees what the web page sees and uses Studio's own paths.

    claude mcp add duck -- python3 "/path/20 Our Duck/studio/ours-mcp/duck_mcp.py" --studio http://duck-7c42.local:8000
    (Studio with a login password: put it in the DUCK_PASSWORD environment variable, never on the command line)

What agents can do:
- duck_status / duck_state: live state, the setup checklist, warnings, battery, heat, servos, IMU, joints.
- duck_logs: Studio's recent log lines.
- duck_level / duck_level_measure: the Level check (measuring only reads the duck).
- duck_relax: go limp (Studio's E-stop path, the same as the red button). Always allowed.
What they can't do: drive or start motions. Studio's controller has its own rules (who is driving, the deadman,
"a person on the page always wins"); an agent joins that only when it is wired through those rules and tested.
Standard library only, so it runs on any computer that can reach the duck.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from studio_client import Studio, StudioError  # noqa: E402

PROTOCOL = "2025-06-18"
SERVER = {"name": "duck", "version": "2026.12.8"}


def _obj(props, req=()):
    return {"type": "object", "properties": props, "required": list(req), "additionalProperties": False}


TOOLS = [
    {"name": "duck_status", "description": "Live summary from the duck's Studio: connected, mode/phase, posture, battery (%/V), board temperature and throttling, control-loop rate and missed ticks, servos online and hottest, IMU status, body tilt, E-stop state, open warnings, and the setup checklist rows.",
     "inputSchema": _obj({})},
    {"name": "duck_state", "description": "The full live state message exactly as Studio sends it to the web page (JSON). Includes joint angles (rad, Studio's 15-joint order), gravity, servo table, onboarding and commit checks.",
     "inputSchema": _obj({})},
    {"name": "duck_logs", "description": "Studio's most recent log lines (newest last): category, level, message, hint.",
     "inputSchema": _obj({"limit": {"type": "integer", "minimum": 1, "maximum": 500, "description": "how many lines (default 80)"}})},
    {"name": "duck_level", "description": "Level check results so far: per still stand, the IMU's tilt, the tilt the legs explain, and the IMU error (deg, + nose-down, + right-down); whether 3 stands agree within 0.7 deg, the verdict, and the corrected mount quaternion if a fix is needed. Read-only.",
     "inputSchema": _obj({})},
    {"name": "duck_level_measure", "description": "Measure one still stand now (the duck must stand on a flat floor, hands off). Takes `seconds` (3-15, default 6). Only reads the duck; it counts towards agreement only if the duck was lifted since the last stand. Nothing is written: a fix is decided and written by the person, with the duck held.",
     "inputSchema": _obj({"seconds": {"type": "number", "minimum": 3, "maximum": 15}})},
    {"name": "duck_relax", "description": "Go limp now: all servos torque off (Studio's E-stop, the same path as the red button). The duck collapses: only use it when someone is holding it or it is in danger.",
     "inputSchema": _obj({})},
]


def summarize(st):
    b, cpu, loop, sv, imu = (st.get(k) or {} for k in ("battery", "cpu", "loop", "servos", "imu"))
    rows = ((st.get("onboarding") or {}).get("rows")) or []
    return {
        "connected": bool(st.get("robotd_ok")), "mode": st.get("mode"), "phase": st.get("phase"), "posture": st.get("posture"),
        "battery": {"pct": b.get("pct"), "volts": b.get("volts"), "warn": b.get("warn"), "low_volt": b.get("low_volt")},
        "board_c": cpu.get("c"), "board_hot": cpu.get("hot"), "throttled": cpu.get("throttled"),
        "loop_hz": round(loop.get("hz"), 1) if isinstance(loop.get("hz"), (int, float)) else None, "missed_ticks": loop.get("missed"),
        "servos": {"online": sv.get("online"), "total": sv.get("total"), "hottest": sv.get("hottest"), "stale": sv.get("stale")},
        "imu": {"status": imu.get("status"), "source": imu.get("source")},
        "tilt_deg": round(st["tilt_deg"], 2) if isinstance(st.get("tilt_deg"), (int, float)) else None,
        "estop": st.get("estop"), "warnings": st.get("todo") or [],
        "setup_checklist": [{"step": r.get("n"), "key": r.get("key"), "title": r.get("title"), "state": r.get("state")} for r in rows],
        "demo": (st.get("duck") or {}).get("ours_demo"),
    }


class Server:
    def __init__(self, studio: Studio):
        self.studio = studio

    def call(self, name, args):
        s = self.studio
        if name == "duck_status":
            return summarize(s.state())
        if name == "duck_state":
            return s.state()
        if name == "duck_logs":
            limit = int(args.get("limit", 80))
            r = s.get(f"/api/logs?limit={max(1, min(limit, 500))}")
            return r.get("items", r)
        if name == "duck_level":
            return s.get("/api/ours/level")
        if name == "duck_level_measure":
            sec = float(args.get("seconds", 6))
            if not 3 <= sec <= 15:
                raise StudioError("seconds must be 3-15")
            return s.post("/api/ours/level/stand", {"seconds": sec})
        if name == "duck_relax":
            r = s.command("relax", wait=12.0)
            return {"ok": r.get("ok"), "reason": r.get("reason")}
        raise StudioError(f"unknown tool {name}")

    def handle(self, msg):
        mid, method = msg.get("id"), msg.get("method")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": PROTOCOL, "serverInfo": SERVER,
                                                            "capabilities": {"tools": {}}}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            p = msg.get("params") or {}
            try:
                out = self.call(p.get("name"), p.get("arguments") or {})
                text, err = json.dumps(out, ensure_ascii=False, indent=1), False
            except StudioError as e:
                text, err = str(e), True
            except Exception as e:  # noqa: BLE001 - an agent gets the error, the server keeps running
                text, err = f"{type(e).__name__}: {e}", True
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": err}}
        if mid is None:
            return None            # notifications (initialized, cancelled ...)
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--studio", default=os.environ.get("DUCK_STUDIO", "http://duck-7c42.local:8000"))
    a = ap.parse_args()
    srv = Server(Studio(a.studio, password=os.environ.get("DUCK_PASSWORD")))
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        out = srv.handle(msg)
        if out is not None:
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
