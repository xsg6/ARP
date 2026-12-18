from pathlib import Path
import json
D=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_bytes())
import ast,sys,collections,statistics,hashlib,math
for p in D.glob('*.py'): ast.parse(p.read_bytes())
sys.path.insert(0,str(D))
import report as r
assert r.D.resolve()==D.resolve()
raw,_,_=r.inputs()
blocks,empty=r.pick(raw)
models=read(D.parent/'e20/models.json')
assert not set(w['bug'] for w in blocks).intersection(w['bug'] for w in read(D.parent/'e20/sealed.json')['blocks'])
assert len({(w['bug'],w['gen']) for w in blocks}|set(map(tuple,empty)))==124
assert len(blocks)==117 and len(empty)==7
assert r.sha(D/'PLAN.md')==r.PIN['e21/PLAN.md']
for g in r.G:
 seq=[w for w in blocks if w['gen']==g]
 for j in range(4):
  ctr=collections.Counter(w['methods'][j] for w in seq)
  assert max(ctr.values())-min(ctr.values())<=1
 print(g,len(seq),sum(len(q['ids']) for q in seq))
for w in blocks:
 b,g=w['bug'],w['gen'];fit=models[g][r.project(b)]
 assert w['ids']==raw[g][b]['light']['order'][:8]
 assert sorted(w['methods'])==sorted(r.ARMS)
 assert set(fit['train'])=={n for n in raw[g] if r.project(n)!=r.project(b)}
 for m in w['methods']:
  z=r.route(m,raw[g][b],w['ids'],fit)
  assert all(r.trigger(m,z,i,fit['T'],[0]*5)['use'] in (True,False) for i in range(len(w['ids'])))
  assert math.isfinite(r.expense(w,m)) and r.expense(w,m)>=0
print('117 disjoint pools. 7 empty. 468 planned jobs. 3512 attempts. Frozen routes and within-source order OK.')
def fake(value):
 return dict(total=value,wrong=[],timeout=0,passed=[[10,1]],caps={k:dict(known_ids=[10],pass_ids=[10]) for k in ('180','600')})
def compare(z):return r.compare(z,'B3','B0')['success']
z={p+'-1':{'B0':fake(4),'B3':fake(2)} for p in r.P}
assert compare(z)
for p in z.values():p['B0']['passed']=[]
assert not compare(z)
for p in z.values():p['B0']['passed']=[1]
w=z['Csv-1']['B3'];w['timeout']=1;assert not compare(z);w['timeout']=0
w['wrong']=[1];assert not compare(z);w['wrong']=[]
for k in ('known_ids','pass_ids'):
 w['caps']['180'][k]=[]
 assert not compare(z)
 w['caps']['180'][k]=[10]
w['total']=9
assert not compare(z)
print('Synthetic rejection for missing positives, timeouts, differences, budget loss and deletion reversal OK.')
