"""D1 attribution and D2 paired replay, development only, standard library."""
import sys, os, time, math, hashlib, json, datetime
from collections import Counter
from pathlib import Path
from statistics import mean
D = Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import screen as d1
from screen import read, lines, digest, src, q, flag, models, arms
BASE = '69be619c6e4b4f50852a347e20dc33dd65fa9c00358f4d22ce60e6de86082e67'
# Stable move. Selection excludes all outcome fields.
def protect(order, scores, mask):
    if not order: return []
    first=min(order,key=lambda c:(mask[c],-scores[c],c))
    return [first]+[c for c in order if c!=first]

def test():
    assert protect([],{}, {})==[]
    o=['h','d','c','b','a']; s=dict(h=2,d=0,c=1,b=1,a=0)
    assert protect(o,s,dict.fromkeys(o,True))==o
    assert protect(o,s,dict.fromkeys(o,False)|{'h':True})==['b','h','d','c','a']
    assert protect(o,s,dict.fromkeys(o,True)|{'a':False})==['a','h','d','c','b']
    assert o==['h','d','c','b','a']

def metrics(order, truth, errors, overhead):
    diag=Counter(errors[c] for c in order[:5] if c in errors)
    ix=next((i for i,c in enumerate(order) if truth[c]['correct']==1),None)
    hit_time=math.inf if ix is None else overhead+sum(float(truth[c]['seconds']) for c in order[:ix+1])
    pre=[] if ix is None else [c for c in order[:ix] if c in errors]
    return [sum(diag.values()),sum(truth[c]['status']=='passed' for c in order[:5]),
            0 if ix is None else ix+1, int(hit_time<=180), int(hit_time<=600),
            round(min(600,hit_time),6), len(pre) if ix is not None else None,
            round(sum(float(truth[c]['seconds']) for c in pre),6) if ix is not None else None,
            round(overhead,9),diag]

def measure(name,base,blocks,jobs):
    root=src/'pools'/name
    records={}; fingerprint=hashlib.sha256()
    g=models.index(name)
    for i in base['blocks']:
        for op in ('generate','predict','validate','evidence'):
            j=jobs[f'{op}-{g}-{i}']
            assert j['status']=='completed'
            if op in ('predict','validate'):
                path=root/('validated' if op=='validate' else 'predictions')/f'{i}.jsonl'
                h=digest(path); assert h==j['sha256']
                fingerprint.update(h.encode())
        pred=lines(root/'predictions'/f'{i}.jsonl')
        assert set(r['defect'] for r in pred)==set(blocks[i])
        raw=lines(root/'validated'/f'{i}.jsonl')
        assert set(r['defect'] for r in raw)<=set(blocks[i])
        truth={r['id']:r for r in raw};assert len(truth)==len(raw)
        for bug in blocks[i]:
            ref=base['models'][name]['records'][bug]
            by={r['arm']:r for r in pred if r['defect']==bug}
            pool=by['light']['order']
            assert len(pool)==ref['n'] and sorted(pool)==sorted(c for c,v in truth.items() if v['defect']==bug)
            mask={}
            for cid in pool:
                c=read(root/'spool'/(cid+'.json'))
                assert c['id']==cid and c['defect']==bug
                e=[(r['file'],r['original'],s) for r,s in zip(c['regions'],c['replacements'],strict=True)]
                fingerprint.update(hashlib.sha256(json.dumps(e,sort_keys=True).encode()).digest())
                mask[cid]=flag(e)
            assert sum(mask.values())==ref['flagged']
            plans={}
            for a in arms+['gate_multi']:
                o=by[a]['order']; t=float(by[a]['resident'])
                assert sorted(o)==sorted(pool)
                start=time.perf_counter_ns()
                screened=sorted(o,key=mask.__getitem__)
                dt=time.perf_counter_ns()-start
                if a in arms:
                    plans['raw_'+a]=(o,t)
                    dt=ref['arms'][a][2]
                plans[a]=(screened,t+(ref['check_ns']+dt)/1e9)
            for a,m in [('gate_cost','gate_multi'),('light_cost','light')]:
                assert by[a]['audit']['selected']==by[m]['audit']['selected']
                sc=by[m]['audit']['scores']
                assert set(sc)==set(pool) and sorted(pool,key=lambda c:(-sc[c],c))==by[m]['order']
                o,overhead=plans[a]
                start=time.perf_counter_ns()
                p=protect(o,sc,mask)
                dt=time.perf_counter_ns()-start
                assert p[:1]==plans[m][0][:1] and sorted(p)==sorted(pool)
                plans['first_'+a]=(p,overhead+dt/1e9)
            # All orders have now been decided. Evaluate them against the original archived outcomes.
            errors={c:d1.diagnostics(root,truth[c]) for c in pool if truth[c]['status']=='compile_failed'}
            out={k:metrics(order,truth,errors,t) for k,(order,t) in plans.items()}
            for a in arms:
                for k,arm in enumerate(['raw_'+a,a]):
                    assert ref['arms'][a][k]==out[arm][:6],(bug,arm)
            records[bug]=out
    assert fingerprint.hexdigest()==base['models'][name]['input_sha256']
    return records

