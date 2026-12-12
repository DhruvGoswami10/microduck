"""Combine the walk sweeps into one table (added 2026-12-08 per Dhruv; replaced whole 2026-12-11 per Dhruv).

    aggregate.py            the 11 Dec runs (rec/x*-summary.txt): each walk with its own run settings
    aggregate.py cm         the 8 Dec runs (rec/cm-*-summary.txt): EVERY walk ran with the template's filter
                            (legs 0.7, head 0.5) by a packaging bug; kept only as the record of that run

Groups runs by batch, drive, body config and twin, and prints mean and range across runs. A run counts as a
FALL when its worst tip-back pitch is beyond -60 deg. New on 11 Dec: it reads the per-twin lines sweep.sh now
writes and (1) drops any twin that fell behind real time, (2) shows how many joint targets were clamped.
Twin runs vary from run to run: compare rows INSIDE one batch (the kqf row is the control), never across.
"""
import glob, os, re, statistics as st, sys
from collections import defaultdict

REC = os.path.expanduser("~/our-duck/twin/rec")
OLD = len(sys.argv) > 1 and sys.argv[1] == "cm"
ROWS = {"stepped back >=3 cm": "stepbacks", "tip-back pitch worst": "worst_pitch", "tip-back pitch median": "med_pitch",
        "odom move after stop (cm)": "odom_cm", "heading drift deg/s (+left)": "drift",
        "% time backing after Q": "back_after_q", "% time backing after E": "back_after_e",
        "L knee |err| walking (deg)": "lknee", "R knee |err| walking": "rknee", "true path length (twin)": "path_m",
        "forward stops (>=1.2 s quiet)": "stops"}
if OLD:
    FILES, COL = f"{REC}/cm-*-summary.txt", re.compile(r"cm-(?:gate|r\d+)-(his|held)(?:-[HAM])?-([a-z0-9]+)-([HAM])(?:\.|$)")
    TAGRE = re.compile(r"cm-(?:gate|r\d+)-(his|held)")
else:
    FILES, COL = f"{REC}/x[mvckrbilgoj]*-summary.txt", re.compile(r"x([mvckrbilgoj])\d+([he])[HAM]-([a-z0-9]+)-([HAM])(?:\.|$)")
    TAGRE = re.compile(r"x([mvckrbilgoj])\d+([he])[HAM]$")
BATCH = {"m": "main (filter only)", "v": "voltage scaling", "c": "joint-limit clamp", "k": "right knee", "r": "stop ramp",
         "b": "best-guess body (weak right knee + clamp)", "i": "IMU-tilt option: old (gravity only) vs fixed (full)",
         "l": "left hip tilt motor weak (with the duck's clamp)",
         "g": "RIGHT hip tilt motor weak (with the duck's clamp)",
         "o": "right knee zero offset (mis-zeroed knee)",
         "j": "turn-rate sensor offset (his duck: roll -0.85 deg/s while still)", "-": "8 Dec (wrong settings)"}
DRIVE = {"h": "his", "e": "held", "his": "his", "held": "held"}

data = defaultdict(lambda: defaultdict(list))   # (batch, drive, cfg, twin) -> metric -> [values]
notes = defaultdict(set)                        # twin label -> run settings text
slow = []                                       # twins dropped for falling behind real time
nodata = []                                     # twins whose summary has no step-back count
clamps = defaultdict(list)                      # (batch, drive, cfg, twin) -> clamped targets per run
for f in sorted(glob.glob(FILES)):
    tag = os.path.basename(f)[:-len("-summary.txt")]
    text = open(f).read()
    if not TAGRE.match(tag) or "done " not in text:
        continue
    lines = text.splitlines()
    bad = set()
    for line in lines:                          # per-twin lines written by sweep.sh
        m = re.match(r"([a-z0-9]+)-([HAM]): policies (\S+) \| (.*?) \| (voltage[^|]*) \| real-time factor ([0-9.]+), behind resets (\S+), target clamp (\w+), clamped targets (\S+)", line)
        if not m:
            continue
        label, cfg, pol, run, volt, rt, behind, clamp, n = m.groups()
        extra = re.search(r"(INJECTED trunk COM shift[^|]*?|COM as modelled), target clamp", line)
        weak = re.search(r"'weak': (\{[^}]*\})", line)
        drv = re.search(r"driver (--[^|]*?) \|", line)
        notes[label].add(f"{pol}: {run}; {volt.strip()}; target clamp {clamp}"
                         + (f"; weak {weak.group(1)}" if weak and weak.group(1) != "{}" else "")
                         + (f"; driver {drv.group(1).strip()}" if drv else ""))
        if float(rt) < 0.97:
            bad.add((label, cfg)); slow.append(f"{tag} {label}-{cfg}: real-time factor {rt}, behind resets {behind}")
        cm = COL.match(f"{tag}-{label}-{cfg}.")
        if cm and n.isdigit():
            b, d = (cm.group(1), cm.group(2)) if not OLD else ("-", cm.group(1))
            clamps[(b, DRIVE[d], cfg, label)].append(int(n))
    cols = re.split(r"\s{2,}", lines[0].strip())
    for line in lines[1:]:
        parts = re.split(r"\s{2,}", line.strip())
        if len(parts) < 2:
            continue
        key = next((v for k, v in ROWS.items() if parts[0].startswith(k)), None)
        if not key:
            continue
        for c, v in zip(cols, parts[1:]):
            mm = COL.match(c)
            if not mm:
                continue
            if OLD:
                b, d, pol, cfg = "-", mm.group(1), mm.group(2), mm.group(3)
            else:
                b, d, pol, cfg = mm.groups()
            if (pol, cfg) in bad:
                continue
            k = (b, DRIVE[d], cfg, pol)
            if key == "stepbacks":
                n, tot = v.split("/") if "/" in v else (v, "0")
                if not (n.strip().isdigit() and tot.strip().isdigit()):
                    nodata.append(f"{tag} {pol}-{cfg}: no step-back count ({v!r})")   # e.g. the twin never stood
                    continue
                data[k]["stepbacks"].append(int(n)); data[k]["stops"].append(int(tot))
            else:
                try:
                    data[k][key].append(float(v))
                except ValueError:
                    pass


