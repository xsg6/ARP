"""D3 frozen budget-pressure test. This script never trains or runs validation."""
from pathlib import Path
from statistics import mean
from collections import Counter
import os, sys, datetime, json, hashlib, re, math, time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from screen import digest, read, lines, models, flag, src, q
MODEL='e2fe0694d3d520c39f24b67c03e916ec7dacb1cc080e25ca1f93da7632189e90'
D1='69be619c6e4b4f50852a347e20dc33dd65fa9c00358f4d22ce60e6de86082e67'
D2='415f9cb7a798b5d4b9b468796e92dc738d2221d7b3a490e89e2aa0acdbdc3830'
ARMS={'light':('light_cost','light'),'gate':('gate_cost','gate_multi')}
BUDGETS=(180,600)
def features(c):
    original=[];patch=[];edits=[]
    for reg,rep in zip(c['regions'],c['replacements'],strict=True):
        prefix=f"// region {reg['id']}: {reg['file']}\n" if len(c['regions'])>1 else ''
        original.append(prefix+reg['original']);patch.append(prefix+rep)
        edits.append((reg['file'],reg['original'],rep))
    a,b='\n'.join(original),'\n'.join(patch) or '/* deleted region */'
    ta,tb=[re.findall(r'\w+|[^\w\s]',s) for s in [a,b]]
    j=len(set(ta)&set(tb))/max(1,len(set(ta)|set(tb)))
    vec=[float(c['gen_score']),math.log1p(len(a)),math.log1p(len(b)),len(tb)-len(ta),
         len(b.splitlines()),j,abs(len(b)-len(a)),int(not b.strip()),sum(b.count(c) for c in ';{}'),
         len(set(tb)-set(ta)),*[abs(b.count(x)-b.count(y)-a.count(x)+a.count(y)) for x,y in ['()','[]','{}']]]
    return vec,edits

def decision(costs,overhead,budget,corder,qscore,mask):
    predicted=math.fsum(costs)+overhead
    tight=predicted>budget
    order=corder if tight else sorted(corder,key=lambda c:(mask[c],-qscore[c],c))
    return predicted,tight,order

def smoke():
    co=['a','b','c'];s=dict(a=1,b=2,c=3);m=dict(a=False,b=False,c=True)
    assert decision([100,70,9],1,180,co,s,m)==(180,False,['b','a','c'])
    assert decision([100,70,10],1,180,co,s,m)==(181,True,co)
    assert decision([],0,600,[],{},{})==(0,False,[])

def plans(root,stage,g,blocks,jobs,reg):
    import numpy as np
    acc={};fingerprint=hashlib.sha256()
    for i in stage['blocks']:
        for op in ('generate','predict','validate','evidence'):
            assert jobs[f'{op}-{g}-{i}']['status']=='completed'
        fp=root/'predictions'/f'{i}.jsonl'
        assert digest(fp)==jobs[f'predict-{g}-{i}']['sha256']
        pred=lines(fp)
        assert {r['defect'] for r in pred}==set(blocks[i])
        for bug in blocks[i]:
            by={r['arm']:r for r in pred if r['defect']==bug}
            pool=by['light']['order']; xs=[];mask={}
            assert len(set(pool))==len(pool)
            for cid in pool:
                c=read(root/'spool'/(cid+'.json'))
                assert c['id']==cid and c['defect']==bug
                v,e=features(c);xs.append(v);mask[cid]=flag(e)
                fingerprint.update(json.dumps([cid,v,mask[cid]]).encode())
            secs=np.maximum(1,np.expm1(reg.predict(xs))).tolist() if pool else []
            assert all(math.isfinite(v) and v>=1 for v in secs)
            info={'n':len(pool),'sum':math.fsum(secs),'plans':{}}
            for label,(cost,quality) in ARMS.items():
                c=by[cost];a=by[quality]
                assert c['audit']['selected']==a['audit']['selected']
                sc=a['audit']['scores']
                assert sorted(a['order'])==sorted(c['order'])==sorted(pool)
                for cid,v in zip(pool,secs):
                    assert math.isclose(sc[cid]/v,c['audit']['scores'][cid],rel_tol=1e-7,abs_tol=1e-12)
                co=sorted(c['order'],key=mask.__getitem__)
                qo=sorted(a['order'],key=mask.__getitem__)
                prior=stage['models'][models[g]]['records'][bug]
                assert prior['n']==len(pool) and prior['flagged']==sum(mask.values())
                charge=float(c['resident'])+(prior['check_ns']+prior['arms'][cost][2])/1e9
                spec={'charge':charge,'same':co==qo,'budgets':{}}
                for b in BUDGETS:
                    start=time.perf_counter_ns()
                    predicted,tight,order=decision(secs,charge,b,co,sc,mask)
                    dt=time.perf_counter_ns()-start
                    assert order==(co if tight else qo)
                    spec['budgets'][str(b)]={'cost':tight,'ns':dt}
                info['plans'][label]=spec
            acc[bug]=info
    return acc,fingerprint.hexdigest()

