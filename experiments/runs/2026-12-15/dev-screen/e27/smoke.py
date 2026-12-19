"""Local synthetic checks, no development material or external programs."""
from pathlib import Path
from types import SimpleNamespace
from collections import Counter
import runpy,ast,tempfile,copy
D=Path(__file__).resolve().parent
z=runpy.run_path(str(D/'check.py'))
A=ARMS=z['A']
module=ast.parse((D/'trial.py').read_bytes())
names={'schedule','rank','tests','probe','remove_marker'}
module.body=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in names]
exec(compile(module,'trial.py','exec'))
for size in (14,15,16,21,22):
    assert all(sorted(schedule(n))==sorted(A) for n in range(size))
    for i in range(9):
        c=Counter(schedule(n)[i] for n in range(size))
        assert len(c)==9 and max(c.values())-min(c.values())<=1
def step(log,kind,cmd,repo,end):
    assert kind=='trigger' and not (repo/'failing_tests').exists()
    if cmd[-1]=='-r':assert cmd==['d4j','test','-r']
    else:assert cmd[2]=='-t'
    if flags:(repo/'failing_tests').write_text(flags,encoding='utf8')
    return dict(returncode=0,timeout=False,failures=fails,ns=1)
S=SimpleNamespace(exe='d4j',runstep=step,test_ok=lambda a:a['failures'] is not None)
with tempfile.TemporaryDirectory() as tmp:
    repo=Path(tmp)
    (repo/'failing_tests').write_text('--- A::test')
    for target,fails,flags,want in [('A::test',1,'','fallback'),('A::test',1,'--- A::test','fail'),
             ('A::test',1,'--- A::other','fallback'),(None,2,'--- A::x','fallback'),
             (None,2,'--- A::x\n--- B::y','fail'),(None,0,'','pass')]:
        assert probe(repo,target,999)['state']==want
def synthetic(m):
    assert rank(m)==('multi' if m in ('M0','M3') else 'light')
    b=dict(orders=dict(light=[0,1,2],multi=[2,1,0]),fee=dict(light=.1,multi=.2))
    pr=m in ('B1','B3','P','M3')
    ids=b['orders'][rank(m)]
    ok=dict(ns=1,failures=0,timeout=False,returncode=0)
    batches=[dict(original_fault=False,reason='ok',size=1 if m=='P' else 3)]*(3 if m=='P' else 1)
    d=dict(states=['reject' if i==0 else 'retain' for i in ids],batches=batches,checkout=ok,ns=1) if pr else None
    kinds=['compile_failed','tests_failed','passed']
    names=['A::a','B::b'];rows=[]
    for j,i in enumerate(ids):
        t=1000*(j+1)
        x=dict(i=i,status=kinds[i],stages={},probes=[],start_ns=t,finish_ns=t+200,end_ns=t+300,cleanup_ns=20)
        rows.append(x)
        if not i and pr:
            x['status']='syntax_failed';continue
        x['stages'].update(checkout=ok,apply=dict(ns=1),compile=ok)
        if i==0:
            x['stages']['compile']=dict(ok,diagnostic=True,returncode=1)
            continue
        for probe_name in tests(m,names):
            hit=i==1
            x['probes'].append(dict(ok,kind='relevant' if probe_name is None else 'trigger',state='fail' if hit else 'pass',reason='confirmed' if hit else 'clean',failures=int(hit)))
            if hit:
                x['status']='probe_failed'
                break
        else:x['stages']['full']=dict(ok,failures=int(i==1))
    v=dict(arm=m,rows=rows,parse=d,wall_ns=(8000 if m=='B0' else 5000),fee=b['fee'][rank(m)],session='a')
    labels=[(0,t,int(i==2)) for i,t in enumerate(kinds)]
    a=z['audit'](b,v,kinds,labels,2)
    assert not a['issues'] and a['known']==[2] and a['passed']==[2]
    altered=list(kinds);altered[1]='passed'
    assert z['audit'](b,v,altered,labels,2)['issues']
    if m=='B3':
        copied=copy.deepcopy(v)
        t=copied['rows'][2]['probes'][0]
        t.update(state='fallback',reason='identity',failures=1)
        assert 'probe_evidence_identity_2' in z['audit'](b,copied,kinds,labels,2)['issues']
    return a
rows={n:{m:synthetic(m) for m in A} for n in ('Csv-0','Gson-0','Codec-0','JacksonCore-0')}
meta={n:dict(triggers=2) for n in rows}
s=z['summarize'](rows,meta,meta)
assert s['comparisons']['B0_B3']['passes_time_rule']
assert not s['comparisons']['B3_M3']['extra_coverage']
rows['Csv-0']['B3']['caps']['600']['known']=[]
assert not z['summarize'](rows,meta,meta)['comparisons']['B0_B3']['passes_time_rule']
print('OK permutations, nine execution paths, stale evidence, early failures, identity, paired gates, loss')
