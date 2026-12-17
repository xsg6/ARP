"""D12 post hoc analysis. Computes bounds only; never schedules by label or time."""
from pathlib import Path
import json,sys,math
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
BASE=['gate_cost','light_cost','gate_multi','light']
def wait(quality,order):
    left=set(order)
    ahead={}
    for c in order:
        best=next(i for i in quality if i in left)
        if best!=c:ahead[best]=ahead.get(best,0)+1
        left.remove(c)
    return ahead
def analyze(g):
    plans=read(D/(g+'_orders.json'))
    src=read(D.parent/'d10'/(g+'.json'))['records']
    records=read(D/(g+'.json'))['180']
    out=dict(known={},strict_room=[],time_room=[],nonempty=0,unanimous_pairs=0,wait={},
             equal_sets_vs_paired_light=0,identical_sequences_vs_paired_light=0)
    methods={'gate_cost':'gate_multi','d12':'gate_multi','light_cost':'light','light_d12':'light'}
    for m in methods:out['wait'][m]={'pools_with_wait':0,'pools_repeated':0,'worst':0,'total':0}
    for bug,plan in plans.items():
        seq=plan['order']
        n=len(seq['light'])
        out['nonempty']+=int(n>0)
        waits={m:wait(seq[q],seq[m]) for m,q in methods.items()}
        for m,w in waits.items():
            s=out['wait'][m]
            longest=max(w.values(),default=0)
            s['pools_with_wait']+=bool(longest)
            s['pools_repeated']+=int(longest>1)
            s['worst']=max(s['worst'],longest)
            s['total']+=sum(w.values())
            if m in ('d12','light_d12'):assert longest<=1
        rank={m:{c:j for j,c in enumerate(v,1)} for m,v in seq.items()}
        must={i:sorted(x for x in range(n) if all(rank[m][x]<rank[m][i] for m in BASE)) for i in range(n)}
        for i,pred in must.items():
            out['unanimous_pairs']+=len(pred)
            assert all(rank[m][x]<rank[m][i] for m in ('d12','light_d12') for x in pred)
        ev=src[bug]['events']
        hits={i for i,(t,correct) in enumerate(ev) if correct}
        if not hits:continue
        z=records[bug]
        pref={m:s[:z[m][0]] for m,s in seq.items()}
        assert all(v[-1] in hits for v in pref.values())
        out['equal_sets_vs_paired_light']+=int(set(pref['d12'])==set(pref['light_d12']))
        out['identical_sequences_vs_paired_light']+=int(pref['d12']==pref['light_d12'])
        # A known hit with a mandatory earlier known hit cannot itself be first.
        eligible=sorted(k for k in hits if not hits.intersection(must[k]))
        bounds=[dict(candidate=k,predecessors=must[k],rank=1+len(must[k]),
                     seconds=math.fsum(ev[j][0] for j in must[k]+[k])) for k in eligible]
        assert bounds
        minrank=min(x['rank'] for x in bounds)
        floor=min(x['seconds'] for x in bounds)
        assert all(v[0]>=minrank and v[4]+1e-7>=floor for v in z.values())
        if minrank<z['light'][0]:out['strict_room'].append(bug)
        if floor<z['light'][4]-1e-7:out['time_room'].append(bug)
        loss=z['d12'][4]-z['light'][4]
        extra=set(pref['d12'])-set(pref['light'])
        skipped=set(pref['light'])-set(pref['d12'])
        assert abs(sum(ev[i][0] for i in extra)-sum(ev[i][0] for i in skipped)-loss)<1e-7
        out['known'][bug]=dict(prefixes=pref,hits=sorted(hits),eligible=bounds,
            earliest=minrank,min_validation_s=floor,light_validation_s=z['light'][4],
            d12_extra_s=loss,extra=sorted(extra),skipped=sorted(skipped),
            waits_until_first={m:wait(seq[q],seq[m]).get(pref[m][-1],0) for m,q in methods.items()})
        for x in bounds:
            # Verify independently by intersecting the four prefixes.
            i=x['candidate']
            before=set.intersection(*(set(seq[m][:seq[m].index(i)]) for m in BASE))
            assert before==set(x['predecessors'])
    out['max_possible_total_validation_gain_s']=sum(a['light_validation_s']-a['min_validation_s'] for a in out['known'].values() if a['light_validation_s']-a['min_validation_s']>1e-7)
    return out
if __name__=='__main__':
    assert not sys.flags.optimize
    result={n:analyze(n) for n in ('qwen','deepseek')}
    if sys.argv[1:]==['write']:
        with (D/'diagnostic.json').open('x',encoding='utf-8',newline='\n') as f:
            json.dump(result,f,indent=2)
            f.write('\n')
    else:assert not sys.argv[1:] and result==read(D/'diagnostic.json')
    for g,r in result.items():print(g,{k:v for k,v in r.items() if k!='known'})
