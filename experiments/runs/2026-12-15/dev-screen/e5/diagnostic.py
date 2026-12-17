"""Check pair collisions, attribution and time sensitivities from sealed E5 data."""
from pathlib import Path
from collections import defaultdict,Counter
import json,math
D=Path(__file__).resolve().parent
def read(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for g,s in read('summary').items():
    plans=read(g+'_plans')
    ev=read('../e1/'+g+'_events')
    item=out[g]=dict(audit={},comparisons={})
    for m in ('lex','win','tok','single','mean','multi','light32'):
        grouped=[]
        for b,p in plans.items():
            blocks=defaultdict(list)
            for i,key in enumerate(p['arms'][m]['groups']):blocks[key].append(i)
            for group in blocks.values():
                if len(group)<2:continue
                def count(k):
                    a=p['exact'] if k=='exact' else p['arms'][k]['groups']
                    return len({a[j] for j in group})
                grouped.append(dict(b=b,ids=group,states=[ev[b][j][1] for j in group],
                               flags=[ev[b][j][2] for j in group],
                               distinct={k:count(k) for k in ('exact','lex','win','tok','single','mean','multi')}))
        item['audit'][m]=dict(groups=len(grouped),extra=sum(len(z['ids'])-1 for z in grouped),
              conflict=sum(len(set(z['states']))>1 for z in grouped),
              flag_difference=sum(len(set(z['flags']))>1 for z in grouped),
              passing=sum('passed' in z['states'] for z in grouped),
              same={k:sum(z['distinct'][k]==1 for z in grouped) for k in ('exact','lex','win','tok','single','mean','multi')},
              cases=[z for z in grouped if len(set(z['states']))>1 or len(set(z['flags']))>1 or
                     (m=='multi' and z['distinct']['tok']>1)])
    for c,refs in s['paired'].items():
        rows=read(g+'_'+c)
        limit=math.inf if c=='full' else int(c)
        def no_clock(b,m):
            p=plans[b]
            keys=set(j for j,k in rows[m][b]['skips'])
            order=p['order'] if m=='light' else p['keep']
            return min(limit,p['arms'][m]['prep']+math.fsum(ev[b][j][0] for j in order if j not in keys))
        for m,r in refs.items():
            dt={b:no_clock(b,m)-no_clock(b,'multi') for b in plans}
            fields={}
            for pr in ('Codec','Csv','Gson','JacksonCore'):
                fields[pr]=math.fsum(t for b,t in r['paired_seconds'].items() if not b.startswith(pr+'-'))
            diff={b:sorted(set(j for j,k in rr['skips'])^set(j for j,k in rows['multi'][b]['skips']))
                  for b,rr in rows[m].items()}
            item['comparisons'].setdefault(c,{})[m]=dict(no_clock=math.fsum(dt.values()),
               no_clock_min=math.fsum(dt.values())-max(dt.values()),drop_project=fields,
               skip_delta={b:q for b,q in diff.items() if q})
if (D/'diagnostic.json').exists():
    assert read('diagnostic')==out
else:
    with (D/'diagnostic.json').open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(out,separators=(',',':'))+'\n')
print('E5 diagnostics OK')