def summarize(rows,arm):
    vv=[r[arm] for r in rows.values()]
    ranks=[v[2] for v in vv if v[2]]
    stat=dict(defects=len(rows),positive=len(ranks),top1=ranks.count(1),
              mrr=round(mean(1/k for k in ranks),6) if ranks else None,
              mean180=round(mean(min(v[5],180) for v in vv),6),
              mean600=round(mean(v[5] for v in vv),6),
              first_errors=dict(sum((Counter(v[9]) for v in vv),Counter())))
    for j,k in [(0,'f5'),(1,'p5'),(3,'h180'),(4,'h600'),(6,'pre_fails'),(7,'pre_seconds'),(8,'overhead_s')]:
        stat[k]=round(sum(v[j] for v in vv if v[j]!=None),9)
    return stat

def sensitivity(d):
    if len(d)<2:return None
    drop={b:(sum(d.values())-v)/(len(d)-1) for b,v in d.items()}
    lo=min(drop,key=drop.get); hi=max(drop,key=drop.get)
    return {'full':round(mean(d.values()),7),'omit_min':[lo,round(drop[lo],7)],'omit_max':[hi,round(drop[hi],7)]}

def contrast(rows,a,b):
    rr={};td={};lost=[];worse=[];faster=[];slower=[]
    for bug,r in rows.items():
        x,y=r[a],r[b]
        assert bool(x[2])==bool(y[2])
        if x[2]:rr[bug]=1/x[2]-1/y[2]
        td[bug]=x[5]-y[5]
        if x[3]<y[3] or x[4]<y[4]:lost.append(bug)
        if x[2]>y[2]:worse.append(bug)
        if td[bug] < -0.001:faster.append(bug)
        if td[bug] > 0.001:slower.append(bug)
    return dict(delta_mrr=sensitivity(rr),delta_600=sensitivity(td),rank_losses=worse,hit_losses=lost,
                faster_over_ms=faster,slower_over_ms=slower)

def aggregate(rows):
    pairs=[(a,'raw_'+a) for a in arms]+[('multi','single'),('raw_multi','raw_single'),
        ('first_gate_cost','gate_cost'),('first_light_cost','light_cost'),
        ('first_gate_cost','first_light_cost'),('first_gate_cost','gate_multi'),('first_light_cost','light')]
    return {'arms':{a:summarize(rows,a) for a in next(iter(rows.values()))},
            'contrasts':{a+'-'+b:contrast(rows,a,b) for a,b in pairs}}

def main():
    test()
    if sys.argv[1:]==['test']:return
    assert sys.argv[1:]==['run'] and not os.environ.get('CUDA_VISIBLE_DEVICES')
    assert __debug__ and os.getpriority(os.PRIO_PROCESS,0)>=15
    dest=D/'summary.json'
    if dest.exists():
        assert read(dest)['script']==digest(Path(__file__))
        print('already recorded');return
    assert digest(D.parent/'dev70.json')==BASE
    base=read(D.parent/'dev70.json')
    assert base['protocol']==digest(D.parent/'PLAN.md') and base['script']==digest(D.parent/'screen.py')
    dev={r['id']:r['project'] for r in lines(src/'subjects.jsonl') if r['phase']=='development'}
    blocks=read(src/'blocks.json'); jobs=read(q/'queue_state.json')['jobs']
    assert base['group']=='dev70' and all(i<70 and set(blocks[i])<=dev.keys() for i in base['blocks'])
    cohort={b for i in base['blocks'] for b in blocks[i]}
    assert len(cohort)==70
    ts=datetime.datetime.now(datetime.timezone.utc).isoformat()
    summary=dict(utc=ts,d1=BASE,script=digest(Path(__file__)),plan=digest(D/'PLAN.md'),models={})
    for name in models:
        rows=measure(name,base,blocks,jobs)
        assert set(rows)==cohort
        per={}
        for project in sorted({dev[b] for b in rows}):
            subset={b:r for b,r in rows.items() if dev[b]==project}
            per[project]={a:summarize(subset,a) for a in next(iter(rows.values()))}
        short='qwen' if name==models[0] else 'deepseek'
        path=D/(short+'.json')
        data=json.dumps(rows,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n'
        with path.open('x') as f:f.write(data)
        summary['models'][short]=dict(records_sha256=digest(path),all=aggregate(rows),projects=per)
    with dest.open('x') as f:f.write(json.dumps(summary,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n')
    print(ts,'OK',digest(dest))
if __name__=='__main__':main()
