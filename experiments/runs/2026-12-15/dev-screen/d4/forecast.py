"""Development-only attribution. Leave one whole project out for scale and constant."""
import os,sys,json,datetime,time,math
from pathlib import Path
from statistics import mean
from collections import Counter
D=Path(__file__).resolve().parent
P=D.parent
sys.path.insert(0,str(P/'d3'))
from pressure import digest,read,lines,src,q,models,features,MODEL,D1,D2,ARMS,BUDGETS
D3='62d1efa85458cb22ac86f1c80dc85b6a82d5664ef6cd0fd1afaca6d703071c0c'
methods=['raw','scale','count']
def split(n):
    return 'empty' if not n else '1-10' if n<=10 else '11-20' if n<=20 else '21-50'
def estimate(pool,training):
    assert not set(pool)&set(training)
    assert not {k.split('-')[0] for k in pool}&{k.split('-')[0] for k in training}
    denom=math.fsum(v['raw'] for v in training.values())
    duration=math.fsum(v['actual'] for v in training.values())
    n=sum(v['n'] for v in training.values())
    assert min(denom,duration,n)>0
    factor=duration/denom
    per=duration/n
    fold={}
    for bug,(size,pred) in pool.items():
        t=time.perf_counter_ns()
        scaled=pred*factor
        ns=time.perf_counter_ns()-t
        fold[bug]=dict(raw=pred,scale=scaled,count=size*per,ns=ns)
    return fold,dict(scale=factor,per=per,n=n,training_defects=len(training))
def smoke():
    z,k=estimate({'A-1':(2,20)},{'B-2':dict(raw=30,actual=15,n=5)})
    assert k['per']==3 and z['A-1']['scale']==10 and z['A-1']['count']==6
    assert [split(n) for n in [0,10,11,20,21,50]]==['empty','1-10','11-20','11-20','21-50','21-50']
def observed(root,g,blocks,idx,jobs,reg,d3):
    import numpy as np
    raw={}
    for i in idx:
        for op in ['validate','generate','predict','evidence']:
            assert jobs[f'{op}-{g}-{i}']['status']=='completed'
        pred=root/'predictions'/f'{i}.jsonl'
        val=root/'validated'/f'{i}.jsonl'
        assert digest(pred)==jobs[f'predict-{g}-{i}']['sha256']
        assert digest(val)==jobs[f'validate-{g}-{i}']['sha256']
        by={(v['defect'],v['arm']):v for v in lines(pred)}
        estim={}
        for bug in blocks[i]:
            ids=by[bug,'light']['order'];xs=[]
            for cid in ids:
                c=read(root/'spool'/(cid+'.json'))
                assert c['defect']==bug and c['id']==cid
                xs.append(features(c)[0])
            costs=np.maximum(1,np.expm1(reg.predict(xs))).tolist() if ids else []
            assert math.isclose(math.fsum(costs),d3[bug]['sum'],abs_tol=1e-8)
            assert len(ids)==d3[bug]['n'] and len(ids)<=50
            for a,m in ARMS.values():
                for cid,secs in zip(ids,costs):
                    assert math.isclose(by[bug,m]['audit']['scores'][cid]/secs,by[bug,a]['audit']['scores'][cid],rel_tol=1e-7,abs_tol=1e-12)
            estim[bug]=dict(zip(ids,costs))
        truth={r['id']:r for r in lines(val)}
        assert sorted(truth)==sorted(k for costs in estim.values() for k in costs)
        for bug,values in estim.items():
            out=dict(n=len(values),raw=math.fsum(values.values()),actual=math.fsum(truth[k]['seconds'] for k in values))
            assert math.isclose(out['actual'],d3[bug]['actual'],abs_tol=1e-8)
            for key in ['compile','other']:
                ids=[k for k in values if (truth[k]['status']=='compile_failed')==(key=='compile')]
                out[key]=[len(ids),math.fsum(values[k] for k in ids),math.fsum(truth[k]['seconds'] for k in ids),
                          math.fsum(abs(values[k]-truth[k]['seconds']) for k in ids)]
            raw[bug]=out
    return raw
def evaluate(pool,projects,prior):
    rows={};folds={}
    for project in sorted(set(projects.values())):
        live={k:(r['n'],r['raw']) for k,r in pool.items() if projects[k]==project}
        train={k:r for k,r in pool.items() if projects[k]!=project}
        pred,folds[project]=estimate(live,train)
        for bug,f in pred.items():
            info=pool[bug]|f|dict(project=project,bucket=split(pool[bug]['n']),orders={})
            for a in ['light_cost','gate_cost']:
                v=prior[bug]['raw_'+a]
                assert not v[2] or v[4] and v[5]<600
                data=dict(rank=v[2],prep=v[8],budgets={})
                for b in BUDGETS:
                    act=info['actual']+v[8]>b
                    flags={}
                    for m in methods:
                        expected=info[m]+v[8]+(f['ns']/1e9 if m=='scale' else 0)
                        flags[m]=int(expected>b)
                    first=v[5] if v[2] else math.inf
                    assert int(first<=b)==v[3 if b==180 else 4]
                    after=first+f['ns']/1e9
                    data['budgets'][str(b)]=[int(act),flags,int(first<=b),int(after<=b),min(first,b),min(after,b)]
                info['orders'][a]=data
            rows[bug]=info
    return rows,folds
