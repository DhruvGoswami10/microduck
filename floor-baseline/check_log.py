#!/usr/bin/env python3
"""Check floor-baseline logs from duck_logger.py.

Added 2026-12-07 per Dhruv ("if the baseline is not good then let me know").

  check_log.py RUN.jsonl [--min-seconds N]     one run: summary + GOOD / REDO
  check_log.py --dry-run CHECK.health.txt CHECK.jsonl
                                               does the logger itself hurt the control loop?
  check_log.py --compare DIR                   are the runs in DIR comparable to each other?

Feed fields (t, policy, safety.gravity/fallen, control_loop.missed, odom) come from robotd's
source (11 Oct clone); robotd 0.15.1 may differ, so a missing field is reported, never guessed.
Health numbers come from `robotctl health` text (format seen on the duck, 6 Dec 2026).
Pitch: + = nose down, - = leaning back (same sign as the 5 Dec IMU check).
"""
import glob
import json
import math
import os
import re
import statistics
import sys

GAP_S = 0.1          # a frame later than this counts as a gap (feed is 50 Hz = 0.02 s)
BAD_GAP_S = 0.5      # any gap this long = REDO (a fall or a stumble could hide in it)
STILL_S = 10.0       # the run should start with 10 s standing still: the lean reading


def load(path):
    frames, cpu, marks, bad = [], [], [], 0
    with open(path, "rb") as fh:
        for raw in fh:
            try:
                msg = json.loads(raw)
            except ValueError:
                bad += 1
                continue
            if not isinstance(msg, dict):
                bad += 1
            elif msg.get("method") == "robot.state" and isinstance(msg.get("params"), dict):
                frames.append(msg["params"])
            elif msg.get("k") == "cpu":
                cpu.append(msg)
            elif "k" in msg or "id" in msg:
                marks.append(msg)
    return frames, cpu, marks, bad


