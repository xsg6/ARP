"""Independently parse repeated observations, including reference exceptions and missing flags."""
from postcheck import D,R,read,sha,enforce,guard,save
from collections import Counter,defaultdict
import re,fcntl,base64
P=D/'private-review'
def decode(v):
 b=base64.b64decode(v,validate=True)
 assert base64.b64encode(b).decode('ascii')==v
 s=b.decode('utf8')
 assert s.startswith('OK:') or re.fullmatch(r'EX:[\w.$]+',s)
 return s
def parse(pair):
 if not pair or len(pair)!=2 or pair[0]!=pair[1] or pair[0].startswith('!'):return {}
 rows={}
 for raw in pair:
  seq=raw.split('|')
  assert len(seq)==15 and seq.pop()==''
  values={}
  for i,e in enumerate(seq,1):
   a,b,c=e.split(',')
   assert re.fullmatch('[01]{2}|none|multiple',c)
   values[i]=(decode(a),decode(b),c)
  if rows:assert rows==values
  rows=values
 return rows
def main():
 enforce();guard()
 fp=[(P/'jackson58.lock').open(),(P/'jackson58-verify.lock').open('a')]
 for f in fp:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 s=read(D/'jackson58-seal.json');pin=sha(D/'jackson58-seal.json')
 assert pin=='5907deb64a21f5bbb5ea51d965f23eed6daa2f0afacdf41d5d1444bafe5b1474'
 assert all(sha(D/k)==h for k,h in s['manifest'].items()) and sha(R/'trial2.py')==s['trial']
 assert all(sha(D.parent.parent/'tools/defects4j/framework/projects/JacksonDatabind/patches'/k)==v for k,v in s['patches'].items())
 rec=read(P/'jackson58.json');run=read(D/'jackson58-result.json')
 assert rec['seal']==run['seal']==pin and rec['defect']==s['defect']
 assert s['cases']==18 and s['inputs']==14 and s['modes']==s['repeats']==2
 idx=lambda a:{v['case']:v for v in a}
 packs={k:read(P/('packet-'+k+'.json')) for k in 'AB'}
 a=idx(packs['A']);assert a==idx(packs['B']) and len(a)==209
 mapping=read(R/'private/map.json');assert len(mapping)==219 and set(a)=={v['case'] for v in mapping}
 older=set(read(P/'blind-summary.json')['flags'])
 empty={k for k,v in a.items() if all(not z.get('variants') and z.get('control')==z.get('reference') for z in v['observations'])}
 for name in ('additional','boundary-observations','cli-observations'):
  pair={k:read(P/(name+'-'+k+'.json')) for k in 'AB'}
  assert idx(pair['A'])==idx(pair['B'])
  for k in 'AB':assert [v['case'] for v in pair[k]]==[v['case'] for v in packs[k]]
  for v in pair['A']:
   if v['observations']:empty.discard(v['case'])
   if any(t['observed']!=t['reference'] for t in v['observations']):older.add(v['case'])
 assert len(empty)==28 and len(older)==23
 keys={k for k,v in a.items() if v['defect']==s['defect']}
 assert keys<=empty and len(keys)==18 and sorted(keys)==rec['roster']
 assert set(rec['checks'])==keys|{'BUGBASE'} and 'aborted' not in rec
 native,ref=map(parse,rec['probe']);base=parse(rec['checks']['BUGBASE']['output'])
 assert native and native==base and ref
 obs={k:parse(rec['checks'][k].get('output')) for k in keys}
 usable={k for k in keys if obs[k]}
 assert all((rec['checks'][k]['status']=='tested')==(k in usable) for k in keys)
 by=defaultdict(list);overall=Counter(cases=18,aborted=0,errors=len(rec['errors']),stable_controls=1)
 counts=[];controls=[];active=[];split=[];mechanism=[];faults=[]
 diffs=defaultdict(set);trace=defaultdict(list);valid=defaultdict(set)
 changed=set();support=set();signal=set();public=set();flags=Counter()
 for i in range(1,15):
  x=native[i];y=ref[i]
  if y[0].startswith('EX:'):faults.append(i)
  clean=x[0]==x[1] and y[0]==y[1]
  if not clean:overall['observer_control_changes']+=1
  if clean and i not in faults:
   active.append(i)
   if x[0]!=y[0]:split.append(i)
   elif i<=8 and len(x[2])==len(y[2])==2 and x[2][0]==y[2][0] and x[2]!=y[2]:
    mechanism.append(i)
  c=Counter()
  for k in sorted(keys):
   if k not in usable:c['unavailable']+=1;continue
   value=obs[k][i]
   by[k].append(dict(input_index=i,original=x,rebuilt=base[i],reference=y,observed=value))
   if value[0]!=value[1]:
    c['observer_changed']+=1;changed.add(k);continue
   c['normal' if value[0].startswith('OK:') else 'exception']+=1
   valid[k].add(i)
   if i in active and value[0]!=y[0]:
    diffs[k].add(i);c['difference']+=1
   if i in mechanism:
    cat='missing' if len(value[2])!=2 else 'reference' if value[2]==y[2] else 'original' if value[2]==x[2] else 'other'
    c['trace_'+cat]+=1;trace[k].append(cat)
   if i in faults:flags['normal_at_reference_exception' if value[0].startswith('OK:') else 'exception_at_reference_exception']+=1
  counts.append(dict(c))
  controls.append(dict(index=i,normal_original=x[0].startswith('OK:'),normal_reference=y[0].startswith('OK:'),
    same_return=x[0]==y[0],observer_neutral=clean,original_flag=x[2],reference_flag=y[2]))
 for k in keys:
  if k not in usable:overall['unavailable']+=1;continue
  overall['stable_candidates']+=1
  if k in changed:overall['observer_changed_candidates']+=1
  if diffs[k]:
   public.add(k);overall['public_difference_pairs']+=len(diffs[k])
   if diffs[k]&set(split):overall['differing_control_leads']+=1
   if diffs[k]-set(split):overall['matching_control_leads']+=1
  if split and set(split)<=valid[k]:
   overall['external_evidence']+=1;support.add(k)
  if mechanism and len(trace[k])==len(mechanism) and 'missing' not in trace[k]:
   signal.add(k)
   states=set(trace[k])
   category=next(iter(states)) if len(states)==1 else 'other'
   overall[category+'_trace']+=1
 assert run==dict(seal=pin,counts=dict(overall),public=active,different_controls=split,mechanism=mechanism,
    reference_exceptions=faults,mechanism_coverage=len(signal),public_leads=len(public),per_input=counts,new_labels=0)
 assert signal<=keys and support<=keys and public<=keys
 for k in 'AB':
  f=P/('jackson58-observations-'+k+'.json')
  save(f,[dict(case=v['case'],observations=by.get(v['case'],[])) for v in packs[k]])
  assert [x['case'] for x in read(f)]==[x['case'] for x in packs[k]]
 assert idx(read(P/'jackson58-observations-A.json'))==idx(read(P/'jackson58-observations-B.json'))
 save(P/'jackson58-observation-digests.json',dict(job=sha(P/'jackson58.json'),packets={k:sha(P/('jackson58-observations-'+k+'.json')) for k in 'AB'}))
 report=dict(program=sha(D/'jackson58_verify.py'),inputs={f:sha(D/f) for f in ['jackson58-seal.json','jackson58-result.json','cli-check.json']},
   assignments=219,unique=209,defects=1,cases=len(keys),stable=len(usable),controls=controls,public_pairs=sum(len(set(active)&v) for v in valid.values()),
   public_control_coverage=len(support),missing_public_after=len(empty-support),mechanism_coverage=len(signal),
   mechanism_only=len(signal-support),without_either=len(empty-signal-support),new_leads=len(public-older),
   unique_leads=len(public|older),reference_exception_pairs=flags,new_labels=0)
 save(D/'jackson58-verified.json',report)
 print('verified',len(usable),len(signal),len(support),len(public),sha(D/'jackson58-verified.json'))
if __name__=='__main__':main()
