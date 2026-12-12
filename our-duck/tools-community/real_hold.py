import json,sys,math,os
names=['Lhip_yaw','Lhip_roll','Lhip_pitch','Lknee','Lankle','neck_pitch','head_pitch','head_yaw','head_roll','mouth','Rhip_yaw','Rhip_roll','Rhip_pitch','Rknee','Rankle']
D=math.degrees
def med(a): a=sorted(a); return a[len(a)//2]
show=[2,3,4,12,13,14,1,11,5,6]
print(f"{'file / segment':40s} {'sec':>5s} {'pitch':>6s} {'roll':>6s} | "+" ".join(f"{names[i]:>10s}" for i in show))
allseg=[]
for f in sys.argv[1:]:
    seg=[]; segs=[]
    for line in open(f):
        if '"robot.state"' not in line: continue
        p=json.loads(line)['params']
        ok = p['policy']=='held' and not p['safety']['fallen'] and max(abs(v) for v in p['velocities'])<0.05 and max(abs(v) for v in p['imu']['gyro'])<0.03
        if ok: seg.append(p)
        else:
            if len(seg)>=250: segs.append(seg)
            seg=[]
    if len(seg)>=250: segs.append(seg)
    for k,s in enumerate(segs):
        g=[x['safety']['gravity'] for x in s]
        pitch=med([D(math.atan2(v[0],-v[2])) for v in g]); roll=med([D(math.atan2(v[1],-v[2])) for v in g])
        if abs(pitch)>20 or abs(roll)>12: continue      # lying down / in his hands
        err=[med([D(x['joints'][i]-x['targets'][i]) for x in s]) for i in range(15)]
        if max(abs(e) for e in err)>20: continue        # motors off or sitting: the stand targets are not being held (bug found 2026-12-12: these periods were skewing the median)
        dur=s[-1]['t']-s[0]['t']
        allseg.append((pitch,roll,err))
        print(f"{os.path.basename(f)[:30]:30s} #{k:<2d}      {dur:5.0f} {pitch:+6.1f} {roll:+6.1f} | "+" ".join(f"{err[i]:+10.2f}" for i in show))
if allseg:
    print(f"{'MEDIAN of %d standing periods'%len(allseg):40s}       {med([a[0] for a in allseg]):+6.1f} {med([a[1] for a in allseg]):+6.1f} | "+" ".join(f"{med([a[2][i] for a in allseg]):+10.2f}" for i in show))
    print("targets in hold (deg):", [round(D(v),1) for v in s[0]['targets']])