def fmt(xs, d=1):
    if not xs:
        return "-"
    return f"{st.mean(xs):.{d}f}" + (f" [{min(xs):.{d}f}..{max(xs):.{d}f}]" if len(xs) > 1 else "")


ORDER = ["kqf", "kq", "kq2", "kq1", "kqfv0", "kq1v0", "kqfc", "kq1c", "kq1v0c", "kqfr6", "kqfr4", "kqfk", "kq1k", "lw5", "lwf",
         "lw823", "lw1", "lw1v0", "lw1c", "lw1v0c", "lw1k", "hw", "hw1", "hw1v0", "jc", "jc1", "jc1v0", "base", "w60", "w45",
         "f10", "y10", "y20", "y30"]
keys = sorted({(b, d, c) for (b, d, c, _) in data}, key=lambda k: ("mvckrbilgoj-".index(k[0]), k[1] != "his", "HAM".index(k[2])))
for b, drive, cfg in keys:
    print(f"\n== batch {BATCH[b]} | drive {drive} | body {cfg}")
    print(f"{'twin':7s} {'runs':>4s} {'falls':>5s} {'step-backs':>16s} {'worst pitch':>21s} {'drift deg/s':>18s} "
          f"{'%back after E':>14s} {'%back after Q':>14s} {'knee err L/R':>12s} {'clamped':>8s}")
    pols = [p for p in ORDER if (b, drive, cfg, p) in data] + sorted(p for (bb, dd, cc, p) in data if (bb, dd, cc) == (b, drive, cfg) and p not in ORDER)
    for p in pols:
        d = data[(b, drive, cfg, p)]
        runs = len(d.get("worst_pitch", []))
        falls = sum(1 for x in d.get("worst_pitch", []) if x < -60)
        sb, stops = d.get("stepbacks", []), d.get("stops", [])
        sbs = f"{st.mean(sb):.1f}/{int(max(stops))} [{min(sb)}..{max(sb)}]" if sb else "-"
        knee = f"{st.mean(d['lknee']):.0f}/{st.mean(d['rknee']):.0f}" if d.get("lknee") else "-"
        cl = clamps.get((b, drive, cfg, p))
        print(f"{p:7s} {runs:4d} {falls:5d} {sbs:>16s} {fmt(d.get('worst_pitch', [])):>21s} {fmt(d.get('drift', [])):>18s} "
              f"{fmt(d.get('back_after_e', []), 0):>14s} {fmt(d.get('back_after_q', []), 0):>14s} {knee:>12s} "
              f"{(str(round(st.mean(cl))) if cl else '-'):>8s}")
if notes:
    print("\n== what each twin ran with (from the files robotd read)")
    for label in [p for p in ORDER if p in notes] + sorted(set(notes) - set(ORDER)):
        for n in sorted(notes[label]):
            print(f"{label:7s} {n}")
print("\n== twins dropped for falling behind real time:", "none" if not slow else "")
for s in slow:
    print("  ", s)
print("== twins with no step-back count:", "none" if not nodata else "")
for s in nodata:
    print("  ", s)
