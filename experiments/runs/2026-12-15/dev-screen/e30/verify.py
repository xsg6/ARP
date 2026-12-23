"""Read-only E30 verification, rebuilt from anonymous E27/E28 jobs in nanoseconds."""
from pathlib import Path
import hashlib,json,sys,random,math,statistics
from collections import Counter,defaultdict
if not __debug__:raise ValueError('assertions required')
D=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
lock=read(D/'lock.json');seal=read(D/'seal.json');s=read(D/'summary.json')
assert all(sha(D.parent/k)==v for k,v in lock['inputs'].items())
assert all(sha(D/k)==v for k,v in seal['files'].items())
assert s['seal']==sha(D/'seal.json') and s['run']==seal['run']==lock['run']
def close(u,v):
 if u is None or v is None:assert u is v
 else:assert abs(u-v)<1e-8,(u,v)
E=D.parent/'e28';H=D.parent/'e27'
w=read(E/'sealed.json');z=read(H/'sealed.json')
hands={p:read(p/'finished.json')['jobs'] for p in [E,H]}
fees=read(E/'score_ns.json')
glist=['qwen','deepseek']
labels={g:read(D.parent/'e1'/(g+'_events.json')) for g in glist}
assert sha(D.parent/'e1/qwen_events.json')=='a26a563f2a4bee340844f20f8490fdad302782d0fb912bacd41c7e7d264e3c87'
assert sha(D.parent/'e1/deepseek_events.json')=='5fa030d1423c8cdb5ff1fbce383e189522690915b3f592b1ae1063deed8e1a94'
wanted={(b['gen'],b['bug'],b['k']):b for b in w['plan']}
records={};seen=set();timeouts=[];sources=Counter()
for c in w['cases']:
 bug=c['bug'];g=c['gen']
 for k,level in c['levels'].items():
  x=s['rows'][bug][g+k];members=level['ids'];tag=level['origin'];sources[tag]+=1
  assert x['origin']==tag and len(members)==x['n']
  if tag=='empty':
   assert not members and not x['fee'] and not any(x['ns']);records[g+k,bug]=(0,0,0,None);continue
  if tag=='E27':
   p=H;donor=w['cases'][level['donor']];plan=z['plan'][donor['historical']]
   assert plan['bug']==bug and plan['gen']==donor['gen']
   if g!=plan['gen']:assert bug=='Csv-12' and members==[3,2] and plan['orders']['light']==[1,0]
   else:assert members==plan['orders']['light']
  else:
   p=E;plan=wanted[g,bug,10 if tag=='share10' else int(k)]
   assert plan['orders']['light']==members
  price=plan['fee']['light'] if k=='50' else fees[c['index']][k]/1e9
  assert x['fee']==price
  times=[];hits=[];sessions=set();failed=0
  for arm in ('B0','B3'):
   f=p/'jobs'/(f"{plan['index']:03}_{arm}.json")
   assert sha(f)==hands[p][f.name];seen.add((p.name,f.name))
   a=read(f);sessions.add(a['session'])
   assert [t['i'] for t in a['rows']]==plan['orders']['light'] and a['arm']==arm
   times.append(a['wall_ns']);passed={}
   for n,r in zip(members,a['rows'],strict=True):
    if r['status']=='passed':passed[n]=r['finish_ns']/1e9+price
    for stage,q in [*r['stages'].items(),*(('trigger',probe) for probe in r['probes'])]:
     if q.get('timeout'):timeouts.append([g,k,bug,n,arm,stage]);failed+=1
   if arm=='B3':assert a['parse']['states'].count('configuration')==x['fallback']
   hits.append(passed)
  assert failed==x['timeouts']==x['timeout_flags'] and bool(failed)==bool(x['issues'])
  assert len(sessions)==1 and x['session'] in sessions
  assert times==x['ns'] and x['slower']==int(times[1]>times[0])
  known={n for n in hits[0] if labels[g][bug][n][1:] == ['passed',1]}
  assert hits[0].keys()==hits[1].keys() and len(known)==x['known'] and len(hits[0])==x['passed']
  for cap in (180,600):
   for ids in (known,hits[0].keys()):
    assert not any(hits[0][n]<=cap for n in ids) or any(hits[1][n]<=cap for n in ids)
  assert x['retained']
  records[g+k,bug]=(*times,len(members),x['session'] if p==E and tag=='E28' else None)
assert sum(p=='e28' for p,k in seen)==492 and len(records)==420
bugs=sorted(w['metadata']);ks=['10','20','50']
sets={'all':bugs}
for k in ks:
 sets['both'+k]=[b for b in bugs if min(records[g+k,b][2] for g in glist)>0]
sets['common']=sorted(set(sets['both10'])&set(sets['both20']))
sets['fresh']=[]
for b in sets['common']:
 ss={records[g+k,b][3] for g in glist for k in ks[:2]}
 if len(ss)==1 and None not in ss:sets['fresh'].append(b)
assert sets==s['sets']
checks=0
for scope,names in sets.items():
 target=s['groups'][scope];assert target['n']==len(names)>0
 years=[scope[4:]] if scope.startswith('both') else ks if scope=='all' else ks[:2]
 sample=[[(records[g+k,b][0], records[g+k,b][0]-records[g+k,b][1]) for b in names] for k in years for g in glist]
 def measures(idx):
  result={}
  for j,k in enumerate(years):
   for i,g in enumerate(glist):
    a=sample[2*j+i]
    denom=sum(a[u][0] for u in idx);gain=sum(a[u][1] for u in idx)
    assert denom>0
    result[g+k+'_pct']=gain/denom*100;result[g+k+'_s']=gain/len(idx)/1e9
   for suf in ('_s','_pct'):result['gap'+k+suf]=result['qwen'+k+suf]-result['deepseek'+k+suf]
  if len(years)>1:
   for suf in ('_s','_pct'):
    for g in glist:result[g+'_change'+suf]=result[g+'20'+suf]-result[g+'10'+suf]
    result['gap_change'+suf]=result['qwen_change'+suf]-result['deepseek_change'+suf]
  return result
 observed=measures(range(len(names)))
 assert set(observed)==set(target['point'])
 for k,v in observed.items():close(v,target['point'][k])
 groups=defaultdict(list)
 for i,b in enumerate(names):groups[b.split('-')[0]].append(i)
 if len(years)>1:
  for proj,ix in groups.items():close(measures([i for i in range(len(names)) if i not in ix])['gap_change_pct'],target['omit_project'][proj])
 rng=random.Random(20261223);val=defaultdict(list)
 for j in range(5000):
  draw=[]
  for a in groups.values():draw.extend(a[rng.randrange(len(a))] for _ in a)
  for f,n in measures(draw).items():val[f].append(n)
 for f,v in val.items():
  v.sort();l,r=target['intervals'][f];close(v[124],l);close(v[-126],r);checks+=1
assert len(timeouts)==2 and not s['gates']['integrity'] and s['supported']==all(s['gates'].values())
report=dict(run=lock['run'],archive_sha256=sha(D/'summary.json'),distinct_files=len(seen),origins=sources,levels=len(records),timeout_events=timeouts,
 intervals_checked=checks,scopes={k:len(v) for k,v in sets.items()},pairing='same defect across generators and conditions',no_new_validation=True)
p=D/'audit.json'
if not p.exists():
 with p.open('xb') as out:out.write((json.dumps(report,sort_keys=True,indent=2)+'\n').encode())
assert read(p)==report
print('independent verification',checks,len(seen),len(timeouts),sha(p))

