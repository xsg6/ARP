"""Independent reconstruction from raw anonymous timing records and frozen labels."""
import os
os.environ['CUDA_VISIBLE_DEVICES']=''
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,random,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
if not __debug__:raise ValueError('assertions required')
d=Path(__file__).resolve().parent;E=d.parent/'e28';H=d.parent/'e27'
rd=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
s=rd(d/'summary.json');lock=rd(d/'lock.json');seal=rd(d/'seal.json')
assert s['seal']==sha(d/'seal.json') and s['run']==seal['run']==lock['run']
for p,h in lock['inputs'].items():assert sha(d.parent/p)==h
for p,h in seal['files'].items():assert sha(d/p)==h
w=rd(E/'sealed.json');prior=rd(H/'sealed.json')
done={k:rd(k/'finished.json')['jobs'] for k in [E,H]};fees=rd(E/'score_ns.json')
jobs={(q['bug'],q['gen'],q['k']):q for q in w['plan']}
labels={g:rd(d.parent/'e1'/(g+'_events.json')) for g in ('qwen','deepseek')}
rankings={g:rd(d.parent/'e1'/(g+'_frozen.json')) for g in labels}
by={(r['bug'],r['gen'],r['k']):r for r in s['rows']}
assert len(by)==len(s['rows'])==420
seen=set();exceptions=[];obs=[];empty=Counter();count=Counter()
for c in w['cases']:
 b=c['bug'];g=c['gen'];hist=c['levels']['50']['first']
 for k in (10,20,50):
  t=c['levels'][str(k)];idx=[j for j,first in hist if first<k];r=by[b,g,k]
  ids=[j for j in rankings[g][b]['light']['order'] if j in idx]
  n=len(ids)
  assert ids==t['ids'] and n==r['n'] and r['draws']==t['draws'] and r['valid']==t['parsed']
  assert r['duplicates']==t['parsed']-n and r['origin']==t['origin']
  count[t['origin']]+=1
  if not n:
   empty['no_generation' if not t['draws'] else 'no_candidate']+=1
   assert r['metrics']['compile'] is None and r['saved']==r['b0_ns']==r['b3_ns']==r['fee']==0
   continue
  cl=Counter(labels[g][b][i][1] for i in ids)
  assert dict(cl)==r['e1']
  vals=[cl['compile_failed']/n,t['parsed']/t['draws'],(t['parsed']-n)/t['draws'],cl['tests_failed']/n,cl['passed']/n]
  assert vals==[r['metrics'][z] for z in ('compile','parsed','duplicate','tests','passed')]
  if t['origin']=='E27':
   p=H;donor=w['cases'][t['donor']];plan=prior['plan'][donor['historical']]
   assert plan['bug']==b and plan['orders']['light']==donor['levels']['50']['ids']
   if g!=plan['gen']:assert (b,ids,plan['orders']['light'])==('Csv-12',[3,2],[1,0])
   else:assert ids==plan['orders']['light']
  else:
   p=E;plan=jobs[b,g,10 if t['origin']=='share10' else k]
   assert plan['orders']['light']==ids
  assert r['fee']==(plan['fee']['light'] if k==50 else fees[c['index']][str(k)]/1e9)
  times=[];passed=[];to=0
  for arm in ['B0','B3']:
   f=p/'jobs'/('%03d_%s.json'%(plan['index'],arm))
   assert sha(f)==done[p][f.name];seen.add((p.name,f.name));a=rd(f)
   assert [z['i'] for z in a['rows']]==plan['orders']['light'] and a['arm']==arm
   times.append(a['wall_ns'])
   passed.append([i for i,z in zip(ids,a['rows'],strict=True) if z['status']=='passed'])
   if arm=='B3':assert a['parse']['states'].count('configuration')==r['config_fallback']
   for i,z in zip(ids,a['rows'],strict=True):
    if z['status'].endswith('timeout'):
     to+=1;exceptions.append([b,g,k,i,arm,z['status']])
  assert to==r['timeout'] and r['retained'] and passed[0]==passed[1]
  assert times==[r['b0_ns'],r['b3_ns']] and r['saved']==(times[0]-times[1])/1e9
  yes=sum(labels[g][b][i][1:]==['passed',1] for i in passed[0])
  wrong=sum(labels[g][b][i][1:]==['passed',0] for i in passed[0])
  assert r['known']==yes and r['wrong']==wrong and r['unknown']==len(passed[0])-yes-wrong
  obs.append((b,g,k,n,t['origin'],vals,(times[0]-times[1])/1e9))