def dig(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def pitch_deg(g):
    if isinstance(g, list) and len(g) == 3 and all(isinstance(v, (int, float)) for v in g):
        gx, _, gz = g
        return math.degrees(math.atan2(gx, -gz))
    return None


def summarize(path, min_seconds=20.0):
    frames, cpu, marks, bad = load(path)
    s = {"file": os.path.basename(path), "frames": len(frames), "bad_lines": bad, "problems": [], "notes": []}
    start = next((m for m in marks if m.get("k") == "start"), {})
    end = next((m for m in marks if m.get("k") == "end"), {})
    err = next((m for m in marks if m.get("k") == "error"), None)
    sub = next((m for m in marks if m.get("id") == 1), None)
    hz_req = start.get("hz", 50)
    if err:
        s["problems"].append(f"logger could not start: {err.get('error')}")
    if sub and "error" in sub:
        s["problems"].append(f"robotd refused the feed: {sub['error']}")
    if not frames:
        s["problems"].append("no state frames arrived")
        return s
    ts = [f.get("t") for f in frames]
    if all(isinstance(t, (int, float)) for t in ts):
        dur = ts[-1] - ts[0]
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        s["seconds"] = round(dur, 1)
        s["rate_hz"] = round((len(ts) - 1) / dur, 1) if dur > 0 else 0.0
        s["gaps"] = sum(1 for g in gaps if g > GAP_S)
        s["max_gap_s"] = round(max(gaps), 3) if gaps else 0.0
        if dur < min_seconds:
            s["problems"].append(f"only {dur:.0f} s recorded (want at least {min_seconds:.0f})")
        if s["max_gap_s"] > BAD_GAP_S:
            s["problems"].append(f"feed gap of {s['max_gap_s']} s")
        # robotd 0.15.1 streams about 34 Hz even when asked for 50 (measured 7 Dec), so only a much lower rate is a fault
        if s["rate_hz"] < 0.6 * hz_req:
            s["problems"].append(f"feed rate {s['rate_hz']} Hz, asked {hz_req}")
    else:
        s["problems"].append("frames have no time field 't' (robotd changed the feed)")
        ts = None
    silences = sum(1 for m in marks if m.get("k") == "silence")
    if silences:
        s["problems"].append(f"{silences} s with no feed at all")
    if end.get("why") not in (None, "max seconds", "mac hung up"):
        s["notes"].append(f"feed ended: {end.get('why')}")

    # robotd 0.15.1 names it "loop"; the 11 Oct source called it "control_loop" (changed 2026-12-07 per Dhruv)
    missed = [dig(f, "loop", "missed") if isinstance(f.get("loop"), dict) else dig(f, "control_loop", "missed") for f in frames]
    if all(isinstance(m, (int, float)) for m in missed) and s.get("seconds"):
        d = missed[-1] - missed[0]
        s["missed_ticks"] = d
        s["missed_pct"] = round(100.0 * d / max(1.0, s["seconds"] * 50.0), 2)
    else:
        s["notes"].append("no control_loop.missed in the feed")

    pol = {}
    for f in frames:
        p = f.get("policy")
        pol[str(p)] = pol.get(str(p), 0) + 1
    s["policy_s"] = {k: round(v / max(s.get("rate_hz") or hz_req, 1), 1) for k, v in pol.items()}

    fallen = [dig(f, "safety", "fallen") for f in frames]
    s["falls"] = sum(1 for a, b in zip(fallen, fallen[1:]) if b is True and a is not True)

    pitches = [pitch_deg(dig(f, "safety", "gravity")) for f in frames]
    if any(p is not None for p in pitches):
        if ts:
            still = [p for p, t in zip(pitches, ts) if p is not None and t - ts[0] <= STILL_S]
        else:
            still = [p for p in pitches[: int(STILL_S * hz_req)] if p is not None]
        if still:
            s["lean_first10s_deg"] = round(statistics.median(still), 1)
        by = {}
        for f, p in zip(frames, pitches):
            if p is not None:
                by.setdefault(str(f.get("policy")), []).append(p)
        s["lean_by_policy_deg"] = {k: round(statistics.median(v), 1) for k, v in by.items()}
    else:
        s["problems"].append("no IMU gravity in the feed (no lean reading)")

    pos = [dig(f, "odom", "position") for f in frames]
    pos = [p for p in pos if isinstance(p, list) and len(p) >= 2]
    if len(pos) > 1:
        s["odom_path_m"] = round(sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pos, pos[1:])), 2)
    yaws = [dig(f, "odom", "yaw") for f in frames]
    if yaws and all(isinstance(y, (int, float)) for y in yaws):
        s["odom_yaw_change_deg"] = round(math.degrees(yaws[-1] - yaws[0]), 1)

    temps = [max(t for t in c.get("temp_mC") or [] if isinstance(t, int)) / 1000.0
             for c in cpu if any(isinstance(t, int) for t in c.get("temp_mC") or [])]
    khz = [c.get("khz") for c in cpu if isinstance(c.get("khz"), int)]
    if temps:
        s["cpu_max_c"] = round(max(temps), 1)
    if khz:
        top = max(khz)
        s["cpu_min_mhz"] = min(khz) // 1000
        s["cpu_throttled_pct"] = round(100.0 * sum(1 for k in khz if k < top) / len(khz))
        if s["cpu_throttled_pct"] > 25:
            s["notes"].append(f"CPU below full clock {s['cpu_throttled_pct']} % of the time")
    if s.get("missed_pct", 0) > 5:
        s["notes"].append(f"control loop missed {s['missed_pct']} % of ticks")
    if bad:
        s["notes"].append(f"{bad} unreadable lines")
    return s


HEALTH_RE = {
    "battery_v": re.compile(r"battery\s+([\d.]+)\s*V"),
    "motors_max_c": re.compile(r"motors\s+([\d.]+)\s*°C max"),
    "cpu_c": re.compile(r"\bcpu\s+([\d.]+)\s*°C"),
    "loop": re.compile(r"loop\s+([\d.]+) of ([\d.]+) Hz\D+(\d+) ticks\D+(\d+) missed"),
}


def parse_health(text):
    out = {}
    for key, rx in HEALTH_RE.items():
        m = rx.search(text)
        if not m:
            continue
        if key == "loop":
            out["loop_hz"], out["loop_target_hz"] = float(m.group(1)), float(m.group(2))
            out["ticks"], out["missed"] = int(m.group(3)), int(m.group(4))
        else:
            out[key] = float(m.group(1))
    return out


def verdict(s):
    return "REDO" if s["problems"] else "GOOD"


