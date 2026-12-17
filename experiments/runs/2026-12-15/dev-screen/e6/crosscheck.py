"""Additional descriptive cross-tabulations only. No alternative decisions."""
import sys,json,hashlib
from collections import Counter
from pathlib import Path
D=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_bytes())
def check(p,s):assert hashlib.sha256(p.read_bytes()).hexdigest()==s
run=load(D/'run.json')
for k,h in run['artifacts'].items():check(D/k,h)
data=load(D/'membership.json')
info=load(D/'diagnostic.json')
res={}
for g in ('qwen','deepseek'):
    file=D.parent/'e1'/(g+'_events.json')
    check(file,load(D/'lock.json')['inputs']['e1/'+file.name])
    events=load(file)
    rejected=[(b,i) for b,z in data.items() for i,r in enumerate(z['data'][g]['arms']['guard']['reason']) if r=='parse']
    stats=dict(parse_bucket=dict(candidates=len(rejected),defects=len(set(b for b,i in rejected)),
                                 states=Counter(events[b][i][1] for b,i in rejected)))
    for c in ('180','600','full'):
        path=D.parent/'e5'/(g+'_'+c+'.json')
        check(path,load(D.parent/'e5/run.json')['artifacts'][path.name])
        base=load(path);new=load(D/(g+'_'+c+'.json'))
        pairs=info[g][c]['win_review']
        changed=[];novel=[];order=[]
        for b,r in new['guard'].items():
            triggers=dict(base['win'][b]['skips'])
            for i,k in r['skips']:
                if i not in triggers:novel.append([b,i,k])
                elif triggers[i]!=k:changed.append([b,i,triggers[i],k])
            if r['skips']!=new['direct'][b]['skips']:order.append(b)
        missing={}
        if c in ('600','full'):
            for m in ('cheap','win','light32'):
                assert all(r['interrupted'] is None for r in base[m].values())
                part=[(b,i) for b,i in rejected if i not in dict(base[m][b]['skips'])]
                missing[m]=dict(n=len(part),seconds=sum(events[b][i][0] for b,i in part))
        stats[c]=dict(changed_trigger=changed,extra=novel,exact_trigger=sum(r[-1] for r in pairs),
                      content_seconds=sum(r[7] for r in pairs if r[3]=='content'),
                      guard_direct_skip_disagreements=order,
                      count_changes={b:[r['done'],new['direct'][b]['done']] for b,r in new['guard'].items()
                                     if r['done']!=new['direct'][b]['done']},
                      status_conflicts=[r[:3] for r in pairs if r[5]!=r[6]],executed_parse_bucket=missing)
    res[g]=stats
if sys.argv[1:]==['save']:
    with (D/'crosscheck.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(res,separators=(',',':'),allow_nan=False)+'\n')
else:assert res==load(D/'crosscheck.json')
print('M3 matches and parse bucket OK')
