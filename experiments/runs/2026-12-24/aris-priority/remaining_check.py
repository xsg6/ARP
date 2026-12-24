"""Independently check the registered cases, observations and both coverage definitions."""
from postcheck import D,R,read,sha,save,enforce,guard
from remaining_inputs import probes,requests,answers
import base64,hashlib,operator,re,fcntl
from collections import Counter,defaultdict
P=D/'private-review'
def repeat(pair):
 if not pair or len(pair)!=2:return None,0
 rows=[]
 for raw in pair:
  tok=raw.split('|')
  if len(tok)!=13 or tok.pop()!='':continue
  row=[]
  for item in tok:
   if item.startswith('EX:'):
    assert re.fullmatch(r'EX:[\w.$]+',item);row.append(item);continue
   b=base64.b64decode(item,validate=True)
   assert base64.b64encode(b).decode()==item
   value=b.decode();assert value.startswith('V:') or value=='NULL'
   row.append(value)
  rows.append(row)
 return (rows[0] if len(rows)==2 and rows[0]==rows[1] else None),12*len(rows)
def oracle(b,x):
 if b=='Compress-31':
  octal=x.lstrip(' ').rstrip(' #')
  return 'rejected' if '#' in octal else str(int(octal,8))
 if b=='Compress-34':
  a,c=map(int,x.split(','));assert 0<=a<=2147483647 and 0<=c<=2147483647
  return '0/0/true/true'
 if b=='JxPath-12':
  assert x[0] in 'UDA'
  if x.endswith('@key'):return 'k1' if 'leaf' in x else 'k2'
  return 'amber' if 'leaf' in x else 'teal'
 assert b=='JxPath-20'
 def val(s):
  return {'$x + $y':5,'$x * $y':6,'$z':6,'$z - 1':5,'6':6}[s]
 lhs,op,rhs=re.split(' (<=|>=|<|>) ',x)
 return str({'<':operator.lt,'>':operator.gt,'>=':operator.ge,'<=':operator.le}[op](val(lhs),val(rhs))).lower()
