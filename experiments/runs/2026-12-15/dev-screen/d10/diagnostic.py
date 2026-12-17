"""Post-lock D10 attribution. No additional ordering is evaluated."""
from pathlib import Path
import json,sys,math,statistics
D=Path(__file__).resolve().parent
def read(p):return json.loads((D/p).read_bytes())
def summarize(g):
    plans=read(g+'_orders.json')
    rows=read(g+'.json')['records']
    values=read(g+'_scores.json')
    out={'known':{},'extras':[],'removed':[],'vs_light_d10':[]}
    predicted=[];errors=[]
    for b,o in plans.items():
        a=rows[b]['arms']
        e=rows[b]['events']
        scores=values[b]
        cost=[p/c for p,c in zip(scores['light'],scores['light_cost'],strict=True)]
        gcost=[p/c for p,c in zip(scores['gate_multi'],scores['gate_cost'],strict=True)]
        errors.extend(abs(x-y) for x,y in zip(cost,gcost,strict=True))
        predicted+=cost
        if not a['light'][0]:continue
        prefix={k:s[:a[k][0]] for k,s in o['order'].items()}
        h=prefix['light'][-1]
        assert {s[-1] for s in prefix.values()}=={h}
        extra=sorted(set(prefix['d10'])-set(prefix['light']))
        removed=sorted(set(prefix['light'])-set(prefix['d10']))
        assert abs(sum(e[c][0] for c in extra)-sum(e[c][0] for c in removed)-
                   (a['d10'][6]-a['light'][6]))<1e-7
        def view(i):
            return dict(defect=b,index=i,selected=i in o['selected'],predicted=cost[i],
                        actual=e[i][0],scores={k:v[i] for k,v in scores.items()})
        out['known'][b]=dict(target=view(h),orders_to_hit=prefix,
             light_prefix_predicted=sum(cost[i] for i in prefix['light']))
        for c in extra:
            out['extras'].append(dict(**view(c),
                higher_generation=scores['generation'][c]>scores['generation'][h],
                lower_light=scores['light'][c]<scores['light'][h],
                lower_gate=scores['gate_multi'][c]<scores['gate_multi'][h],
                cheaper=cost[c]<cost[h]))
        for c in removed:out['removed'].append(view(c))
        for c in sorted(set(prefix['d10'])-set(prefix['light_d10'])):
            out['vs_light_d10'].append(view(c))
    out['predicted_range']=[min(predicted),max(predicted)]
    out['cost_max_discrepancy']=max(errors)
    out['multiple_candidates']=sum(p['n']>=2 for p in plans.values())
    out['changed_light']=sum(p['order']['light_d10']!=p['order']['light_cost'] for p in plans.values())
    out['extra_mechanism']=sum(all(z[k] for k in ('higher_generation','lower_light','lower_gate','cheaper')) for z in out['extras'])
    out['extra_seconds']=sum(z['actual'] for z in out['extras'])
    out['removed_seconds']=sum(z['actual'] for z in out['removed'])
    out['conditional_mean_first_s']={m:statistics.mean(rows[b]['arms'][m][5]+rows[b]['arms'][m][6] for b in out['known']) for m in next(iter(plans.values()))['order']}
    out['largest_light_prefix_prediction']=max(z['light_prefix_predicted'] for z in out['known'].values())
    return out
if __name__=='__main__':
    assert not sys.flags.optimize
    result={g:summarize(g) for g in ('qwen','deepseek')}
    if sys.argv[1:]==['write']:
        with (D/'diagnostic.json').open('x',encoding='utf-8',newline='\n') as f:
            json.dump(result,f,indent=2)
            f.write('\n')
    else:assert not sys.argv[1:] and read('diagnostic.json')==result
    for g,d in result.items():
        print(g,{k:(len(v) if k in ('known','extras','removed','vs_light_d10') else v) for k,v in d.items()})