assert len(seen)==758 and len(exceptions)==2
names=sorted(w['metadata']);assert names==lock['targets']
strata=defaultdict(list)
for j,name in enumerate(names):strata[name.split('-')[0]].append(j)
rng=random.Random(20261223)
bs=np.array([[a[rng.randrange(len(a))] for a in strata.values() for _ in a] for _ in range(5000)])
def agree(a,b):
 if a is None or b is None:assert a is b
 else:assert abs(a-b)<1e-7,(a,b)
def calc(tag):
 rows=[v for v in obs if (v[2]==50)==(tag=='historical')]
 if tag=='new':rows=[v for v in rows if v[4]=='E28']
 if tag in ('qwen','deepseek'):rows=[v for v in rows if v[1]==tag]
 if tag.startswith('k'):rows=[v for v in rows if v[2]==int(tag[1:])]
 if tag.startswith('omit_'):rows=[v for v in rows if v[0].split('-')[0]!=tag[5:]]
 u=s['models'][tag];assert len(rows)==u['n'] and len(set(v[0] for v in rows))==u['bugs']
 projects=sorted({v[0].split('-')[0] for v in rows})
 cells=sorted({v[1:3] for v in rows})
 freq=Counter(r[0] for r in rows)
 # Use a different reference project and source cell, and centered pool sizes.
 z=np.array([[1,(n-8)/10,((n-8)/10)**2,*[b.split('-')[0]==p for p in projects[:-1]],*[(g,k)==c for c in cells[:-1]]] for b,g,k,n,*_ in rows],float)
 assert u['columns']==z.shape[1]
 ix=np.array([names.index(r[0]) for r in rows])
 y=np.array([r[-1] for r in rows])
 mult=np.array([1/freq[r[0]] if tag=='equal' else 1 for r in rows])
 def ols(x,t):
  weight=np.sqrt(mult*t[ix])
  fit,_,rank,_=np.linalg.lstsq(x*weight[:,None],y*weight,rcond=None)
  return float(fit[-1]/10) if rank==x.shape[1] else None
 checks=0
 for j,key in enumerate(['compile','parsed','duplicate','tests','passed']):
  if key not in u['point']:continue
  X=np.column_stack((z,[v[5][j] for v in rows]))
  agree(ols(X,np.ones(70)),u['point'][key])
  if 'ci' in u:
   sample=[ols(X,np.bincount(draw,minlength=70)) for draw in bs]
   assert sample.count(None)==u['missing'][key]
   if None in sample:assert u['ci'][key] is None
   else:
    sample.sort();agree(sample[124],u['ci'][key][0]);agree(sample[-126],u['ci'][key][1])
   checks+=1
 return checks
tags=['main','new','equal','historical','qwen','deepseek','k10','k20']+['omit_'+p for p in strata]
assert set(s['models'])==set(tags)
checks=sum(calc(tag) for tag in tags);assert checks==12
ci=s['models']['main']['ci']['compile'];point=s['models']['main']['point']['compile']
betas=[s['models'][k]['point']['compile'] for k in tags if k!='historical']
ok=bool(ci and point and all(v is not None and point*v>0 for v in [*ci,*betas]))
assert ok==s['primary_stable']
audit=dict(run=s['run'],sha256=sha(d/'summary.json'),verified_intervals=checks,verified_fits=sum(len(v['point']) for v in s['models'].values()),
    files=len(seen),origins=count,empty=empty,levels=len(by),timeout_events=exceptions,stable=ok)
p=d/'audit.json'
if not p.exists():
 with p.open('xb') as out:out.write((json.dumps(audit,indent=2,sort_keys=True)+'\n').encode())
assert audit==rd(p)
print('verified independently',checks,len(seen),sha(p))