def main():
 enforce();guard()
 locks=[(P/'remaining.lock').open(),(P/'remaining-check.lock').open('a')]
 for f in locks:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 pin=sha(D/'remaining-seal.json');s=read(D/'remaining-seal.json')
 assert pin=='d61f5e08a6b5d8e15b945aa343de83a55daf128d86c5689e6e313d26b74320c1'
 assert sha(R/'trial2.py')==s['trial'] and all(sha(D/k)==v for k,v in s['manifest'].items())
 assert all(sha(D.parent.parent/'tools/defects4j/framework/projects'/k)==v for k,v in s['pins'].items())
 assert all(hashlib.sha256(probes[k][1].encode()).hexdigest()==v for k,v in s['programs'].items())
 for b in s['order']:
  assert len(set(requests[b]))==12
  assert answers[b]==['V:'+oracle(b,x) for x in requests[b]]
 idx=lambda xs:{v['case']:v for v in xs}
 packs={a:read(P/('packet-'+a+'.json')) for a in 'AB'}
 bank=idx(packs['A']);assert len(bank)==209 and idx(packs['B'])==bank
 assignments=read(R/'private/map.json');assert len(assignments)==219 and set(bank)=={v['case'] for v in assignments}
 prior=read(D/'focused-check.json')
 leads=set(read(P/'blind-summary.json')['flags'])
 weak={k for k,v in bank.items() if all(not x.get('variants') and x.get('control')==x.get('reference') for x in v['observations'])}
 for name in ['additional','boundary-observations','cli-observations','jd58-isolated-observations','focused-observations']:
  a=read(P/(name+'-A.json'));assert idx(a)==idx(read(P/(name+'-B.json')))
  for v in a:
   k=v['case']
   if v['observations']:weak.discard(k)
   for y in v['observations']:
    x1,x2=y['observed'],y['reference']
    if name=='jd58-isolated-observations':
     if y['input_index'] in [9,10]:continue
     x1=x1[0];x2=x2[0]
    if name=='focused-observations' and y['eligibility'] not in ('split','control'):continue
    if x1!=x2:leads.add(k)
 assert len(weak)==prior['missing_either']==6 and len(leads)==prior['unique_leads']==29
 raw=read(D/'remaining-result.json')
 assert raw['seal']==pin and raw['new_labels']==0
 files=sorted((P/'remaining').glob('*.json'),key=lambda f:f.stat().st_mtime_ns)
 assert [f.stem for f in files]==s['order']==sorted(raw['by_defect'])
 hashes={};seen=set();gain=set();standard=set();diff=set();record=defaultdict(list)
 report={};observed=0
 for f in files:
  b=f.stem;rec=read(f);hashes[b]=sha(f)
  k,=[k for k in weak if bank[k]['defect']==b];seen.add(k)
  assert (k,b,pin)==(rec['case'],rec['defect'],rec['seal'])
  rows=list(rec.get('probe',[None,None]))+[rec['checks'].get(x,{}).get('output') for x in ('BUGBASE',k)]
  decoded=[repeat(x) for x in rows];observed+=sum(v for _,v in decoded)
  n,r,h,c=[z for z,_ in decoded]
  ok=n is not None and h==n and r is not None
  v=dict(errors=len(rec['errors']),aborted='aborted' in rec,controls=ok,stable=c is not None,
   covered=False,normal_coverage=False,leads=False)
  counts=Counter()
  if ok:
   used=[];split=[];normal=[];unequal=[]
   for i,x in enumerate(requests[b]):
    expected='V:'+oracle(b,x)
    status='unusable'
    if expected!=r[i]:counts['reference_mismatch']+=1
    else:
     used.append(i+1)
     status='same_control'
     if n[i]!=r[i]:
      split.append(i+1);status='rejection' if expected=='V:rejected' else 'different_control'
      if status=='different_control':normal.append(i+1)
     if c:
      counts['eligible']+=1
      if c[i]!=r[i]:unequal.append(i+1);counts[status+'_differences']+=1
      if c[i]=='V:rejected':counts['rejected']+=1
      if c[i].startswith('EX:'):counts['uncaught']+=1
    if c:record[k].append(dict(input_index=i+1,eligibility=status,observed=c[i],reference=r[i],original=n[i],overlay=h[i]))
   if c and split:gain.add(k)
   if c and normal:standard.add(k)
   if unequal:diff.add(k)
   v.update(covered=k in gain,normal_coverage=k in standard,leads=k in diff,eligible=used,split=split,normal=normal,differences=unequal)
  assert v==raw['by_defect'][b]
  report[b]=dict(counts)
 assert len(seen)==4 and standard<=gain<=seen and diff<=seen
 assert {bank[k]['defect'] for k in weak-seen}=={'JacksonDatabind-93'}
 for a,pack in packs.items():
  path=P/('remaining-observations-'+a+'.json')
  save(path,[dict(case=v['case'],observations=record.get(v['case'],[])) for v in pack])
  assert [x['case'] for x in read(path)]==[x['case'] for x in pack]
 assert idx(read(P/'remaining-observations-A.json'))==idx(read(P/'remaining-observations-B.json'))
 save(P/'remaining-digests.json',dict(jobs=hashes,packets={a:sha(P/('remaining-observations-'+a+'.json')) for a in 'AB'}))
 out=dict(program=sha(D/'remaining_check.py'),inputs={f:sha(D/f) for f in ['remaining-seal.json','remaining-result.json','focused-check.json']},
  defects=4,candidates=4,designed=48,planned=s['planned'],observed=observed,report=report,
  assignments=219,changes=209,prior_public=185,new_normal=len(standard),new_accepted_rejection_only=len(gain-standard),
  normal_total=185+len(standard),expanded_total=185+len(gain),internal_only=18,normal_missing_both=len(weak-standard),
  expanded_missing_both=len(weak-gain),skipped=2,prior_leads=len(leads),new_leads=len(diff-leads),unique_leads=len(leads|diff),new_labels=0)
 save(D/'remaining-check.json',out)
 print('verified',observed,len(standard),len(gain),len(diff-leads),sha(D/'remaining-check.json'))
if __name__=='__main__':main()
