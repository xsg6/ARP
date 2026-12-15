"""D6: fixed cross-project development diagnostics with pre-generation controls."""
import sys,os,datetime,time,hashlib,json,math
from pathlib import Path
from statistics import mean
D=Path(__file__).resolve().parent
P=D.parent
X=P.parent/'expanded-validation-20261214'
B=P.parent/'budgeted-repair-20261213'/'new'/'controls'
D5='209e39bf49f84f02fd437f214b2db6d06659eb79a4746852aa401cd2b0b9ef12'
D1='69be619c6e4b4f50852a347e20dc33dd65fa9c00358f4d22ce60e6de86082e67'
ARMS=['gate_cost','light_cost']
METHODS=['pooled','local','count']
def read(f):return json.loads(f.read_bytes())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def lines(f):return (json.loads(s) for s in f.read_bytes().splitlines() if s)
def timestamp(t):return datetime.datetime.fromisoformat(t).timestamp()
def project(b):return b.split('-')[0]
def predict(n,t,p):
    return n*(t[0]+t[1]+p*t[2])
def trial(rank,first,extra,budget):
    t=first+extra if rank else math.inf
    return [int(t<=budget),min(budget,t)]
def smoke():
    assert predict(0,[1,2,3],0.8)==0 and predict(4,[1,2,4],0.5)==20
    assert trial(1,175,5,180)==[1,180] and trial(0,0,0,180)==[0,180]
    assert trial(2,175,6,180)==[0,180]
def data(model,g,indices,blocks,starts):
    rows={}
    for i in indices:
        start=min(starts[f'generate-{g}-{i}'],key=timestamp)
        for b in blocks[i]:
            gen=read(X/'pools'/model/'generation'/(b+'.json'))
            assert gen['model']==model and gen['phase']=='development' and gen['defect']==b
            n=gen['unique'];assert n==len(set(gen['ids']))==len(gen['ids'])
            c=[0.,0.,0.];seen=None;digest=None
            if n:
                control=B/(b+'-b.json')
                assert control.is_file() and not control.is_symlink()
                mtime=control.stat().st_mtime
                assert mtime<timestamp(start)
                seen=datetime.datetime.fromtimestamp(mtime,datetime.timezone.utc).isoformat()
                r=read(control)
                assert r['variant']=='b' and r['defect']==b and r['id']==b+'-b'
                c=[float(r[k+'_seconds']) for k in ['checkout','compile','test']]
                assert all(math.isfinite(t) and t>0 for t in c)
                digest=sha(control)
            rows[b]=dict(n=n,seconds=c,control_sha256=digest,control_mtime=seen,first_generation=start)
    return rows
def fit(train,stats):
    projs={project(b) for b in train}
    assert len(projs)==3 and projs==set(stats)
    n=sum(r['n'] for r in train.values())
    assert n==sum(t['candidates'] for t in stats.values())
    prob=sum(t['test_count'] for t in stats.values())/n
    pooled=[math.fsum(r['seconds'][i]*r['n'] for r in train.values())/n for i in range(3)]
    return dict(n=n,p=prob,avg=pooled,per=math.fsum(t['full']['seconds'] for t in stats.values())/n)
def build(rows,stats):
    folds={}
    for target in sorted({project(b) for b in rows}):
        train={b:t for b,t in rows.items() if project(b)!=target}
        fitinfo=fit(train,{k:v for k,v in stats.items() if k!=target})
        folds[target]=fitinfo
        for b,x in rows.items():
            if project(b)!=target:continue
            assert b not in train
            n=x['n'];p=fitinfo['p'];t=x['seconds']
            start=time.perf_counter_ns()
            local=predict(n,t,p)
            ns=time.perf_counter_ns()-start if n else 0
            x['ns']=ns
            x['pred']=dict(local=local,pooled=predict(n,fitinfo['avg'],p),count=n*fitinfo['per'])
    return folds

def evaluate(rows,prior):
    assert set(rows)==set(prior)
    for b,r in rows.items():
        v=prior[b];assert v['n']==r['n']
        r['actual']=v['full'];r['arms']={}
        inc=r['ns']/1e9;fee=math.fsum(r['seconds'])
        for a in ARMS:
            orig=v['arms'][a]; rank,h180,h600,t180,t600=orig['full']
            assert not rank or h600 and t600<600
            out={'rank':rank,'prep':orig['prep']}
            for budget,hit,first in [(180,h180,t180),(600,h600,t600)]:
                assert [hit,first]==trial(rank,t600,0,budget)
                vals={}
                for context,cost in [('reuse',0),('extra',fee)]:
                    head=orig['prep']+inc+cost
                    tight=int(head+r['actual']>budget)
                    flags={m:int(head+r['pred'][m]>budget) for m in METHODS}
                    vals[context]=[tight,flags,*trial(rank,t600,inc+cost,budget)]
                out[str(budget)]=vals
            r['arms'][a]=out