def show(s):
    print(f"{s['file']}: {verdict(s)}")
    for k in ("seconds", "frames", "rate_hz", "gaps", "max_gap_s", "missed_ticks", "missed_pct", "policy_s",
              "falls", "lean_first10s_deg", "lean_by_policy_deg", "odom_path_m", "odom_yaw_change_deg",
              "cpu_max_c", "cpu_min_mhz", "cpu_throttled_pct"):
        if k in s:
            print(f"  {k:22} {s[k]}")
    for p in s["problems"]:
        print(f"  REDO because: {p}")
    for n in s["notes"]:
        print(f"  note: {n}")


def dry_run(health_path, jsonl_path, min_seconds=5.0):
    """Health blocks: OFF start, OFF +10 s, ON +2 s, ON +12 s. Compare missed-tick rates."""
    blocks = re.split(r"^== .*$", open(health_path, encoding="utf-8").read(), flags=re.M)[1:]
    h = [parse_health(b) for b in blocks]
    ok = True
    if len(h) < 4 or any("ticks" not in x for x in h[:4]):
        print("dry run: could not read the loop line from robotctl health"); return False
    off = (h[1]["missed"] - h[0]["missed"]) / max(1, h[1]["ticks"] - h[0]["ticks"])
    on = (h[3]["missed"] - h[2]["missed"]) / max(1, h[3]["ticks"] - h[2]["ticks"])
    print(f"missed ticks: logger off {100 * off:.2f} %, logger on {100 * on:.2f} %")
    print(f"loop: {h[3].get('loop_hz')} of {h[3].get('loop_target_hz')} Hz with the logger on")
    if on > off + 0.005 or h[3].get("loop_hz", 0) < 0.98 * h[3].get("loop_target_hz", 50):
        print("LOGGER HURTS THE LOOP: record at a lower rate (./record.sh <surface> 900 25)"); ok = False
    s = summarize(jsonl_path, min_seconds=min_seconds)
    show(s)
    if s["problems"]:
        ok = False
    print("dry run:", "OK, ready to record" if ok else "NOT OK")
    return ok


def compare(d):
    runs = []
    for p in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
        if os.path.basename(p).startswith("check-"):
            continue
        s = summarize(p)
        b = p[:-len(".jsonl")]
        for tag in ("start", "end"):
            hp = f"{b}.health-{tag}.txt"
            if os.path.exists(hp):
                s[f"health_{tag}"] = parse_health(open(hp, encoding="utf-8").read())
        runs.append(s)
    if not runs:
        print("no runs in", d); return
    for s in runs:
        hs, he = s.get("health_start", {}), s.get("health_end", {})
        print(f"{s['file']:28} {verdict(s):4}  {s.get('seconds', '?'):>6} s  "
              f"battery {hs.get('battery_v', '?')}->{he.get('battery_v', '?')} V  "
              f"motors {he.get('motors_max_c', '?')} C  cpu min {s.get('cpu_min_mhz', '?')} MHz  "
              f"missed {s.get('missed_pct', '?')} %  lean {s.get('lean_first10s_deg', '?')} deg  "
              f"falls {s.get('falls', '?')}  policies {sorted(s.get('policy_s', {}))}")
    diffs = []
    pols = {tuple(sorted(s.get("policy_s", {}))) for s in runs}
    if len(pols) > 1:
        diffs.append("runs used different walk/stand policies")
    bats = [s["health_start"]["battery_v"] for s in runs if "battery_v" in s.get("health_start", {})]
    if len(bats) > 1 and max(bats) - min(bats) > 0.3:
        diffs.append(f"battery at start differs by {max(bats) - min(bats):.2f} V (keep within 0.3 V)")
    mhz = [s["cpu_min_mhz"] for s in runs if "cpu_min_mhz" in s]
    if len(mhz) > 1 and max(mhz) - min(mhz) > 400:
        diffs.append("one run had a throttled CPU and another did not")
    for s in runs:
        if s["problems"]:
            diffs.append(f"{s['file']} needs a redo")
    print("COMPARABLE" if not diffs else "NOT COMPARABLE: " + "; ".join(diffs))


def main(argv):
    if len(argv) >= 3 and argv[0] == "--dry-run":
        return 0 if dry_run(argv[1], argv[2]) else 1
    if len(argv) >= 2 and argv[0] == "--compare":
        compare(argv[1]); return 0
    if argv:
        mins = float(argv[argv.index("--min-seconds") + 1]) if "--min-seconds" in argv else 20.0
        s = summarize(argv[0], min_seconds=mins)
        show(s)
        return 0 if not s["problems"] else 1
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
