#!/usr/bin/env python3
"""Why does the duck lean back and move back? Read a duck_logger recording and look at the stops.
Added 2026-12-07 per Dhruv ("the main point of this test is to check ... the leaning back and why it's moving back").

  python3 lean_analysis.py RUN.jsonl

For every place where a forward walk command ends, it lines up the next 5 s and reports, averaged over all stops:
body tilt (pitch, + = nose down), body speed from the duck's own odometry (+ = forward), and what the hips, knees
and ankles do against what the walk asks for. Also the standing baseline and whether leaning back comes before
moving back. Odometry is robotd's own estimate, not a measured distance.
"""
import json
import math
import statistics as S
import sys

NAMES = ["L hip yaw", "L hip roll", "L hip pitch", "L knee", "L ankle", "neck pitch", "head pitch", "head yaw",
         "head roll", "mouth", "R hip yaw", "R hip roll", "R hip pitch", "R knee", "R ankle"]
SAG = {2: "L hip pitch", 3: "L knee", 4: "L ankle", 12: "R hip pitch", 13: "R knee", 14: "R ankle"}
D = math.degrees


def load(path):
    out = []
    for line in open(path, 'rb'):
        if b'"robot.state"' in line:
            try:
                out.append(json.loads(line)['params'])
            except ValueError:
                pass
    return out


def req(s):
    return (s.get('move') or {}).get('requested') or [0, 0, 0]


def pitch(s):
    g = s['safety']['gravity']
    return D(math.atan2(g[0], -g[2]))


def body_speed(a, b):
    dt = b['t'] - a['t']
    if dt <= 0:
        return None
    dx = b['odom']['position'][0] - a['odom']['position'][0]
    dy = b['odom']['position'][1] - a['odom']['position'][1]
    y = a['odom']['yaw']
    return (dx * math.cos(-y) - dy * math.sin(-y)) / dt


QUIET_S = 1.2   # a stop counts when no command follows for this long
LAG_S = 0.45    # lean -> speed pairing delay


def frame_after(st, i, seconds):
    """Index of the first frame at least `seconds` after frame i (None past the end)."""
    target = st[i]['t'] + seconds
    for j in range(i + 1, len(st)):
        if st[j]['t'] >= target:
            return j if st[j]['t'] - target < 0.2 else None
    return None


def quiet_for(st, moving, i, seconds):
    """No command from frame i for `seconds` of robotd time, and the recording lasts that long."""
    end = st[i]['t'] + seconds
    j = i
    while j < len(st) and st[j]['t'] < end:
        if moving[j]:
            return False
        j += 1
    return j < len(st)


def main(path):
    st = [s for s in load(path) if s.get('policy') == 'walk']
    if len(st) < 50:
        sys.exit('not enough walking frames')
    t0 = st[0]['t']
    speed = [None] + [body_speed(a, b) for a, b in zip(st, st[1:])]
    moving = [any(abs(x) > 0.01 for x in req(s)) for s in st]

    idle = [i for i, m in enumerate(moving) if not m]
    p_idle = sorted(pitch(st[i]) for i in idle)
    print(f'{path}: {len(st)} walk frames, {st[-1]["t"] - t0:.0f} s')
    if p_idle:
        print(f'standing (no command): pitch median {S.median(p_idle):+.1f} deg, leaning back more than 3 deg '
              f'{sum(1 for p in p_idle if p < -3) / len(p_idle) * 100:.0f} % of the time')

    stops = [i for i in range(1, len(st)) if moving[i - 1] and not moving[i] and req(st[i - 1])[0] > 0.05]
    # quiet for >= 1.2 s, by robotd's own clock (changed 2026-12-08 per Dhruv: it counted 40 frames, which
    # is 1.2 s only at the duck's ~34 Hz and 0.8 s at the twin's 50 Hz)
    stops = [i for i in stops if quiet_for(st, moving, i, QUIET_S)]
    print(f'forward stops followed by at least ~1 s of no command: {len(stops)}')
    if stops:
        bins = [(0, 0.5), (0.5, 1), (1, 2), (2, 3), (3, 5)]
        print('  after the stop   pitch   speed m/s   hip pitch err  knee err  ankle err (deg, L/R)')
        for lo, hi in bins:
            ps, vs, errs = [], [], {k: [] for k in SAG}
            for i in stops:
                ts = st[i]['t']
                for j in range(i, len(st)):
                    if moving[j]:
                        break
                    dt = st[j]['t'] - ts
                    if dt >= hi:
                        break
                    if dt >= lo:
                        ps.append(pitch(st[j]))
                        if speed[j] is not None:
                            vs.append(speed[j])
                        for k in SAG:
                            errs[k].append(D(st[j]['joints'][k] - st[j]['targets'][k]))
            if not ps:
                continue
            e = {k: S.median(v) for k, v in errs.items() if v}
            print(f'  {lo:3.1f}-{hi:3.1f} s      {S.median(ps):+5.1f}   {S.median(vs) if vs else float("nan"):+.3f}      '
                  f'{e[2]:+5.1f}/{e[12]:+5.1f}   {e[3]:+5.1f}/{e[13]:+5.1f}  {e[4]:+5.1f}/{e[14]:+5.1f}')
    # does leaning back come before moving back? (no-command frames only)
    pairs = []
    for i in idle:
        j = frame_after(st, i, LAG_S)   # 0.45 s later by time (was 15 frames; changed 2026-12-08 per Dhruv)
        if j is not None and not moving[j] and speed[j] is not None:
            pairs.append((pitch(st[i]), speed[j]))
    if len(pairs) > 30:
        back = [v for p, v in pairs if p < -2]
        level = [v for p, v in pairs if -1 <= p <= 1]
        if back and level:
            print(f'no command: speed ~0.45 s after leaning back >2 deg: {S.median(back):+.3f} m/s ({len(back)} frames); '
                  f'after standing level: {S.median(level):+.3f} m/s ({len(level)} frames)')


if __name__ == '__main__':
    main(sys.argv[1])
