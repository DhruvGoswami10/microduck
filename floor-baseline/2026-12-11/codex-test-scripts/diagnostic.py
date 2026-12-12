import json
import math
import socket
import sys
import time


class Rpc:
    def __init__(self):
        self.stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.stream.settimeout(.35)
        self.stream.connect('/run/robotd.sock')
        self.reader = self.stream.makefile('rb')
        self.request_id = 0

    def receive(self):
        return json.loads(self.reader.readline())

    def call(self, method, params=None):
        self.request_id += 1
        request = dict(jsonrpc='2.0', id=self.request_id, method=method, params=params or {})
        self.stream.sendall((json.dumps(request) + '\n').encode())
        message = self.receive()
        if message.get('id') != self.request_id or 'error' in message:
            raise RuntimeError(f'{method}: {message}')
        result = message['result']
        if isinstance(result, dict) and result.get('accepted') is False:
            raise RuntimeError(f'{method}: {result}')
        return result


def attitude(state):
    gx, gy, gz = state['safety']['gravity']
    return tuple(math.degrees(math.atan2(v, -gz)) for v in (gx, -gy))


def tilt(state):
    return math.degrees(math.acos(max(-1, min(1, -state['safety']['gravity'][2]))))


def quiet(state):
    return max(map(abs, state['imu']['gyro'])) < .22 and max(map(abs, state['move']['applied'])) < .012


def upright(state):
    return tilt(state) < 10 and not state['safety']['fallen'] and not state['safety']['limp']


def mark(label, state):
    pitch, roll = attitude(state)
    print(f'{label} robot_t={state["t"]:.3f} policy={state["policy"]} '
          f'pitch={pitch:+.1f} roll={roll:+.1f} fallen={state["safety"]["fallen"]}', flush=True)


def next_state():
    global latest
    message = feed.receive()
    if message.get('method') != 'robot.state':
        raise RuntimeError('state feed unavailable')
    state = message['params']
    if latest and not 0 < state['t'] - latest['t'] < .25:
        raise RuntimeError(f'Joint feed gap at robot_t={state["t"]:.3f}')
    latest = state
    return state


def await_still(predicate, span, timeout, allowed=None):
    start = time.monotonic()
    steady = None
    while time.monotonic() - start < timeout:
        x = next_state()
        if allowed and not allowed(x):
            mark('unexpected posture', x)
            raise RuntimeError('Posture exceeded the limit for this phase')
        if predicate(x):
            steady = x['t'] if steady is None else steady
            if x['t'] - steady >= span:
                return x
        else:
            steady = None
    raise RuntimeError(f'Pose did not settle: {latest["policy"]} / {tilt(latest):.1f}° tilt')


def no_input(state):
    return max(map(abs, state['move']['requested'])) < .012


def look_for_recovery(timeout):
    # Leave the native walking/recovery logic active at zero input while observing it.
    now = time.monotonic()
    steady = None
    crossed_fall = False
    while time.monotonic() - now < timeout:
        state = next_state()
        if time.monotonic() - now > .16 and not no_input(state):
            raise RuntimeError('Another movement input appeared during recovery')
        if state['safety']['fallen'] and not crossed_fall:
            mark('fall flag set, observing recovery at zero input', state)
            crossed_fall = True
        if upright(state) and quiet(state) and state['policy'] == 'walk':
            steady = state['t'] if steady is None else steady
            if state['t'] - steady >= 1.1:
                return crossed_fall, state
        else:
            steady = None
    raise RuntimeError('The duck did not return to a stable upright pose in the observation window')


def sit_cycle():
    mark('sit command', latest)
    print('sit response:', ctl.call('robot.do', {'skill':'sit_toggle'}))
    seated = await_still(lambda x: x['policy']=='sit' and quiet(x), .85, 5.5,
                         lambda x: no_input(x) and not x['safety']['fallen'] and abs(attitude(x)[1]) < 17)
    mark('seated stable', seated)
    print('rise response:', ctl.call('robot.do', {'skill':'sit_toggle'}))
    rose = await_still(lambda x: x['policy']=='walk' and upright(x) and quiet(x), 1.0, 7,
                       lambda x: no_input(x) and not x['safety']['fallen'] and abs(attitude(x)[1]) < 19)
    mark('rise completed', rose)


def skill(name):
    mark(f'{name} command', latest)
    print(f'{name} response:', ctl.call('robot.do', {'skill':name}))
    start = latest['t']
    seen = set()
    peak = 0
    fallen = False
    gyro_peak = 0
    stable_since = None
    while latest['t'] - start < 8.5:
        x = next_state()
        if not no_input(x):
            raise RuntimeError('Another movement input appeared during the skill')
        peak = max(peak, tilt(x))
        gyro_peak = max(gyro_peak, max(map(abs, x['imu']['gyro'])))
        fallen = fallen or x['safety']['fallen']
        if x['policy'] not in seen:
            mark(f'{name} phase', x)
            seen.add(x['policy'])
        if x['t'] - start > .8 and x['policy']=='walk' and upright(x) and quiet(x):
            stable_since = x['t'] if stable_since is None else stable_since
            if x['t'] - stable_since >= 1.1:
                mark(f'{name} settled', x)
                print(f'{name} peak tilt={peak:.1f}° gyro={gyro_peak:.2f} rad/s fall_flag={fallen} modes={sorted(seen)}')
                if seen == {'walk'}:
                    raise RuntimeError(f'{name} was acknowledged but no skill phase was observed')
                if fallen and name != 'roulade':
                    raise RuntimeError(f'{name} fell and then recovered; check the repaired joint before continuing')
                return
        else:
            stable_since = None
    raise RuntimeError(f'{name} did not settle within 8.5 s')


