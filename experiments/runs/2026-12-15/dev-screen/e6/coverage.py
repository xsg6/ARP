"""Post-review descriptive membership check. No change in policy, no counterfactual timing."""
import json,sys,hashlib
from pathlib import Path
from itertools import combinations
from collections import Counter
D=Path(__file__).resolve().parent
def get(p,h):
    data=p.read_bytes()
    assert hashlib.sha256(data).hexdigest()==h
    return json.loads(data)
def read(k):return json.loads((D/k).read_bytes())
sets=get(D/'membership.json',read('sealed.json')['membership'])
res={}
for g in ['qwen','deepseek']:
    k='e5/'+g+'_plans.json'
    p=get(D.parent/k,read('lock.json')['inputs'][k])
    res[g]={}
    for name in ('lex','win'):
        n=0;total=0;missed=[];by_bug={}
        for b,s in p.items():
            direct=sets[b]['data'][g]['arms']['direct']['groups']
            key=s['arms'][name]['groups']
            counts=Counter(key[i] for i in s['keep'])
            items=[i for i in s['keep'] if counts[key[i]]>1]
            pairs=[(i,j) for i,j in combinations(s['keep'],2) if direct[i]==direct[j]]
            by_bug[b]=dict(flagged=len(items),pairs=len(pairs))
            missed.extend([b,i,j] for i,j in pairs if key[i]!=key[j])
            n+=len(items);total+=len(pairs)
        res[g][name]=dict(defects=sum(r['flagged']>0 for r in by_bug.values()),items=n,
                          pairs=total,missed=missed,by_bug=by_bug)
        print(g,name,res[g][name]['defects'],n,total,len(missed))
if sys.argv[1:]==['save']:
    with (D/'coverage.json').open('x',encoding='utf-8',newline='\n') as stream:
        stream.write(json.dumps(res,separators=(',',':'))+'\n')
else:assert res==read('coverage.json')
