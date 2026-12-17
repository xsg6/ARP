"""Post-hoc intersections of two existing records. No simulated policy."""
from pathlib import Path
from itertools import combinations
from collections import Counter
import hashlib,sys,json,math
D=Path(__file__).resolve().parent
E=D.parent/'e5'
def read(p):return json.loads(p.read_bytes())
def verified(p,h):
    assert hashlib.sha256(p.read_bytes()).hexdigest()==h
    return read(p)
locked=read(D/'lock.json')['inputs']
frozen=read(E/'run.json')['artifacts']
pool=verified(D/'plans.json',read(D/'sealed.json')['plans'])
res={}
for g in ('qwen','deepseek'):
    p=verified(E/(g+'_plans.json'),locked['e5/'+g+'_plans.json'])
    ev=verified(D.parent/'e1'/(g+'_events.json'),locked['e1/'+g+'_events.json'])
    rr=verified(E/(g+'_600.json'),frozen[g+'_600.json'])
    r7=verified(D/(g+'_600.json'),read(D/'run.json')['artifacts'][g+'_600.json'])
    t={}
    for m in ('win','lex','multi','light32'):
        retained=[];pairs=[];overlap=[]
        for b,z in pool.items():
            order=z['data'][g]['arms']['all']['order']
            key=p[b]['arms'][m]['groups']
            freq=Counter(key[i] for i in order)
            retained.extend([b,i] for i in order if freq[key[i]]>1)
            pairs.extend([b,i,j] for i,j in combinations(order,2) if key[i]==key[j])
            overlap.extend([b,i,k] for i,k in rr[m][b]['skips'] if i in order and k in order)
        t[m]=dict(repeated=len(retained),pairs=len(pairs),status=Counter(ev[b][i][1] for b,i in retained),
              conflicts=[[b,i,j] for b,i,j in pairs if ev[b][i][1]!=ev[b][j][1]],
              existing_pairs=overlap,execution_seconds=math.fsum(ev[b][i][0] for b,i,j in overlap))
    captures={b:r['capped']-rr['cheap'][b]['capped'] for b,r in r7['all'].items() if r['known']}
    gaps={b:rr['win'][b]['spent']-r['spent'] for b,r in r7['all'].items()}
    t['known_delay']=captures
    t['paired_with_win']=dict(faster=sum(x>0 for x in gaps.values()),
        slower=sum(x<0 for x in gaps.values()),largest_loss=list(min(gaps.items(),key=lambda pair:pair[1])))
    res[g]=t
    print(g,'matches',len(t['win']['existing_pairs']),len(t['lex']['existing_pairs']),t['paired_with_win'])
if sys.argv[1:]==['save']:
    with (D/'overlap.json').open('x',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps(res,separators=(',',':'))+'\n')
else:assert res==read(D/'overlap.json')