def pulse(label, vx, vy, yaw, span):
    mark(f'{label} command', latest)
    start = latest['t']
    origin = latest['odom']['position'][:2]
    missed_before = latest['loop']['missed']
    progress_mark = 10
    last_sent = start - 1
    most_applied = [0.0, 0.0, 0.0]
    while latest['t'] - start < span:
        x = next_state()
        for index, val in enumerate(x['move']['applied']):
            if abs(val) > abs(most_applied[index]):
                most_applied[index] = val
        if max(abs(a-b) for a,b in zip(x['move']['requested'], (vx,vy,yaw))) > .025 and x['t'] - start > .35:
            raise RuntimeError('Motion request did not match the pulse')
        if x['policy'] != 'walk' or x['safety']['fallen'] or tilt(x) > 10:
            mark(f'{label} cut short', x)
            break
        if span >= 30 and (math.dist(x['odom']['position'][:2], origin) > 2.4 or x['loop']['missed'] - missed_before > 8):
            mark(f'{label} travel or control-loop limit', x)
            break
        if x['t'] - start >= progress_mark:
            mark(f'{label} elapsed {progress_mark}s', x)
            progress_mark += 10
        if x['t'] - last_sent >= .045:
            ctl.call('robot.move', dict(vx=vx,vy=vy,vyaw=yaw))
            last_sent = x['t']
    ctl.call('robot.move', dict(vx=0,vy=0,vyaw=0))
    mark(f'{label} release', latest)
    print(f'{label} duration {latest["t"]-start:.3f} seconds', flush=True)
    print(f'{label} peak applied: {most_applied}', flush=True)
    fell, recovered = look_for_recovery(7)
    mark(f'{label} stable, fall_detected={fell}', recovered)
    if fell:
        raise RuntimeError(f'{label} fell and then recovered; check the repaired joint before continuing')


ctl, feed = Rpc(), Rpc()
latest = None
active = False
success = False
try:
    bus = ctl.call('robot.busStatus')
    native = bus['native']
    if not (bus['mode']=='motion' and bus['homed'] and bus['home_start_guard']['ready'] and bus['all_joints_fresh']
            and native['torque_enabled'] and native['imu_ready'] and not bus['policy_enabled']):
        raise RuntimeError('Expected a homed, torque-on hold and fresh sensors')
    feed.call('robot.subscribe', {'hz':50})
    held = await_still(lambda x: x['policy']=='held' and upright(x) and quiet(x) and no_input(x), .65, 3)
    mark('held preflight', held)
    active = True
    print('enable response:', ctl.call('robot.enable', {'on':True,'toggle':False}))
    ready = await_still(lambda x: x['policy']=='walk' and upright(x) and quiet(x) and no_input(x), 1.05, 5)
    mark('walk ready at zero input', ready)
    for name in sys.argv[1:]:
        if name == 'sit':
            sit_cycle()
        elif name == 'forward':
            pulse(name,.10,0,0,1.8)
        elif name == 'forward_normal':
            pulse(name,.20,0,0,1.6)
        elif name == 'forward_30s_slow':
            pulse(name,.15,0,0,30)
        elif name == 'reverse':
            pulse(name,-.13,0,0,1.3)
        elif name == 'side_left':
            pulse(name,0,.12,0,1.25)
        elif name == 'side_right':
            pulse(name,0,-.12,0,1.25)
        elif name == 'turn_left':
            pulse(name,0,0,.38,1.05)
        elif name == 'turn_right':
            pulse(name,0,0,-.38,1.05)
        else:
            if not bus['loaded_models'].get(name):
                raise RuntimeError(f'{name} has no loaded model')
            skill(name)
    success = True
except (RuntimeError,OSError,ValueError,KeyError) as exc:
    print('ABORT:', exc, flush=True)
finally:
    if active:
        try:
            stop = Rpc()
            print('zero intent:', stop.call('robot.stop'))
            current_feed = Rpc()
            current_feed.call('robot.subscribe', {'hz':25})
            sample = [current_feed.receive()['params'] for _ in range(8)]
            x = sample[-1]
            if all(upright(s) and quiet(s) for s in sample) and x['policy']=='walk':
                print('return to hold:', stop.call('robot.enable', {'on':False,'toggle':False}))
            elif all(s['safety']['fallen'] and quiet(s) for s in sample):
                print('motors relax on ground:', stop.call('robot.relax'))
            else:
                mark('zero intent, posture requires checking', x)
                success = False
        except (RuntimeError,OSError,ValueError,KeyError) as exc:
            print('FINAL STATE CHECK ERROR:', exc, flush=True)
            success = False
if not success:
    raise SystemExit(1)
