"""Post-hoc membership and evidence checks. No counterfactual scheduling."""
from pathlib import Path
import json,sys,hashlib,collections
D=Path(__file__).resolve().parent
def load(k):return json.loads((D/k).read_bytes())
def verify(k,h):assert hashlib.sha256((D/k).read_bytes()).hexdigest()==h
lock=load('lock.json')
for k,h in load('run.json')['artifacts'].items():verify(k,h)
out={}
for g in ['qwen','deepseek']:
    path='e1/'+g+'_events.json'
    verify('../'+path,lock['after'][path])
    e=load('../'+path);p=load(g+'_plans.json')
    r=load(g+'_600.json')
    checks=load(g+'_audit.json')['600']
    a={}
    for m in ('lex','win'):
        groups=[]
        for b,t in p.items():
            d=collections.defaultdict(list)
            for i in t['order']:d[t['arms'][m]['groups'][i]].append(i)
            executed={i for i,s in r[m][b]['completed']}
            for items in d.values():
                if len(items)<2:continue
                if all(e[b][i][1]=='passed' for i in items):
                    assert set(items)<=executed
                    groups.append([b,items,[e[b][i][2] for i in items]])
        a[m]=dict(all_pass=groups,items=sum(len(items) for _,items,_ in groups),
                  known=sum(v==1 for b,items,labels in groups for v in labels))
    w,t=[{tuple(x[:3]) for x in checks[m]['lines']} for m in ('win','lex')]
    a['only_win']=[x for x in checks['win']['lines'] if tuple(x[:3]) not in t]
    a['only_lex']=[x for x in checks['lex']['lines'] if tuple(x[:3]) not in w]
    out[g]=a
    print(g,len(a['lex']['all_pass']),a['lex']['items'],a['lex']['known'],len(w-t),len(t-w))
if sys.argv[1:]==['save']:
    with (D/'details.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(out,allow_nan=False,separators=(',',':'))+'\n')
else:assert load('details.json')==out
print('M3 group membership OK')
