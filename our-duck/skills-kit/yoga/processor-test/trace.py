"""Run the pinned evaluator with Mac physics. Optionally substitute the Radxa's inference results."""
import sys,os,json,pathlib,runpy,subprocess,shlex,gzip,contextlib,time
import numpy as np
path=pathlib.Path
R=path(os.environ['R'])
lab=path(os.environ['LAB'])
kit=lab/'20 Our Duck'/'skills-kit'/'yoga'
mode, source = sys.argv[1:3]
assert source in {'preview','hd20','hd30'}
assert mode in {'collect','board'}
out=path.cwd()/f'{source}-{mode}'
sys.path[:0]=[str(R/'reference/tools'),str(R/'reference/microduck_rl/src')]
import routine_full as rt
import torch
step=rt.RslRlVecEnvWrapper.step
N=1 if source=='preview' else 4
keys=['pike','legs_together','standing','split','mirrored']
host=None
latencies=[]
def measure(self, actions, *args, **kwargs):
    ctx=sys._getframe(1).f_locals
    assert ctx['env'].step_dt==0.02 and self is ctx['w']
    i=ctx['i']
    states=ctx['obs']['actor'].detach().cpu().numpy()
    assert states.shape==(N,61)
    def gates(j):
        return [bool(ctx['cond'][k][j]) for k in keys] if i else None
    payload={'frame': i, 'observations':states.tolist(), 'previous': [gates(j) for j in range(N)]}
    stages=ctx['stage'].tolist()
    if host is not None:
        start=time.monotonic()
        host.stdin.write(json.dumps(payload,allow_nan=False)+'\n')
        host.stdin.flush()
        received=json.loads(host.stdout.readline())
        latencies.append(round(1000*(time.monotonic()-start),3))
        assert received['stage']==stages,(received['stage'],stages,i)
        actions=torch.tensor(received['values'],dtype=torch.float32)
        payload['elapsed_us']=received['elapsed_us']
    payload.update(expected=actions.numpy().tolist(),stage=stages)
    record.write(json.dumps(payload,allow_nan=False)+'\n')
    return step(self,actions,*args,**kwargs)
rt.RslRlVecEnvWrapper.step=measure
script=kit/'simulate_headstand.py' if N==1 else R/'check_hd.py'
args = [str(R/'reference'),'--seed','1'] if N==1 else [str(lab), '4' if source=='hd20' else '6', '--seed','0']
sys.argv=[str(script),*args,'--episodes',str(N),'--report',str(out)+'.json']
with contextlib.ExitStack() as stack:
    record=stack.enter_context(gzip.open(str(out)+'.jsonl.gz','wt',compresslevel=2))
    if mode=='board':
        host=stack.enter_context(subprocess.Popen(shlex.split(os.environ['BOARD'])+['cd /home/radxa/.local/share/microduck/yoga-sim-ffc71480 && exec nice -n 15 python3 runner.py --simulate'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True))
        stack.callback(host.stdin.close)
    runpy.run_path(str(script),run_name='__main__')
    if host is not None:
        host.stdin.close()
        assert host.wait(timeout=10)==0
        print('Simulated frames, wall-clock round trip in ms',len(latencies),np.percentile(latencies,[50,95,100]))
