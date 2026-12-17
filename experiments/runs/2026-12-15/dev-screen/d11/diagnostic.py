"""Post-lock prefix accounting. Evaluates only the six preregistered orders."""
from pathlib import Path
import sys,json,math
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def diagnose(g):
    scores=read(D.parent/'d10'/(g+'_scores.json'))
    old=read(D.parent/'d10'/(g+'_orders.json'))
    data=read(D.parent/'d10'/(g+'.json'))['records']
    plans=read(D/(g+'_orders.json'))
    rows=read(D/(g+'.json'))
    report={}
    for key,r in rows.items():
        b=int(key)
        z={'known':{},'no_positive_priority':{},'repeated_bypass':{},'longest_bypass':{},
           'budget_changes':[],'early_hit_after_zero':[]}
        for k,a in r.items():
            p=plans[key][k]
            v=scores[k]
            ev=data[k]['events']
            seq=p['order']['d11']
            costs=[l/c for l,c in zip(v['light'],v['light_cost'])]
            left=b-old[k]['prep']['gate_cost']
            elapsed=p['prep']['d11']
            h=a['d11'][0]
            target=seq[h-1] if h else None
            prefixes={m:t[:a[m][0]] for m,t in p['order'].items()} if h else {}
            if h:
                assert all(t[-1]==target for t in prefixes.values())
            if seq!=plans[str(780-b)][k]['order']['d11']:z['budget_changes'].append(k)
            trace=[]
            first_zero=None
            waiting={}
            quality=p['order']['gate_multi']
            for i,c in enumerate(seq):
                best=next(j for j in quality if j in seq[i:])
                if c!=best:waiting[best]=waiting.get(best,0)+1
                if left<=min(costs[u] for u in seq[i:]) and first_zero is None:
                    first_zero=i+1
                    z['no_positive_priority'][k]=dict(position=i+1,forecast_remaining=left,
                        observed_remaining=b-elapsed,left_in_order=len(seq)-i)
                if i<h:
                    trace.append(dict(candidate=c,quality_leader=best,selected=c in old[k]['selected'],
                        forecast_remaining=left,observed_remaining=b-elapsed,predicted=costs[c],
                        actual=ev[c][0],quality=v['gate_multi'][c],light=v['light'][c]))
                left-=costs[c]
                elapsed+=ev[c][0]
            if waiting:
                z['longest_bypass'][k]=max(waiting.values())
                if max(waiting.values())>1:
                    z['repeated_bypass'][k]={str(c):t for c,t in waiting.items() if t>1}
            if h:
                if first_zero and first_zero<=h and a['d11'][1]:z['early_hit_after_zero'].append(k)
                extra=sorted(set(prefixes['d11'])-set(prefixes['light']))
                missing=sorted(set(prefixes['light'])-set(prefixes['d11']))
                delta=math.fsum(ev[c][0] for c in extra)-math.fsum(ev[c][0] for c in missing)
                assert abs(delta-(a['d11'][4]-a['light'][4]))<1e-7
                z['known'][k]=dict(target=target,prefixes=prefixes,added=extra,removed=missing,
                    extra_validation_s=delta,bypassed_as_leader=waiting.get(target,0),d11_trace=trace)
        z['nonempty']=sum(bool(p['n']) for p in old.values())
        z['zero_with_observed_time_left']=sum(t['observed_remaining']>0 for t in z['no_positive_priority'].values())
        z['light_d11_minus_light_s']=sum(x['light_d11'][2]-x['light'][2] for x in r.values())/len(r)
        report[key]=z
    return report
if __name__=='__main__':
    assert not sys.flags.optimize
    d={g:diagnose(g) for g in ('qwen','deepseek')}
    if sys.argv[1:]==['write']:
        with (D/'diagnostic.json').open('x',encoding='utf-8',newline='\n') as f:
            json.dump(d,f,indent=2)
            f.write('\n')
    else:assert not sys.argv[1:] and read(D/'diagnostic.json')==d
    for g,m in d.items():
        for b,z in m.items():
            print(g,b,{k:len(v) if type(v)==dict or k=='budget_changes' else v for k,v in z.items()})
