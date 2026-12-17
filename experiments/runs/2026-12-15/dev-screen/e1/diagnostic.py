"""Post-review diagnostic. No recalibration or changes to the E1 decision."""
from pathlib import Path
import json, math
D=Path(__file__).resolve().parent
read=lambda k:json.loads((D/(k+'.json')).read_bytes())
out={}
for g,report in read('summary').items():
    scores=read(g+'_frozen')
    events=read(g+'_events')
    cuts=read(g+'_plans')
    out[g]={}
    for cap,pairs in report['paired'].items():
        detail={}
        for b,rows in scores.items():
            cost=rows['multi']['prep']
            hit=known=None
            for i,c in enumerate(rows['multi']['order'],1):
                s,state,label=events[b][c]
                cost+=s
                if cost>int(cap): break
                if hit is None and state=='passed':hit=[i,cost]
                if known is None and label==1:known=[i,cost]
            detail[b]=dict(first_pass=hit,first_known=known,spent=min(cost,int(cap)))
        by={}
        for ref,pair in pairs.items():
            val=pair['paired_seconds']
            by[ref]={p:dict(saved=math.fsum(t for b,t in val.items() if b.startswith(p+'-')),
                            excluding=math.fsum(t for b,t in val.items() if not b.startswith(p+'-'))) for p in cuts}
        missing=pairs['light']['missed']['plausible']
        out[g][cap]=dict(uncut_multi=detail,saved_by_project=by,
                restored={b:detail[b]['first_pass'] for b in missing if detail[b]['first_pass'] is not None},
                passed=sum(z['first_pass'] is not None for z in detail.values()),
                known=sum(z['first_known'] is not None for z in detail.values()),
                spent=math.fsum(z['spent'] for z in detail.values()))
if (D/'diagnostic.json').exists():
    assert read('diagnostic')==out
else:
    with (D/'diagnostic.json').open('x',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
print('Post-review diagnostic OK')
