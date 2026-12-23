"""Independent post-run checks. Read-only, stdlib only. No execution or generation."""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime
import json,hashlib,math,random,subprocess,sys
if not __debug__:raise ValueError('assertions required')
D=Path(__file__).resolve().parent
H=D.parent/'e27'
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dt=datetime.fromisoformat
new=read(D/'sealed.json'); old=read(H/'sealed.json'); s=read(D/'summary.json')
fees=read(D/'score_ns.json')
assert sha(D/'sealed.json')=='ac79c3dfbaff0d6b53567efd4f7bc2ea616b7fd4f05847a5c309fc8cdcb67bce'
assert sha(D/'summary.json')=='fc0198b1c2504a5bfa3fa6ae43b84b9f3fd33f7a029cb902addf296441bccaaf'
assert json.loads(subprocess.check_output([sys.executable,'-B',str(D/'verify_inputs.py')]))==read(D/'coverage.json')
done={p:read(p/'finished.json') for p in (H,D)}
assert all(not list((p/'incidents').glob('*.json')) for p in (H,D))
assert set(done[D]['jobs'])=={p.name for p in (D/'jobs').glob('*.json')}
assert done[D]['seal']==sha(D/'sealed.json')
idmap={(b['source'],str(b['k'])):b for b in new['plan']}
assert len(idmap)==246
arm=('B0','B3');ks=('10','20','50')
ordered=[f"{b['index']:03}_{m}" for b in new['plan'] for m in b['arms']]
assert [l.split()[1] for l in (D/'run.log').read_text().splitlines() if l.startswith('DONE ')]==ordered
last=None;session=set();executions=0
for a in ordered:
 f=D/'jobs'/(a+'.json');u=read(f); session.add(u['session'])
 assert sha(f)==done[D]['jobs'][f.name]
 if last:assert dt(u['start'])>=last
 last=dt(u['finished'])
 assert abs((last-dt(u['start'])).total_seconds()-u['wall_ns']/1e9)<0.2
 executions+=len(u['rows'])
assert len(session)==1 and len(ordered)==492 and executions==4080 and dt(done[D]['finished'])>=last
audit=dict(run=new['run'],finished=done[D]['finished'],jobs=len(ordered),attempts=executions,sessions=sorted(session),
           seal=sha(D/'sealed.json'),raw_summary=sha(D/'summary.json'),incident_count=0,levels={},exceptions=[],shared=[],trends={})
def close(a,b):
 if a is None or b is None:assert a is b
 else:assert abs(a-b)<1e-8,(a,b)
def mean(xs):return math.fsum(xs)/len(xs) if xs else None
def bounds(xs):
 a=sorted(xs);return [a[math.ceil(len(a)*p)-1] for p in (.025,.975)]
