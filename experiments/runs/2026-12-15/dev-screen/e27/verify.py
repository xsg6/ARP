"""Independent E27 raw-data audit. Uses no experiment or scoring code. Run with Python 3.10+."""
import json, math, random, sys, hashlib, re
from pathlib import Path
from collections import Counter, defaultdict
from statistics import fmean
if not __debug__:raise SystemExit('Run without -O')
root=Path(__file__).resolve().parent
read=lambda f:json.loads((root/f).read_bytes())
sha=lambda f:hashlib.sha256((root/f).read_bytes()).hexdigest()
assert sha('sealed.json')=='0442a8fc82006e83b0e5b1e9cc72f3567d7544784e9d5c128d12dca9295713eb'
assert sha('summary.json')=='c48f74a23e8d5230820a8362a67b84d64dc866d8d4b7318af1e1b7997a3264d0'
plan,done,report=map(read,['sealed.json','finished.json','summary.json'])
assert plan['run']==done['run']==report['run'] and plan['gpu']==False
for paths,folder in [(plan[k],root) for k in ['program','inputs']]+[(plan[k],root.parent) for k in ['before','after']]:
 for path,digest in paths.items():assert sha(folder/path)==digest,(path,digest)
assert sha('preflight.json')==plan['preflight'] and read('preflight.json')['ok']
assert {p.name:sha(p) for p in (root/'jobs').glob('*.json')}==done['jobs']
assert not list((root/'incidents').glob('*.json'))
assert read('progress.json')['phase']=='measured'
arms='B0 B1 B2 B3 P A R M0 M3'.split()
gens=['qwen','deepseek']
meta=plan['metadata']
src={g:read('../e1/'+g+'_frozen.json') for g in gens}
labels={g:read('../e1/'+g+'_events.json') for g in gens}
project=lambda bug:bug.split('-')[0]
bugs=sorted(meta)
assert len(bugs)==70 and set(done['metadata'])==set(meta)
for b in bugs:
 assert done['metadata'][b]=={k:meta[b][k] for k in ['trigger_sha','relevant_sha']}
assert all(set(src[g])==set(labels[g])==set(bugs) for g in gens)
allp=[(b,g) for b in sorted(bugs,key=lambda b:hashlib.sha256(('E27|'+b).encode()).digest()) for g in gens]
nz=[t for t in allp if src[t[1]][t[0]]['light']['order']]
assert [(v['bug'],v['gen']) for v in plan['plan']]==nz
assert sorted(map(tuple,plan['empty']))==sorted(set(allp)-set(nz)) and len(nz)==133
for b,g in plan['empty']:assert not labels[g][b] and not src[g][b]['multi']['order']
def same(a,b):
 assert math.isclose(a,b,abs_tol=1e-7,rel_tol=1e-11),(a,b)
def decode(pre,st,probe,limit):
 if pre=='reject':
  assert not st and not probe
  return 'syntax_failed'
 if st['checkout']['timeout']:
  assert len(st)==1 and not probe
  return 'checkout_timeout'
 assert st['checkout']['returncode']==0 and 'apply' in st
 c=st['compile'];assert not c['timeout']
 if c['returncode']!=0:
  assert c['returncode']==1 and c['diagnostic'] and not probe and 'full' not in st
  return 'compile_failed'
 assert len(probe)<=limit
 for j,u in enumerate(probe):
  if u['timeout']:
   assert u['state']=='timeout' and 'full' not in st and j+1==len(probe)
   return 'probe_timeout'
  assert u['returncode']==0 and isinstance(u['failures'],int)
  if u['failures']:
   assert u['state']=='fail' and u['reason']=='confirmed' and j+1==len(probe) and 'full' not in st
   return 'probe_failed'
  assert u['state']=='pass' and u['reason']=='clean'
 assert len(probe)==limit
 f=st['full']
 if f['timeout']:return 'full_timeout'
 assert f['returncode']==0 and isinstance(f['failures'],int)
 return 'passed' if f['failures']==0 else 'tests_failed'
