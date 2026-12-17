"""Post hoc accounting of E2 decisions. No new policy is fitted or replayed."""
from pathlib import Path
from collections import Counter
import json,math
D=Path(__file__).resolve().parent
def load(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for gen,stats in load('summary').items():
    ev=load('../e1/'+gen+'_events')
    project=load(gen+'_plans')
    out[gen]=dict(projects={},overlap={},bound={})
    result=out[gen]
    for pr,f in project.items():
        for m in ('cheap','multi'):
            items=[ev[b][i] for b,r in f['choices'].items() for i in range(len(ev[b])) if i not in r[m]['keep']]
            result['projects'].setdefault(pr,{})[m]=dict(threshold=f['fits'][m]['cut'],
                       removed=len(items),statuses=Counter(s for t,s,k in items),
                       seconds=math.fsum(t for t,s,k in items))
    for key in ('cheap','multi','both'):
        items=[]
        for f in project.values():
            for b,r in f['choices'].items():
                for i,event in enumerate(ev[b]):
                    deleted=[m for m in ('cheap','multi') if i not in r[m]['keep']]
                    if deleted==([key] if key!='both' else ['cheap','multi']):items.append(event)
        result['overlap'][key]=dict(items=len(items),seconds=math.fsum(x[0] for x in items),
                                    statuses=Counter(s for t,s,k in items))
    for m in ('cheap','multi'):
        r=stats['arms'][m]
        assert result['overlap'][m]['items']+result['overlap']['both']['items']==sum(map(len,ev.values()))-r['selected']
        expected=math.fsum(t for row in ev.values() for t,s,k in row)+r['prep']+r['online_ns']*1e-9
        expected-=result['overlap'][m]['seconds']+result['overlap']['both']['seconds']
        assert math.isclose(expected,r['600']['spent'],abs_tol=1e-7)
    a,c=stats['arms']['multi'],stats['arms']['cheap']
    for cap in ('180','600'):
        lower=a[cap]['spent']-a['prep']-a['online_ns']*1.e-9-c[cap]['spent']
        result['bound'][cap]=dict(minimum_excess_seconds_even_free_multi=lower)
if (D/'diagnostic.json').exists():
    assert load('diagnostic')==out
else:
    with (D/'diagnostic.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
print('E2 accounting OK')