for g,rec in s['summary'].items():
 labels=read(D.parent/'e1'/(g+'_events.json'))
 ns=defaultdict(dict); cases={c['bug']:c for c in new['cases'] if c['gen']==g}
 names=sorted(cases);assert len(names)==70
 groups=defaultdict(list)
 for bug in names:groups[bug.split('-')[0]].append(bug)
 for k in ks:
  z=rec['levels'][k];totals=Counter();phase={m:Counter() for m in arm}
  observed={m:defaultdict(list) for m in arm};identities=Counter();members=Counter()
  costs={m:[] for m in arm};slower=0;special=[]
  for bug in names:
   c=cases[bug];r=c['levels'][k];ids=r['ids'];origin=r['origin']
   totals[origin]+=1
   reported=s['rows'][g][bug][k]
   assert (reported['n'],reported['origin'])==(len(ids),origin)
   if not ids:
    assert origin=='empty'; ns[bug][k]=(0,0);continue
   if origin=='E27':
    root=H;donor=new['cases'][r['donor']];plan=old['plan'][donor['historical']]
    assert donor['bug']==bug and plan['orders']['light']==donor['levels']['50']['ids']
    if plan['gen']==g:assert plan['orders']['light']==ids
    else:assert (bug,g,plan['gen'],ids,plan['orders']['light'])==('Csv-12','qwen','deepseek',[3,2],[1,0])
   else:
    root=D;plan=idmap[c['index'],'10' if origin=='share10' else k]
    assert ids==plan['orders']['light'] and plan['gen']==g
   if origin!='E28' and k!='50':
    audit['shared'].append([g,k,bug,origin,plan['gen'],plan['index'],len(ids)])
   assert plan['bug']==bug and len(ids)==len(plan['orders']['light'])
   assert all(done[root]['metadata'][bug][f]==new['metadata'][bug][f] for f in ('trigger_sha','relevant_sha'))
   charge=fees[c['index']][k]/1e9 if k!='50' else plan['fee']['light']
   pair=[];ref={};exception=False;stamps=set()
   for m in arm:
    f=root/'jobs'/(f"{plan['index']:03}_{m}.json")
    assert sha(f)==done[root]['jobs'][f.name]
    u=read(f);a=reported[m];stamps.add(u['session'])
    assert (u['gen'],u['bug'],u['arm'],u['order'],u['fee'])==(plan['gen'],bug,m,plan['arms'].index(m),plan['fee']['light'])
    assert [t['i'] for t in u['rows']]==plan['orders']['light']
    if root==D:assert u['source']==c['index'] and (k=='10' or origin=='share10')==(u['k']==10)
    wall=u['wall_ns'];pair.append(wall);costs[m].append((wall,charge,origin))
    close(wall/1e9,a['wall']);close(charge,a['fee']);close(wall/1e9+charge,a['total'])
    parse=u['parse'];assert bool(parse)==(m=='B3')
    prev=0;clock=Counter();results={};outcomes=Counter();count=0
    if parse:
     prev=clock['syntax']=parse['ns']
     assert parse['checkout']['returncode']==0 and not parse['checkout']['timeout']
     assert len(parse['batches'])==1 and parse['batches'][0]['reason'] in ('ok','configuration','source')
     assert dict(zip(map(str,ids),parse['states'],strict=True))==a['parse']
    for pos,(i,t) in enumerate(zip(ids,u['rows'],strict=True)):
     status=t['status'];st=t['stages'];pr=t['probes'];end=t['finish_ns']
     assert prev<=t['start_ns']<=end<=t['end_ns']<=wall
     prev=t['end_ns'];clock['cleanup']+=t['cleanup_ns']
     for field,src in st.items():clock[field]+=src['ns']
     for v in pr:
      assert v['kind']=='trigger' and v['state'] in ('fail','pass') and not v['timeout']
      clock['trigger']+=v['ns']
     outcomes[status]+=1;count+=int('full' in st)
     if m=='B0':ref[i]=status
     if m=='B3' and parse['states'][pos]=='reject':
      assert status=='syntax_failed' and not st and ref[i]=='compile_failed'
     else:
      assert {'checkout','compile','apply'}<=set(st)
      if status=='compile_failed':assert st['compile']['diagnostic'] and ref[i]=='compile_failed'
      if status=='probe_failed':
       assert len(pr)==1 and pr[0]['state']=='fail' and 'full' not in st and ref[i] in ('tests_failed','full_timeout')
      if status in ('passed','tests_failed'):
       assert len(pr)==int(m=='B3') and all(p['state']=='pass' for p in pr)
       assert st['full']['returncode']==0 and (st['full']['failures']==0)==(status=='passed')
       assert ref[i]==status
     if any(o.get('timeout') for o in st.values()) or end-t['start_ns']>180*10**9:
      assert status=='full_timeout' and m=='B0' and st['full']['timeout']
      exception=True
      audit['exceptions'].append(dict(source=g,k=k,bug=bug,candidate=i,job=f.name,origin=origin,
       stage='full',stage_ns=st['full']['ns'],candidate_ns=end-t['start_ns']))
     if m=='B3' and ref[i]=='full_timeout':assert status=='probe_failed'
     _,past,y=labels[bug][i]
     state=('unknown' if past!='passed' or y is None else 'known' if y==1 else 'wrong') if status=='passed' else ''
     results[i]=(end/1e9,state)
    clock['other']=wall-sum(clock.values());assert clock==Counter(a['phase_ns']) and min(clock.values())>=0
    phase[m].update(clock);assert count==a['complete_tests'] and outcomes==Counter(a['terminal'])
    totals[m+'_full']+=count
    for field in ('known','unknown','wrong','passed'):
     keep=[i for i,(sec,t) in results.items() if t and (field==t or field=='passed')]
     assert keep==a[field] and keep==reported['B0'][field]
     identities[m+field]+=len(keep);members[m+field]+=int(bool(keep))
     if field in ('known','passed'):
      key='first' if field=='passed' else 'correct'
      raw=results[keep[0]][0] if keep else None
      for name,val in ((key+'_path',raw),(key,raw+charge if keep else None)):
       close(val,a[name])
       if keep:observed[m][name].append(val)
      for cap in ('180','600'):
       subset=[i for i,(sec,t) in results.items() if sec+charge<=int(cap)]
       hit=[i for i in keep if i in subset]
       assert subset==a['caps'][cap]['ids'] and hit==a['caps'][cap][field]
       assert not reported['B0']['caps'][cap][field] or hit
       totals[m+field+cap]+=int(bool(hit))
   assert len(stamps)==1 and bool(reported['issues'])==exception
   if exception:special.append(bug)
   ns[bug][k]=tuple(pair);slower+=pair[0]<pair[1]
  assert slower==z['slower'] and len(special)==z['issues']
  for m in arm:
   q=z[m]; assert totals[m+'_full']==q['full_tests']
   close(sum(phase[m].values())/1e9,q['wall']);close(math.fsum(t[1] for t in costs[m]),q['fee'])
   if k!='50':close(sum(t[0] for t in costs[m] if t[2]=='E28')/1e9,z['new_only'][m]['wall'])
   for f,xs in observed[m].items():
    close(mean(xs),q[f]['mean']);close((sum(min(600,x) for x in xs)+600*(70-len(xs)))/70,q[f]['cap600'])
   for field in ('passed','known','unknown','wrong'):
    assert q[field]==dict(defects=members[m+field],candidates=identities[m+field])
   for cap in ('180','600'):
    for field in ('passed','known'):assert totals[m+field+cap]==q['caps'][cap][field]
  audit['levels'][g+'_'+k]=dict(phase_ns=phase,totals=totals,slower=slower,issues=special)
 def val(k,bag):
  a=sum(ns[b][k][0] for b in bag);e=a-sum(ns[b][k][1] for b in bag)
  return e/1e9,e*100/a
 def diff(bag):return val('20',bag)[1]-val('10',bag)[1]
 rng=random.Random(20261223);boot={k:[] for k in ks};delta=[]
 for _ in range(5000):
  bag=[v[rng.randrange(len(v))] for v in groups.values() for j in range(len(v))]
  for k in ks:boot[k].append(val(k,bag))
  delta.append(boot['20'][-1][1]-boot['10'][-1][1])
 for k in ks:
  for j,(avg,interval) in enumerate([('saved_seconds','seconds_ci'),('saved_pct','pct_ci')]):
   close(val(k,names)[j],rec['levels'][k][avg])
   for a,b in zip(bounds([v[j] for v in boot[k]]),rec['levels'][k][interval]):close(a,b)
 fresh=[b for b,c in cases.items() if all(c['levels'][k]['origin']=='E28' for k in ks[:2])]
 assert len(fresh)==rec['fresh_n'];close(diff(fresh),rec['fresh_pp']);close(diff(names),rec['change_pp'])
 for a,b in zip(bounds(delta),rec['change_ci']):close(a,b)
 leave={p:diff([b for b in names if b not in v]) for p,v in groups.items()}
 for p,v in leave.items():close(v,rec['drop_project'][p])
 ok=bounds(delta)[0]>0 and min(leave.values())>0 and diff(fresh)>0 and all(val(k,names)[0]>0 and not audit['levels'][g+'_'+k]['issues'] for k in ks[:2])
 assert ok==rec['supports']
 audit['trends'][g]=dict(delta_pp=diff(names),ci=bounds(delta),new_same_session=len(fresh),new_pp=diff(fresh),omit=leave,criteria_met=ok)
assert len(audit['shared'])==13 and len(audit['exceptions'])==2
assert s['increase_supported']==all(a['criteria_met'] for a in audit['trends'].values())
if (D/'audit.json').exists():assert read(D/'audit.json')==audit
print(json.dumps(audit,indent=2,sort_keys=True))