def evaluate(rows,old,root,indices,blocks,g,jobs):
    for i in indices:
        p=root/'validated'/f'{i}.jsonl'
        assert digest(p)==jobs[f'validate-{g}-{i}']['sha256']
        vals=lines(p)
        assert {r['defect'] for r in vals}<=set(blocks[i])
        for bug in blocks[i]:
            d=rows[bug];v=[r for r in vals if r['defect']==bug]
            assert len(v)==d['n']
            d['actual']=math.fsum(float(r['seconds']) for r in v)
            for arm,(cost,quality) in ARMS.items():
                a=d['plans'][arm];o=old[bug]
                assert abs(o[cost][8]-a['charge'])<1e-8
                for b in BUDGETS:
                    t=a['budgets'][str(b)];which=cost if t['cost'] else quality
                    for model,k in [('base',cost),('quality',quality),('switch',which)]:
                        r=o[k]
                        prep=r[8] if model!='switch' else a['charge']+t['ns']/1e9
                        # D2 stored an uncensored first hit for every development positive.
                        # Never infer a missing event from a censored trace.
                        assert not r[2] or r[4] and r[5]<600
                        seconds=r[5]-r[8]+prep if r[2] else math.inf
                        assert not r[2] or abs(seconds-b)>1e-6
                        hit=int(seconds<=b)
                        if model!='switch':assert hit==r[3 if b==180 else 4]
                        t[model]=[r[2],hit,round(min(seconds,b),7),round(prep,9)]
    return rows

def table(rows,b):
    report={}
    for label in ARMS:
        it={k:v['plans'][label]['budgets'][str(b)] for k,v in rows.items()}
        matrix=Counter()
        for k,t in it.items():
            row=rows[k]
            actual=row['actual']+row['plans'][label]['charge']>b
            matrix[('P1' if t['cost'] else 'P0')+('A1' if actual else 'A0')]+=1
        summary={'matrix':matrix,'nonempty':sum(r['n']>0 for r in rows.values()),
                 'changed':sum(not t['cost'] and not rows[k]['plans'][label]['same'] for k,t in it.items())}
        for model in ['base','quality','switch']:
            vs=[v[model] for v in it.values()]
            rank=[x[0] for x in vs if x[0]]
            summary[model]=dict(positive=len(rank),top1=rank.count(1),hits=sum(x[1] for x in vs),
               mrr=round(mean(1/i for i in rank),6) if rank else None,
               seconds=round(mean(x[2] for x in vs),7),prep_ms=round(mean(x[3] for x in vs)*1000,6))
        for comp,kind in [(label,'base'),(label,'quality')]+([('light','switch')] if label=='gate' else []):
            changes={};loss=[];later=[]
            for bug,t in it.items():
                r=t['switch'];c=rows[bug]['plans'][comp]['budgets'][str(b)][kind]
                if r[1]<c[1]:loss.append(bug)
                if r[0]>c[0]:later.append(bug)
                changes[bug]=r[2]-c[2]
            loo={k:(sum(changes.values())-v)/(len(changes)-1) for k,v in changes.items()}
            worst=max(loo,key=loo.get)
            summary['vs_'+comp+'_'+kind]=dict(delta_s=round(mean(changes.values()),7),
                 max_leave_one_out_s=round(loo[worst],7),omitted=worst,rank_losses=later,hit_losses=loss)
        report[label]=summary
    return report

def main():
    smoke()
    if sys.argv[1:]==['test']:return
    assert __debug__ and sys.argv[1:]==['run'] and os.getpriority(os.PRIO_PROCESS,0)>=15
    assert os.environ.get('CUDA_VISIBLE_DEVICES')==''
    if (D/'summary.json').exists():
        assert read(D/'summary.json')['script']==digest(Path(__file__))
        print('already saved');return
    parent=D.parent
    assert digest(parent/'dev70.json')==D1 and digest(parent/'d2/summary.json')==D2
    model=src.parent/'budgeted-repair-20261213'/'light.joblib'
    assert digest(model)==MODEL
    import joblib, sklearn
    _,reg,_=joblib.load(model)
    assert reg.n_jobs==1
    state=read(q/'queue_state.json')['jobs'];blocks=read(src/'blocks.json')
    stage=read(parent/'dev70.json');dev={r['id'] for r in lines(src/'subjects.jsonl') if r['phase']=='development'}
    assert stage['script']==digest(parent/'screen.py') and stage['protocol']==digest(parent/'PLAN.md')
    cohort={b for i in stage['blocks'] for b in blocks[i]}
    assert len(cohort)==70 and cohort<=dev and max(stage['blocks'])<70
    result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),script=digest(Path(__file__)),
        plan=digest(D/'PLAN.md'),d1=D1,d2=D2,model=MODEL,python=sys.version.split()[0],sklearn=sklearn.__version__,models={})
    planned=[plans(src/'pools'/m,stage,g,blocks,state,reg) for g,m in enumerate(models)]
    archived=read(parent/'d2/summary.json')
    files={}
    for g,(m,tag) in enumerate(zip(models,['qwen','deepseek'])):
        fp=parent/'d2'/(tag+'.json')
        assert archived['models'][tag]['records_sha256']==digest(fp)
        rows,sha=planned[g];assert set(rows)==cohort
        evaluate(rows,read(fp),src/'pools'/m,stage['blocks'],blocks,g,state)
        files[tag]=rows
        result['models'][tag]=dict(input_hash=sha,budgets={str(b):table(rows,b) for b in BUDGETS})
    for tag,rows in files.items():
        p=D/(tag+'.json')
        with p.open('x') as f:f.write(json.dumps(rows,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n')
        result['models'][tag]['sha256']=digest(p)
    p=D/'summary.json'
    with p.open('x') as f:f.write(json.dumps(result,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n')
    print(result['utc'],'OK',digest(p))
if __name__=='__main__':main()
