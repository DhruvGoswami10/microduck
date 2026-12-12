import json
import math
import socket
import sys
import time


class Link:
    def __init__(self):
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.settimeout(.28)
        self.socket.connect('/run/robotd.sock')
        self.reader = self.socket.makefile('rb')
        self.rid = 0

    def read(self):
        return json.loads(self.reader.readline())

    def call(self, method, params=None):
        self.rid += 1
        envelope = dict(jsonrpc='2.0', id=self.rid, method=method, params=params or {})
        self.socket.sendall((json.dumps(envelope) + '\n').encode())
        answer = self.read()
        if answer.get('id') != self.rid or 'error' in answer:
            raise RuntimeError(f'{method}: {answer}')
        value = answer['result']
        if isinstance(value, dict) and value.get('accepted') is False:
            raise RuntimeError(f'{method}: {value}')
        return value


def tilt(frame):
    gx, gy, gz = frame['safety']['gravity']
    return tuple(math.degrees(math.atan2(v,-gz)) for v in (gx,-gy))


def event(label, frame, **extra):
    p, r = tilt(frame)
    print(json.dumps(dict(event=label, t=round(frame['t'],3), pitch=round(p,2), roll=round(r,2),
                          policy=frame['policy'], fallen=frame['safety']['fallen'], **extra)), flush=True)


def read_state():
    global latest
    msg = feed.read()
    if msg.get('method') != 'robot.state':
        raise RuntimeError('Joint state unavailable')
    state = msg['params']
    if latest and not 0 < state['t'] - latest['t'] < .22:
        raise RuntimeError('State stream was interrupted')
    latest = state
    return state


def move(v):
    return ctl.call('robot.move', dict(vx=v,vy=0,vyaw=0))


def quiet_walk(x):
    return (x['policy']=='walk' and not x['safety']['fallen'] and not x['safety']['limp']
            and max(map(abs,tilt(x))) < 6.0 and max(map(abs,x['imu']['gyro'])) < .23
            and max(map(abs,x['move']['applied'])) < .012 and max(map(abs,x['move']['requested'])) < .01)


def initially_still(policy, span, timeout):
    t0 = time.monotonic()
    stable = None
    while time.monotonic()-t0 < timeout:
        x = read_state()
        p,r = tilt(x)
        steady = (x['policy']==policy and not x['safety']['fallen'] and not x['safety']['limp']
                  and abs(p)<9 and abs(r)<6 and max(map(abs,x['imu']['gyro']))<.23
                  and max(map(abs,x['move']['requested']))<.01)
        if steady and (policy=='held' or quiet_walk(x)):
            stable = x['t'] if stable is None else stable
            if x['t']-stable >= span:
                return x
        else:
            stable = None
    raise RuntimeError(f'{policy} did not settle at zero input')


def drive(forward, until, origin, taper=0.0):
    x=latest
    start=x['t']
    sent=start-1
    tmark=10
    reason='scheduled release'
    maxap=0.0
    while x['t']<until:
        p,r=tilt(x)
        if x['policy']!='walk' or x['safety']['fallen'] or x['safety']['limp']:
            reason='policy or fall limit'
            break
        if abs(p)>=10 or abs(r)>=9.3 or (max(abs(p),abs(r))>6 and max(map(abs,x['imu']['gyro'][:2]))>1.38):
            reason='tilt limit'
            break
        if math.dist(x['odom']['position'][:2],origin)>=1.65:
            reason='local travel limit'
            break
        if x['t']-start>.42 and any(abs(a-b)>.027 for a,b in zip(x['move']['requested'],(forward,0,0))):
            reason='input interrupted'
            break
        if x['t']-start>=tmark:
            event('walking progress',x,speed=forward,elapsed=tmark)
            tmark+=10
        maxap=max(maxap,abs(x['move']['applied'][0]))
        if x['t']>=sent+.045:
            move(forward)
            sent=x['t']
        x=read_state()
    event('release',x,speed=forward,duration=round(x['t']-start,3),reason=reason,max_applied=round(maxap,4),taper=taper)
    if taper and reason=='scheduled release':
        release_start=x['t']
        last=release_start-1
        while x['t']-release_start<taper:
            p,r=tilt(x)
            if x['policy']!='walk' or x['safety']['fallen'] or abs(p)>=10 or abs(r)>=9.3:
                event('release taper cut short',x)
                break
            if x['t']>=last+.045:
                move(forward*(1-(x['t']-release_start)/taper))
                last=x['t']
            x=read_state()
    move(0)
    event('zero requested',x,speed=forward)
    return reason