ledger={g:{} for g in gens}
timeouts=[];batch=[];sessions=set();seq=Counter();prev='';processed=0
for k,item in enumerate(plan['plan']):
 b,g=nz[k];n=len(labels[g][b]);assert n==item['n'] and k==item['index']
 pos=seq[g,project(b)];seq[g,project(b)]+=1
 rot=[0,1,-1,2,-2,3,-3,4,-4][::(-1 if pos%18>=9 else 1)]
 assert [arms[(pos+r)%9] for r in rot]==item['arms']
 pool=ledger[g][b]={}
 for ix,a in enumerate(item['arms']):
  key=f'{k:03}_{a}';batch.append(key);job=read(f'jobs/{key}.json')
  assert [job[x] for x in ('run','bug','index','gen','arm','order')]==[plan['run'],b,k,g,a,ix]
  assert prev<=job['start']<job['finished']
  prev=job['finished'];sessions.add(job['session'])
  typ='multi' if a.startswith('M') else 'light'
  frozen=src[g][b][typ]
  ids=[r['i'] for r in job['rows']]
  assert ids==frozen['order']==item['orders'][typ] and sorted(ids)==list(range(n))
  fee=job['fee'];assert fee==item['fee'][typ]==frozen['prep']
  ds=job['parse'];assert bool(ds)==(a in ['B1','B3','M3','P'])
  counts=Counter();clock=Counter();syn={};at=0
  if ds:
   assert ds['checkout']['returncode']==0 and not ds['checkout']['timeout']
   assert [v['size'] for v in ds['batches']]==([1]*n if a=='P' else [n])
   assert all(not v['original_fault'] and v['reason'] in ('ok','configuration','source') for v in ds['batches'])
   assert ds['checkout']['ns']+sum(v['ns'] for v in ds['batches'])+ds['cleanup_ns']<=ds['ns']
   syn=dict(zip(ids,ds['states'],strict=True));at=clock['syntax']=ds['ns']
   counts.update('syntax_'+t for t in syn.values())
  terminal={};returns={};label={};late=0;rejected_later=0
  for r in job['rows']:
   i=r['i']; st=r['stages'];probe=r['probes']
   assert all(z['kind']==('relevant' if a=='R' else 'trigger') for z in probe)
   outcome=decode(syn.get(i),st,probe,meta[b]['triggers'] if a=='A' else int(a in ['B2','B3','R','P','M3']))
   assert outcome==r['status']
   terminal[i]=outcome;counts[outcome]+=1
   start,finish,end=(r[h+'_ns'] for h in ('start','finish','end'))
   assert at<=start<=finish<=finish+r['cleanup_ns']<=end<=job['wall_ns']
   at=end;clock['cleanup']+=r['cleanup_ns']
   assert sum(v['ns'] for v in list(st.values())+probe)<=finish-start
   if outcome.endswith('_timeout'):
    timeouts.append(dict(source=g,bug=b,i=i,arm=a,terminal=outcome,seconds=(finish-start)*1e-9))
   if finish-start>180000000000:late+=1
   for stage,z in st.items():clock[stage]+=z['ns'];counts[stage+'_calls']+=1
   for z in probe:clock[z['kind']]+=z['ns'];counts['probe_'+z['state']]+=1
   if outcome=='probe_failed' and len(probe)>1:rejected_later+=1
   if outcome=='tests_failed' and probe:counts['probe_pass_full_fail']+=1
   returns[i]=fee+finish/1e9
   if outcome=='passed':
    _,old,val=labels[g][b][i]
    label[i]='unknown' if old!='passed' or val is None else ('known' if val==1 else 'wrong')
   processed+=1
  clock['other']=job['wall_ns']-sum(clock.values());assert min(clock.values())>=0
  wall=job['wall_ns']/1e9
  caps={str(t):{'ids':[i for i in ids if returns[i]<=t],
           'passed':[i for i in label if returns[i]<=t],
           'known':[i for i in label if label[i]=='known' and returns[i]<=t]} for t in (180,600)}
  result=pool[a]=dict(fee=fee,wall=wall,total=wall+fee,caps=caps,phase_ns=dict(clock),counts=dict(counts),
       passed=list(label),parse={str(i):s for i,s in syn.items()},session=job['session'])
  for status in ['known','unknown','wrong']:result[status]=[i for i in label if label[i]==status]
  for f,c in [('first','passed'),('correct','known')]:result[f]=returns[result[c][0]] if result[c] else None
  saved=report['rows'][g][b][a]
  for name,val in result.items():assert val==saved[name],(b,g,a,name)
  result.update(outcomes=terminal,late=late,later_failure=rejected_later)
 for a in arms:
  v=pool[a];issues=[]
  for i,status in v['outcomes'].items():
   if {'probe_failed':'tests_failed','syntax_failed':'compile_failed'}.get(status,status)!=pool['B0']['outcomes'][i]:issues.append('disagreement_'+str(i))
   if status.endswith('_timeout'):
    issues+=['status_'+str(i),'deadline_'+str(i),('test_tool_' if status=='probe_timeout' else 'timeout_')+str(i)]
  assert sorted(issues)==sorted(report['rows'][g][b][a]['issues']),(b,g,a,issues)
  v['issues']=issues
 assert pool['B3']['parse']==pool['P']['parse']==pool['B1']['parse']==pool['M3']['parse']