def error(r,m):return abs(r['pred'][m]-r['actual'])
def stats(rows):
    data={k:v for k,v in rows.items() if v['n']}
    err={m:mean(error(r,m) for r in data.values()) for m in METHODS}
    out=dict(nonempty=len(data),mae=err)
    for m in ['pooled','count']:
        diff={b:error(r,'local')-error(r,m) for b,r in data.items()}
        least=min(diff,key=diff.get)
        out[m]=dict(delta=mean(diff.values()),max_loo=mean(j for i,j in diff.items() if i!=least),
                    omit=least,worse=sorted(b for b,j in diff.items() if j>0),worst=max(diff,key=diff.get))
    return out
def report(rows,folds):
    out=dict(folds=folds,overall=stats(rows),projects={},arms={},
             fee_s=mean(sum(r['seconds']) for r in rows.values()),avg_ns=mean(r['ns'] for r in rows.values()))
    for p in folds:out['projects'][p]=stats({b:r for b,r in rows.items() if project(b)==p})
    for a in ARMS:
        vals={b:r['arms'][a] for b,r in rows.items()}
        ranks=[v['rank'] for v in vals.values() if v['rank']]
        ar=dict(mrr=mean(1/j for j in ranks) if ranks else None,known=len(ranks),top1=ranks.count(1),
                prep_ms=1000*mean(v['prep'] for v in vals.values()))
        for b in ['180','600']:
            ar[b]={}
            for c in ['reuse','extra']:
                vv={bug:v[b][c] for bug,v in vals.items()}
                stat=dict(tight=sum(v[0] for v in vv.values()),hits=sum(v[2] for v in vv.values()),
                          capped_s=mean(v[3] for v in vv.values()))
                for m in METHODS:
                    stat[m]=dict(fp=sorted(k for k,v in vv.items() if not v[0] and v[1][m]),
                                 fn=sorted(k for k,v in vv.items() if v[0] and not v[1][m]))
                stat['new_misses']=sorted(set(stat['local']['fn'])-set(stat['pooled']['fn']))
                ar[b][c]=stat
        out['arms'][a]=ar
    return out
def main():
    smoke()
    if sys.argv[1:]==['test']:return
    assert sys.argv[1:]==['run'] and __debug__ and os.getpriority(os.PRIO_PROCESS,0)>=15
    assert os.environ.get('CUDA_VISIBLE_DEVICES')==''
    dest=D/'summary.json'
    if dest.exists():
        assert read(dest)['script']==sha(Path(__file__))
        print('already recorded');return
    assert sha(P/'d5/summary.json')==D5 and sha(P/'dev70.json')==D1
    summary=read(P/'d5/summary.json')
    ids={s['id'] for s in lines(X/'subjects.jsonl') if s['phase']=='development'}
    blocks=read(X/'blocks.json')
    idx=[i for i,v in enumerate(blocks) if i<70 and set(v)<=ids]
    cohort={k for i in idx for k in blocks[i]}
    assert len(idx)==24 and len(cohort)==70 and len({project(k) for k in cohort})==4
    starts={f'generate-{g}-{i}':[] for i in idx for g in [0,1]}
    for event in lines(X/'events.jsonl'):
        if event['what']=='task_start' and event['job'] in starts:
            starts[event['job']].append(event['utc'])
    assert all(starts.values())
    info=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),d1=D1,d5=D5,
              python=sys.version.split()[0],script=sha(Path(__file__)),plan=sha(D/'PLAN.md'),models={})
    planned={}
    for g,model in enumerate(read(X/'protocol.json')['generation']['names']):
        tag=['qwen','deepseek'][g]
        rows=data(model,g,idx,blocks,starts)
        assert set(rows)==cohort
        folds=build(rows,summary['models'][tag]['projects'])
        planned[tag]=(rows,folds)
    # Only now join current-defect outcomes, so no labels or actual times set a forecast.
    for tag,(rows,folds) in planned.items():
        f=P/'d5'/(tag+'.json')
        assert sha(f)==summary['models'][tag]['sha256']
        evaluate(rows,read(f))
        info['models'][tag]=report(rows,folds)
    for tag,(rows,_) in planned.items():
        f=D/(tag+'.json')
        with f.open('x') as fp:fp.write(json.dumps(rows,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
        info['models'][tag]['sha256']=sha(f)
    with dest.open('x') as fp:fp.write(json.dumps(info,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
    print(info['utc'],'OK',sha(dest))
if __name__=='__main__':main()
