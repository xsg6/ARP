from shared import *
import numpy as np
from evaluate import replay_one

def paired(a,b,key):
    assert set(a)==set(b)
    v=[float(a[i][key])-float(b[i][key]) for i in sorted(a) if a[i][key] is not None and b[i][key] is not None]
    if not v:return dict(n=0,delta=None)
    d=np.array(v);est=np.random.default_rng(20261214).choice(d,(3000,len(d))).mean(1)
    return dict(n=len(v),delta=float(d.mean()),ci95=np.quantile(est,[.025,.975]).tolist(),win=int((d>0).sum()),loss=int((d<0).sum()),tie=int((d==0).sum()))
def analyse(pred,truth,bugs,folder):
    metrics={};details={};positive=sum(r['correct']==1 for r in truth.values())
    repairable={r['defect'] for r in truth.values() if r['correct']==1}
    for row in pred:
        b=row['defect'];m=row['arm']
        order=[i for i in row['order'] if i in truth]
        ranks=[j+1 for j,i in enumerate(order) if truth[i]['correct']==1]
        assert bool(ranks)==(b in repairable)
        v=dict(defect=b,arm=m,n=len(order),correct_ranks=ranks,rr=1/min(ranks) if ranks else None,top1=int(1 in ranks),top5=int(bool(ranks) and min(ranks)<=5),calls=row['audit']['calls'],estimated_resident_score_seconds=row['resident'])
        for t in [180,600,1800]:
            for key,charge in [('resident',row['resident']),('validation_only',0)]:
                z=replay_one(order,truth,charge,t)
                v[key+str(t)]=int(z['hit'])
                if t==600 and key=='resident':v.update(unknown_seen=int(z['unknown_pass']),attempts=z['attempted'])
        assert b not in details.setdefault(m,{})
        details[m][b]=v
    for m,d in details.items():
        assert set(d)==bugs and sum(r['n'] for r in d.values())==len(truth)
        rr=[r['rr'] for r in d.values() if r['rr'] is not None]
        metrics[m]=dict(mrr=float(np.mean(rr)) if rr else None,**{key:sum(r[key] for r in d.values()) for key in ('top1','top5','resident180','resident600','resident1800','validation_only180','validation_only600','validation_only1800','unknown_seen','attempts','calls')})
    contrasts={}
    for left,right in [('multi','single'),('multi','mean'),('multi','light_compass406'),('multi','generation'),('multi','light'),('gate_multi','gate_single'),('gate_cost','light_cost'),('gate_cost','gate_multi'),('gate_cost','gate_compass406_cost')]:
        contrasts[left+'-vs-'+right]={k:paired(details[left],details[right],k) for k in ['rr','resident600','resident180','validation_only600']}
    jsonl(folder/'by-defect.jsonl',[r for d in details.values() for r in d.values()])
    info=dict(utc=now(),defects=len(bugs),nonempty=len(groups(truth.values())),known_repairable=len(repairable),positives=positive,unknown_passing=sum(r['status']=='passed' and r['correct'] is None for r in truth.values()),n=len(truth),candidate_statuses=collections.Counter(r['status'] for r in truth.values()),metrics=metrics,comparisons=contrasts,scope='Replay with archived validation times. Resident uses estimated scoring only. Empty defects remain in coverage denominator. No live-time inference.')
    save(folder/'metrics.json',info)
def main(name,phase,kind):
    rows=[r for r in subjects() if r['phase']==phase]
    bugs={r['id'] for r in rows}
    blocks=read(X/'blocks.json')
    root=data(name);pred=[];raw=[]
    for i,block in enumerate(blocks):
        if not bugs.intersection(block):continue
        assert set(block)<=bugs
        pred+=lines(root/'predictions'/f'{i}.jsonl')
        raw+=lines(root/kind/f'{i}.jsonl')
    truth={r['id']:r for r in raw};assert len(truth)==len(raw)
    assert set(r['defect'] for r in pred)==bugs
    a=lines(D/'semantic.jsonl')+lines(D/'historical.jsonl')
    windows={semantic_id(r) for r in a if r['part'] in ('fit','validation')}
    same=[i for i,r in truth.items() if semantic_id(r) in windows]
    dst=X/'results'/phase/name/kind
    save(dst/'overlap.json',dict(count=len(same),ids=same))
    analyse(pred,truth,bugs,dst)
    if same:
        for i in same:truth.pop(i)
        analyse(pred,truth,bugs,dst/'excluding_seen_windows')
    log('phase_report',name=name,phase=phase,kind=kind)
if __name__=='__main__':main(*sys.argv[1:4])
