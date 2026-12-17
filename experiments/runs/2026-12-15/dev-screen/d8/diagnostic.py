"""Post-lock description of crossings in the two archived orders. No new strategy or label."""
from pathlib import Path
import json, hashlib
D=Path(__file__).resolve().parent
def read(f):
    return json.loads((D/f).read_bytes())
run=read('run.json')
assert all(hashlib.sha256((D/k).read_bytes()).hexdigest()==v for k,v in run['artifacts'].items())
out={}
for m in ['qwen','deepseek']:
    tr=read(m+'_trace.json')
    sc=read(m+'_scores.json')
    data=read(m+'.json')['records']
    result=dict(triggered=0,all_below_one=0,all_above_one=0,internal_changes=0,
                occupied_ranks_changed=0,earlier=0,later=0,known=[])
    for b,p in tr.items():
        g=p['selected']
        if not g:continue
        result['triggered']+=1
        factors=[v/sc[b]['cost'][c] for v,c in zip(sc[b]['fused'],g)]
        result['all_below_one']+=int(max(factors)<1)
        result['all_above_one']+=int(min(factors)>1)
        x,y=(p[a]['order'] for a in ['light_cost','gate_cost'])
        a,z=([i for i in o if i in g] for o in [x,y])
        result['internal_changes']+=int(a!=z)
        result['occupied_ranks_changed']+=int(sorted(x.index(c) for c in g)!=sorted(y.index(c) for c in g))
        result['earlier']+=sum(y.index(c)<x.index(c) for c in g)
        result['later']+=sum(y.index(c)>x.index(c) for c in g)
        i,j=(data[b]['arms'][k][0] for k in ['light_cost','gate_cost'])
        if not i:continue
        c=x[i-1]
        same=c==y[j-1]
        detail=dict(defect=b,ratio_range=[min(factors),max(factors)],ranks=[i,j],same_first_known=same)
        if same and c in g:
            detail['within_selected']=[a.index(c)+1,z.index(c)+1]
            detail['unselected_ahead']=[sum(k not in g for k in x[:i-1]),sum(k not in g for k in y[:j-1])]
        result['known'].append(detail)
    out[m]=result
print(json.dumps(out,sort_keys=True,indent=2))