assert len(batch)==1197 and processed==24957 and len(sessions)==1
log=(root/'run.log' if (root/'run.log').exists() else root/'worker.local').read_text()
assert re.findall(r'^(?:START|DONE) (\S+)',log,re.M)==[k for k in batch for _ in range(2)]
assert len(timeouts)==5 and len(set((t['source'],t['bug'],t['i']) for t in timeouts))==2
assert sum(v['late'] for group in ledger.values() for pool in group.values() for v in pool.values())==5
out=dict(run=plan['run'],jobs=len(batch),processed=processed,sessions=len(sessions),time_limits=timeouts,
         summary_sha256=sha('summary.json'),known_erratum='DeepSeek R probe_timeout combines probe state and terminal status. One raw timeout, not two.',
         resamples=5000,seed=20261219,results={})

clusters=defaultdict(list)
for b in bugs:clusters[project(b)].append(b)
rng=random.Random(20261219)
samples=[[group[rng.randrange(len(group))] for group in clusters.values() for _ in range(len(group))] for _ in range(5000)]
def interval(d):
 values=sorted(sum(d.get(z,0) for z in draw) for draw in samples)
 return [values[124],values[4874]]
def checkinterval(d,ref):
 a,b=interval(d);same(a,ref[0]);same(b,ref[1])