def stats(rows):
    totals={}
    for key in ['compile','other']:
        totals[key]=[sum(v[key][j] for v in rows) for j in range(4)]
    totals.update(defects=len(rows),nonempty=sum(x['n']>0 for x in rows),actual=math.fsum(x['actual'] for x in rows))
    for k in methods:
        err=[v[k]-v['actual'] for v in rows if v['n']]
        totals[k]=dict(bias=math.fsum(err),mae=mean(map(abs,err)) if err else None,over=sum(e>0 for e in err))
    return totals
def summarize(rows,folds):
    summary=dict(folds=folds,all=stats(list(rows.values())),budgets={})
    for key in ['bucket','project']:
        summary[key]={k:stats([r for r in rows.values() if r[key]==k]) for k in sorted({r[key] for r in rows.values()})}
    for a in ['light_cost','gate_cost']:
        ranks=[r['orders'][a]['rank'] for r in rows.values() if r['orders'][a]['rank']]
        arm=dict(positive=len(ranks),mrr=mean(1/r for r in ranks) if ranks else None,top1=ranks.count(1),
                 prep_ms=mean(r['orders'][a]['prep'] for r in rows.values())*1000,
                 scale_ns=mean(r['ns'] for r in rows.values()))
        for b in ['180','600']:
            vs={k:r['orders'][a]['budgets'][b] for k,r in rows.items()}
            rec=dict(actual_tight=sum(v[0] for v in vs.values()),hits=[sum(v[i] for v in vs.values()) for i in [2,3]],
                     mean_capped=[mean(v[i] for v in vs.values()) for i in [4,5]],
                     new_misses=sorted(k for k,v in vs.items() if v[0] and v[1]['raw'] and not v[1]['scale']))
            for m in methods:
                rec[m]=dict(fp=sum(v[1][m]>v[0] for v in vs.values()),fn=sum(v[1][m]<v[0] for v in vs.values()))
            arm[b]=rec
        summary['budgets'][a]=arm
    return summary
def main():
    smoke()
    if sys.argv[1:]==['test']:return
    assert sys.argv[1:]==['run'] and __debug__ and os.getpriority(os.PRIO_PROCESS,0)>=15 and os.environ['CUDA_VISIBLE_DEVICES']==''
    if (D/'summary.json').exists():
        assert read(D/'summary.json')['script']==digest(Path(__file__))
        print('record exists');return
    model=src.parent/'budgeted-repair-20261213/light.joblib'
    assert digest(model)==MODEL and digest(P/'dev70.json')==D1 and digest(P/'d2/summary.json')==D2
    assert digest(P/'d3/summary.json')==D3
    assert digest(P/'d3/pressure.py')==read(P/'d3/summary.json')['script']
    assert digest(P/'screen.py')==read(P/'dev70.json')['script']
    import joblib,sklearn
    _,reg,_=joblib.load(model)
    assert reg.n_jobs==1
    dev={s['id']:s['project'] for s in lines(src/'subjects.jsonl') if s['phase']=='development'}
    blocks=read(src/'blocks.json');idx=read(P/'dev70.json')['blocks'];jobs=read(q/'queue_state.json')['jobs']
    projects={bug:dev[bug] for i in idx for bug in blocks[i]}
    assert len(projects)==70 and len(set(projects.values()))==4 and max(idx)<70
    summary=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),python=sys.version.split()[0],
                 sklearn=sklearn.__version__,model=MODEL,d1=D1,d2=D2,d3=D3,script=digest(Path(__file__)),
                 plan=digest(D/'PLAN.md'),models={})
    data={}
    for g,(name,tag) in enumerate(zip(models,['qwen','deepseek'])):
        p=P/'d3'/(tag+'.json');prior=P/'d2'/(tag+'.json')
        assert digest(p)==read(P/'d3/summary.json')['models'][tag]['sha256']
        assert digest(prior)==read(P/'d2/summary.json')['models'][tag]['records_sha256']
        raw=observed(src/'pools'/name,g,blocks,idx,jobs,reg,read(p))
        assert set(raw)==set(projects)
        data[tag],folds=evaluate(raw,projects,read(prior))
        summary['models'][tag]=summarize(data[tag],folds)
    for tag,rows in data.items():
        dest=D/(tag+'.json')
        with dest.open('x') as f:f.write(json.dumps(rows,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
        summary['models'][tag]['sha256']=digest(dest)
    dest=D/'summary.json'
    with dest.open('x') as f:f.write(json.dumps(summary,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
    print(summary['utc'],'OK',digest(dest))
if __name__=='__main__':main()