def observe_zero(until):
    start=latest['t']
    stable=None
    fell=False
    fallen_at=None
    while True:
        x=read_state()
        if x['t']-start>.2 and max(map(abs,x['move']['requested']))>.02:
            raise RuntimeError('Another movement input appeared in the release window')
        if x['safety']['fallen'] and not fell:
            fell=True
            fallen_at=x['t']
            event('fall at zero-input observation',x)
        if quiet_walk(x):
            stable=x['t'] if stable is None else stable
        else:
            stable=None
        if fell:
            if stable is not None and x['t']-stable >= .85 or x['t']-fallen_at >= 7:
                event('fall observation finished',x,settled=bool(stable is not None and x['t']-stable>=.85))
                raise RuntimeError('Fall ended the movement series')
        elif x['t']>=until:
            return stable is not None and x['t']-stable>=.72


latest=None
active=False
done=False
ctl=Link()
feed=Link()
mode=sys.argv[1] if len(sys.argv)>1 else 'sweep'
keep_walk=mode in ('sustained-keep','release-compare')
try:
    bus=ctl.call('robot.busStatus')
    n=bus['native']
    if not (bus['mode']=='motion' and bus['all_joints_fresh'] and n['torque_enabled'] and n['imu_ready']
            and (bus['home_start_guard']['ready'] or (keep_walk and bus['policy_enabled']))):
        raise RuntimeError(f'Physical HOME preflight unavailable: {bus.get("home_start_guard")}, torque={n["torque_enabled"]}')
    feed.call('robot.subscribe', {'hz':50})
    if not bus['policy_enabled']:
        event('hold baseline',initially_still('held',.9,3))
        active=True
        print(json.dumps(dict(event='enable',reply=ctl.call('robot.enable',dict(on=True,toggle=False)))),flush=True)
    start=initially_still('walk',1,5)
    active=True
    origin=start['odom']['position'][:2]
    if mode=='sweep':
        event('30-second window start',start)
        available=True
        for i,speed in enumerate((.10,.15,.20,.30)):
            phase_start=start['t']+i*7.5
            if not available:
                event('phase skipped; previous stop unsettled',latest,speed=speed)
            else:
                event('forward phase',latest,speed=speed,index=i+1)
                reason=drive(speed,phase_start+4.0,origin)
                if reason in ('local travel limit','input interrupted'):
                    event('remaining phases held at zero',latest,reason=reason)
                    observe_zero(start['t']+30)
                    break
            available=observe_zero(phase_start+7.5)
            event('stop window complete',latest,speed=speed,settled=available)
        event('30-second window end',latest,elapsed=round(latest['t']-start['t'],3))
    elif mode=='release-compare':
        for i,taper in enumerate((0.0,1.1,1.1,0.0)):
            start=initially_still('walk',.85,5)
            event('release comparison start',start,speed=.15,index=i+1,taper=taper)
            drive(.15,start['t']+3.4,origin,taper)
            observe_zero(latest['t']+7)
            event('release comparison stop',latest,index=i+1,taper=taper)
    else:
        speed=float(sys.argv[2])
        limit=float(sys.argv[3])
        if not .10 <= speed <= .20 or not 0 < limit <= 60:
            raise RuntimeError('Invalid sustained test command')
        event('continuous forward',latest,speed=speed,target_seconds=limit)
        drive(speed,start['t']+limit,origin)
        observe_zero(latest['t']+(7.0 if limit<=6 else 5.5))
        event('continuous stop observed',latest)
    done=True
except (RuntimeError,OSError,ValueError,KeyError) as exc:
    print(json.dumps(dict(event='test ended',detail=str(exc))),flush=True)
finally:
    if active:
        try:
            stop=Link()
            print(json.dumps(dict(event='zero intent',reply=stop.call('robot.stop'))),flush=True)
            watcher=Link()
            watcher.call('robot.subscribe', {'hz':25})
            xs=[watcher.read()['params'] for _ in range(10)]
            x=xs[-1]
            event('post-test state',x)
            if all(quiet_walk(s) for s in xs) and keep_walk:
                print(json.dumps(dict(event='kept Walk active at zero input')),flush=True)
            elif all(quiet_walk(s) for s in xs):
                print(json.dumps(dict(event='return to hold',reply=stop.call('robot.enable',dict(on=False,toggle=False)))),flush=True)
            elif all(y['safety']['fallen'] and max(map(abs,y['imu']['gyro']))<.28 for y in xs):
                print(json.dumps(dict(event='relax on floor',reply=stop.call('robot.relax'))),flush=True)
            elif x['policy']!='held':
                print(json.dumps(dict(event='zero input; verify physical pose')),flush=True)
        except (RuntimeError,OSError,ValueError,KeyError) as exc:
            print(json.dumps(dict(event='post-test state unavailable',detail=str(exc))),flush=True)
            done=False
if not done:
    raise SystemExit(1)