pairs='B0_B3 B1_B3 B2_B3 P_B3 A_B3 R_B3 M0_M3 B0_M0 B3_M3 B0_M3 B2_A'.split()
for g,bybug in ledger.items():
 table=report['summary'][g]
 diag=out['results'][g]=dict(methods={},contrasts={},interactions={})
 for a in arms:
  v=table['methods'][a];pop=[r[a] for r in bybug.values()]
  for field in ('wall','fee','total'):same(sum(r[field] for r in pop),v[field])
  for field in ('passed','known','unknown','wrong'):assert sum(len(r[field]) for r in pop)==v[field]
  for field in ('counts','phase_ns'):
   cnt=Counter()
   for r in pop:cnt.update(r[field])
   assert dict(cnt)==v[field]
  assert sum(bool(r['issues']) for r in pop)==v['issues']
  for f in ['first','correct']:
   observed=[r[f] for r in pop if r[f] is not None]
   same(fmean(observed),v[f]['mean']);assert len(observed)==v[f]['n']
   for t in (180,600):
    same(t-sum(max(0,t-x) for x in observed)/70,v[f][str(t)])
  returned={}
  for t in ('180','600'):
   tt=v['budget'][t];items=[r['caps'][t] for r in pop]
   for h in ('passed','known'):assert sum(bool(u[h]) for u in items)==tt[h]
   assert sum(len(u['ids']) for u in items)==tt['completed']
   returned[t]=sum(1 for r in pop for i in r['caps'][t]['ids'] if r['outcomes'][i].endswith('_timeout'))
  terminal=Counter(y for r in pop for y in r['outcomes'].values())
  diag['methods'][a]=dict(terminal=dict(terminal),timeouts_among_returns=returned,
    failed_after_first_trigger=sum(r['later_failure'] for r in pop),
    passed_defects=sorted(b for b,j in bybug.items() if j[a]['passed']),
    known_defects=sorted(b for b,j in bybug.items() if j[a]['known']))
 for key in pairs:
  a,c=key.split('_');ref=table['comparisons'][key]
  d={b:r[a]['total']-r[c]['total'] for b,r in bybug.items()}
  assert ref['by_bug']==d
  net=sum(d.values());same(net,ref['net'])
  checkinterval(d,ref['savings_interval'])
  loo=[net-d.get(b,0) for b in bugs]
  same(min(loo),ref['min_drop'])
  for proj,group in clusters.items():same(net-sum(d.get(b,0) for b in group),ref['excluding_project'][proj])
  bad=[b for b,r in bybug.items() if any(r[v]['issues'] for v in {a,c,'B0'}) or
       any(set(r[a][v])!=set(r[c][v]) for v in ('passed','known'))]
  assert set(bad)==set(ref['problems'])
  losses=gains=0
  for t in ('180','600'):
   for f in ('passed','known'):
    left,right=({b for b,r in bybug.items() if r[m]['caps'][t][f]} for m in [a,c])
    assert left-right==set(ref['losses'][t+f]) and right-left==set(ref['gains'][t+f])
    losses+=len(left-right);gains+=len(right-left)
  checkinterval({b:int(b in right)-int(b in left) for b in bugs},ref['known_change_interval'])
  assert (not bad and left<right)==ref['extra_coverage']
  gates=dict(clean=not bad,retained=losses==0,faster=net>0,drop=min(loo)>0,projects=min(ref['excluding_project'].values())>0)
  assert gates==ref['gates'] and all(gates.values())==ref['passes_time_rule']
  if 'A' in [a,c]:
   for nt in ['single','multiple']:
    bugs1=[b for b in bybug if (meta[b]['triggers']==1)==(nt=='single')]
    section=ref['trigger_split'][nt]
    assert len(bugs1)==section['n']
    same(sum(d[b] for b in bugs1),section['net'])
    for m in (a,c):same(sum(bybug[b][m]['total'] for b in bugs1),section['per_arm'][m])
  diag['contrasts'][key]=dict(faster=sum(v>0 for v in d.values()),slower=sum(v<0 for v in d.values()),
     pct=net/table['methods'][a]['total']*100,losses=losses,gains=gains,predefined_time_rule=all(gates.values()),
     by_project={p:sum(d.get(b,0) for b in group) for p,group in clusters.items()})
 for kind,parts in [('syntax_trigger',['B0','B1','B2','B3']),('ranking_validation',['M0','M3','B0','B3'])]:
  diffs={b:sum(r[m]['total']*factor for factor,m in zip([1,-1,-1,1],parts)) for b,r in bybug.items()}
  tgt=table['interaction'][kind]
  same(sum(diffs.values()),tgt['net']);checkinterval(diffs,tgt['interval'])
  diag['interactions'][kind]=tgt
assert out['results']['deepseek']['methods']['R']['terminal']['probe_timeout']==1
assert report['summary']['deepseek']['methods']['R']['counts']['probe_timeout']==2
assert all(not v for v in report['claims'].values()) and len(report['claims'])==8
out['claims']=report['claims']
s=(json.dumps(out,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
dest=root/'audit.json'
if sys.argv[1:]==['--record'] and not dest.exists():dest.write_bytes(s)
if dest.exists():assert read('audit.json')==out
print('Verified all 1197 jobs, 24957 candidates across arms, 5 timeout events, 48 paired intervals and two budgets.')
