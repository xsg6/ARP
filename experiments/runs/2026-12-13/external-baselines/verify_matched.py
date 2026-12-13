"""Check that the matched semantic substitution uses the same inputs and gating decisions."""
from expdata import *
def verify():
    folder=HERE/'historical'
    sem=lines(PREV/'semantic.jsonl')
    valid=[r for r in sem if r['part']=='validation']
    target=[r for r in sem if r['part']=='target']
    trials=[]
    for seed in SEEDS:
        report=read(HERE/f'matched/head-{seed}.json')
        v=report['validation_auc'];i=report['best_epoch']
        assert i==v.index(max(v))+1
        assert len(v)==30 or len(v)-i==5
        trials.append(dict(seed=seed,epochs=len(v),best_epoch=i,best_auc=max(v),trace=v,training_log_sha256=sha(HERE/f'matched/head-{seed}.json')))
    def check_mean(ensemble_path,seed_pattern,keys):
        a=read(ensemble_path);assert set(a)==set(keys)
        b=[read(HERE/(seed_pattern.format(seed=s))) for s in SEEDS]
        assert all(set(z)==set(a) for z in b)
        assert all(0<=v<=1 and math.isclose(v,float(np.mean([s[k] for s in b]))) for k,v in a.items())
        return a
    check_mean(HERE/'matched/semantic.json','matched/semantic-{seed}.json',[r['id'] for r in target])
    allrows,_=getdata()
    q=check_mean(folder/'compass406.json','historical/compass406-{seed}.json',[r['id'] for r in allrows])
    rows=lines(folder/'rank-inputs.jsonl')
    assert set(q)=={r['id'] for r in rows}
    orders=lines(PREV/'replay/historical/orders.jsonl')+lines(folder/'validation-orders.jsonl')
    active={c for o in orders if o['arm']=='gate_cost' for c in o['audit']['selected']}
    for r in rows:
        s=r['scores'];k=r['id']
        assert math.isclose(s['light_compass406'],s['light']*(.5+q[k]))
        assert math.isclose(s['gate_compass406_cost'],s['light_cost']*(.5+q[k] if k in active else 1.))
        if k not in active:assert math.isclose(s['gate_cost'],s['light_cost'])
        if k in active and s['light']>0:assert math.isclose(s['gate_cost']/s['light_cost'],s['multi']/s['light'],rel_tol=1e-4,abs_tol=1e-6)
    audit=dict(seeds=trials,train=sum(r['part']=='fit' for r in sem),validation=len(valid),semantic_target=len(target),target_full=sum(r['part']=='target' for r in rows),gated_target_calls=sum(r['part']=='target' and r['id'] in active for r in rows),averages_checked=True,matched_gate_checked=True)
    save(HERE/'publication/historical/matched-audit.json',audit)
    print({k:v for k,v in audit.items() if k!='seeds'})
if __name__=='__main__':verify()
