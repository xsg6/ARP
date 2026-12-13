from common import *
import numpy as np
def cohort(tag):
    if tag=='historical':
        return [r for r in lines(ROOT/'historical.jsonl') if r['part']=='target'],sorted(read(SRC/'splits.json')['primary']['target_defects'])
    return lines(NEW/tag/'pool.jsonl'),[r['id'] for r in read(ROOT/'new-cohort.json')]
def summarize(records,bugs,arms):
    result={};base={r['defect']:r for r in records if r['arm']=='generation'}
    for arm in arms:
        subset=[r for r in records if r['arm']==arm];ok=[r for r in subset if r['defect'] in base and r['state']=='ok' and base[r['defect']]['state']=='ok']
        out=dict(total_defects=len(bugs),reported=len(subset),states=collections.Counter(x['state'] for x in subset),known_found=sum(x['hit'] for x in subset),unknown_passing_defects=sum(x['unknown_pass'] for x in subset),queried=sum(x['calls'] for x in subset),attempted=sum(x['attempted'] for x in subset),paired=len(ok))
        if ok:
            d=np.array([int(x['hit'])-int(base[x['defect']]['hit']) for x in ok])
            out.update(delta_defects=int(d.sum()),paired_gain=int((d>0).sum()),paired_loss=int((d<0).sum()),paired_rate95=np.quantile(np.random.default_rng(20261213).choice(d,(3000,len(d))).mean(1),[.025,.975]).tolist())
        result[arm]=out
    return result
def replay_one(order,truth,charged,budget):
    remaining=budget-charged;seen=[];unknown=False;hit=False;first=None;interrupted=None;timeouts=0
    for cid in order:
        if remaining<=0:break
        r=truth[cid];seconds=float(r['seconds'])
        if seconds>remaining:interrupted=cid;remaining=0;break
        remaining-=seconds;seen.append(cid)
        if r['status'].endswith('_timeout'):timeouts+=1
        if r['status']=='passed':
            if r['correct']==1:
                hit=True
                if first is None:first=budget-remaining
            if r['correct'] is None:unknown=True
    return dict(hit=hit,unknown_pass=unknown,first_known_seconds=first,attempted=len(seen)+int(interrupted is not None),completed_ids=seen,deadline_interruption=interrupted,timeouts=timeouts,elapsed=min(budget,budget-remaining))
def main(tag):
    from train import cache
    from policy import load_heads,semantic,schedule,joblib
    data,bugs=cohort(tag);group=groups(data);truth={r['id']:r for r in data}
    folder=ROOT/'replay'/tag;folder.mkdir(exist_ok=True,parents=True)
    light=joblib.load(ROOT/'light.joblib')
    heads={m:load_heads(m) for m in ['single','mean','multi']}
    features,dt=cache(data,ROOT/'cache') if data else ([],[])
    loc={r['id']:i for i,r in enumerate(data)}
    orders=[];sums={}
    for bug in bugs:
        online=[public_input(x) for x in group.get(bug,[])]
        for arm in ARMS:
            def cb(rr,m):return semantic(heads[m],[features[loc[x['id']]] for x in rr])
            start=time.monotonic();order,audit=schedule(online,arm,light,cb)
            charged=time.monotonic()-start+sum(dt[loc[i]] for i in audit['selected'])
            orders.append(dict(defect=bug,arm=arm,order=order,audit=audit,estimated_resident_seconds=charged))
    jsonl(folder/'orders.jsonl',orders)
    for budget in [180,600,1800]:
        records=[]
        for o in orders:
            rr=replay_one(o['order'],truth,o['estimated_resident_seconds'],budget)
            records.append(dict(defect=o['defect'],arm=o['arm'],calls=o['audit']['calls'],state='ok' if o['order'] else 'empty_pool',**rr))
        jsonl(folder/f'budget-{budget}.jsonl',records)
        sums[str(budget)]=summarize(records,bugs,ARMS)
    save(folder/'results.json',dict(utc=now(),tag=tag,kind='Retrospective replay with measured extraction and archived validation costs. No model loading, no claim of live wall time.',budgets=sums))
    if tag=='historical':external(data,bugs)
def external(data,bugs):
    scores={}
    with np.load(SRC/'external/compass/full-scores.npz') as z:scores['compass_adapted']=dict(zip(z['ids'].tolist(),z['scores'].tolist()))
    scores['ods_retrained']={x['id']:x['score'] if x['supported'] else None for x in lines(BASE/'chapter3-supplement-20261208/ods/scores.jsonl')}
    ap=ROOT/'apostle-scores.json'
    if ap.exists():scores['apostle_expanded']=read(ap)
    out={}
    for name,byid in scores.items():
        valid=lambda r:byid.get(r['id']) is not None and np.isfinite(byid[r['id']])
        covered=sum(bool(valid(r)) for r in data)
        ranks=[]
        for bug,rr in groups(data).items():
            ranked=sorted(rr,key=lambda r:(not valid(r),-byid[r['id']] if valid(r) else -r['gen_score'],r['id']))
            rank=next((i+1 for i,r in enumerate(ranked) if r['correct']==1),None)
            if rank:ranks.append(rank)
        out[name]=dict(supported=covered,total=len(data),mrr_with_fallback=float(np.mean(1/np.array(ranks))) if covered and ranks else None,known_repairable=len(ranks),note='Offline ranking only. Unsupported ordered last by generation. No effectiveness estimate at zero coverage.')
    save(ROOT/'external-ranking.json',out)
if __name__=='__main__':main('historical' if sys.argv[1]=='historical' else GEN[int(sys.argv[1])])
