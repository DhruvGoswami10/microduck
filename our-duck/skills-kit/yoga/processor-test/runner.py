"""Run the nine-stage headstand on simulator data only. No hardware control interfaces."""
import ctypes as ct
import hashlib
import gzip
import json
import math
from pathlib import Path
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parent
# Stage, model, gate index, consecutive 50 Hz simulation samples
# Gates in order: pike, legs together, standing, split, mirrored split.
PHASES = [
    ('fold','fold',0,15), ('legs_together','legs-together',1,100),
    ('roll','backroll',2,15), ('settle','microduck-policies',2,50),
    ('fold2','fold',0,15), ('split','split',3,100),
    ('switch','switch',4,50), ('splitover','splitover',2,15),
    ('settle2','microduck-policies',2,50),
]

class Sim:
    def __init__(self):
        self.stage = self.matched = 0
    def accept(self, frame, gates):
        if frame == 0 and gates is None:
            return
        if not isinstance(gates,list) or len(gates)!=5 or not all(type(g) is bool for g in gates):
            raise ValueError('A full set of simulated contact and pose conditions is required')
        if self.stage == len(PHASES):
            return
        _,_,i,n=PHASES[self.stage]
        self.matched = self.matched+1 if gates[i] else 0
        if self.matched>=n:
            self.stage+=1
            self.matched=0

def require(ok):
    if not ok:
        raise ValueError('Simulator input or runtime check failed')

def run(replay):
    data = ROOT/'sim-models'
    manifest = json.loads((data/'sources.json').read_text())
    indices = {e['stage']:i for i,e in enumerate(manifest)}
    require(len(manifest)==7 and set(indices)=={s[1] for s in PHASES})
    lib=ct.CDLL(str(ROOT/'inference.so'))
    array_in=ct.c_float*61
    array_out=ct.c_float*14
    lib.start.argtypes=[]
    lib.load_model.argtypes=[ct.c_int,ct.c_char_p]
    lib.predict.argtypes=[ct.c_int,array_in,array_out]
    lib.finish.argtypes=[]
    lib.finish.restype=None
    require(lib.start()==0)
    for label,i in indices.items():
        path=data/label/'policy.onnx'
        require(hashlib.sha256(path.read_bytes()).hexdigest()==manifest[i]['sha256'])
        require(lib.load_model(i,bytes(path))==0)
    sims=[]
    error=0.
    ticks=[]
    times=[]
    frames=0
    source=gzip.open(ROOT/'preview.jsonl.gz','rt') if replay else sys.stdin
    for line in source:
        msg=json.loads(line)
        observations=msg['observations']
        require(msg['frame']==frames and frames<900)
        if frames==0:
            require(1<=len(observations)<=4)
            sims=[Sim() for _ in observations]
        require(len(sims)==len(observations)==len(msg['previous']))
        out={'stage':[],'values':[],'elapsed_us':[]}
        for j,(sim,obs) in enumerate(zip(sims,observations)):
            require(len(obs)==61 and all(math.isfinite(v) for v in obs))
            sim.accept(frames,msg['previous'][j])
            stage=sim.stage
            name,label,_,_=PHASES[min(stage,8)]
            if name=='switch': obs[48]=1.
            x,y=array_in(*obs),array_out()
            start=perf_counter_ns()
            require(lib.predict(indices[label],x,y)==0)
            us=(perf_counter_ns()-start)/1000
            times.append(us)
            require(all(math.isfinite(v) for v in y))
            out['values'].append(list(y))
            out['elapsed_us'].append(us)
            out['stage'].append(stage)
            if replay:
                require(msg['stage'][j]==stage and len(msg['expected'][j])==14)
                if stage==len(ticks): ticks.append(frames)
                error=max(error,max(abs(a-b) for a,b in zip(y,msg['expected'][j])))
        if not replay:
            print(json.dumps(out,allow_nan=False),flush=True)
        frames+=1
    lib.finish()
    require(frames==900)
    if replay:
        require(len(sims)==1 and sims[0].stage==9 and error<0.0001)
        print(json.dumps(dict(mode='recorded simulation observations only',frames=frames,models=len(indices),
            completed_stages=sims[0].stage,stage_boundaries=ticks,max_abs_error=error,
            median_inference_us=sorted(times)[len(times)//2],p99_inference_us=sorted(times)[int(len(times)*.99)],
            peak_inference_us=max(times))),flush=True)

if __name__=='__main__':
    require(sys.argv[1:] in (['--replay'],['--simulate']))
    run(sys.argv[1]=='--replay')
