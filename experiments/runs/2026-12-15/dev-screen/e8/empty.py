"""Audit empty lists separately at the two stages. No new simulation."""
from pathlib import Path
from collections import Counter
import json,hashlib,math,sys
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def checked(path,h):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==h
    return read(path)
run=read(D/'run.json')['artifacts']
lock=read(D/'lock.json')['after']
out={}
for g in ('qwen','deepseek'):
    name=g+'_plans.json'
    p=checked(D/name,run[name])
    groups={'no_check':[b for b,t in p.items() if t['layer']=='none'],
            'after_syntax':[b for b,t in p.items() if t['syntax'] and not t['order']],
            'all_empty':[b for b,t in p.items() if not t['order']]}
    assert set(groups['no_check']).isdisjoint(groups['after_syntax'])
    assert set(groups['no_check']+groups['after_syntax'])==set(groups['all_empty'])
    stats={}
    for cap in ('180','600','full'):
        name=g+'_'+cap+'.json'
        new=checked(D/name,run[name])
        prior=checked(D.parent/'e7'/name,lock['e7/'+name])['all']
        rows=dict(new,all=prior)
        for m,r in rows.items():
            for b in groups['all_empty']:
                f=r[b]
                assert not(f['skips'] or f['done'] or f['known'] or f['plausible']) and f['interrupted']==None
                assert f['spent']==(p[b]['all_prep'] if m=='all' else p[b]['arms'][m]['prep'])
        stats[cap]={t:{m:math.fsum(r[b]['spent'] for b in bugs) for m,r in rows.items()}
                    for t,bugs in groups.items()}
    out[g]=dict(ids=groups,cost=stats)
    print(g,'empty lists',{t:len(v) for t,v in groups.items()})
if sys.argv[1:]==['save']:
    with (D/'empty.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,allow_nan=False,separators=(',',':'))+'\n')
else:assert read(D/'empty.json')==out
print('M3 empty list audit OK')
