"""Independent decoding and reconciliation. No model, score or adjudication fields."""
from postcheck import D,R,read,sha,save,enforce,guard
from collections import defaultdict,Counter
import base64,hashlib,fcntl,re
from focused_inputs import values,expected,probes
P=D/'private-review'
def parse(x):
 if not x or len(x)!=2:return None,0
 observations=[]
 for k in x:
  if not isinstance(k,str) or not k.endswith('|') or k.count('|')!=16:continue
  data={}
  for n,t in enumerate(k[:-1].split('|'),1):
   if re.fullmatch(r'EX:[\w.$]+',t):data[n]=t
   else:
    v=base64.b64decode(t,validate=True)
    assert base64.b64encode(v).decode('ascii')==t
    v=v.decode('utf8');assert v.startswith('V:') or v=='NULL'
    data[n]=v
  observations.append(data)
 return (observations[0] if len(observations)==2 and observations[0]==observations[1] else None),16*len(observations)
def main():
 enforce();guard()
 lock=[(P/'focused.lock').open(),(P/'focused-check.lock').open('a')]
 for l in lock:fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
 pin=sha(D/'focused-seal.json');s=read(D/'focused-seal.json')
 assert pin=='5fec89884ad274b7616ca4b74fc2f6557e72115594eb86b33175dfe7555727c2'
 assert all(sha(D/k)==v for k,v in s['inputs'].items()) and sha(R/'trial2.py')==s['trial']
 assert all(sha(D.parent.parent/'tools/defects4j/framework/projects'/k)==v for k,v in s['patches'].items())
 assert s['order']==['JacksonDatabind-83','Jsoup-24']
 assert all(hashlib.sha256(probes[b][1].encode('utf8')).hexdigest()==s['probes'][b] for b in s['order'])
 for b,vs in values.items():
  assert len(set(vs))==16
  for i,v in enumerate(vs,1):
   if b=='Jsoup-24':
    a=re.fullmatch(r'<script>(.*?)</script><span>trail</span>',v)
    assert expected[b][i-1]=='V:1/'+a.group(1)+'/trail'
   else:
    assert v[:2]==('R:' if i<=8 or 13<=i<=15 else 'D:' if i in (11,12) else 'N:')
    if i in (11,12):assert expected[b][i-1] is None
    elif i<=10:
     assert expected[b][i-1]==('V:21436587-1234-4321-9999-0123456789ab' if i<=8 else 'V:null')+'/1/true'
    else:assert expected[b][i-1]=='V:'+v[2:].strip('"').lower()+'/0/true'
 idx=lambda pack:{v['case']:v for v in pack}
 packets={k:read(P/('packet-'+k+'.json')) for k in 'AB'}
 bank=idx(packets['A'])
 assert bank==idx(packets['B']) and len(bank)==209
 assignment=read(R/'private/map.json')
 assert len(assignment)==219 and set(bank)=={v['case'] for v in assignment}
 leads=set(read(P/'blind-summary.json')['flags'])
 missing={k for k,v in bank.items() if not any(x.get('variants') or x.get('control')!=x.get('reference') for x in v['observations'])}
 for name in ['additional','boundary-observations','cli-observations']:
  a=read(P/(name+'-A.json'));b=read(P/(name+'-B.json'));assert idx(a)==idx(b)
  for v in a:
   if v['observations']:missing.discard(v['case'])
   if any(y['observed']!=y['reference'] for y in v['observations']):leads.add(v['case'])
 assert len(missing)==28 and len(leads)==23
 j=read(D/'jd58-isolated-result.json')
 additional=read(P/'jd58-isolated-observations-A.json')
 interior={v['case'] for v in additional if v['observations']}
 for v in additional:
  if any(t['observed'][0]!=t['reference'][0] and t['input_index'] in j['public'] for t in v['observations']):leads.add(v['case'])
 assert len(interior)==18 and interior<=missing and len(leads)==27
 raw=read(D/'focused-result.json')
 assert raw['seal']==pin and raw['new_labels']==0
 files=sorted((P/'focused').glob('*.json'),key=lambda x:x.stat().st_mtime_ns)
 assert [f.stem for f in files]==s['order']
 notes=defaultdict(list);covered=set();flagged=set();inputs={};details={};observed=0;dig={}
 for f in files:
  b=f.stem;rec=read(f);dig[b]=sha(f)
  keys=sorted(k for k in missing-interior if bank[k]['defect']==b)
  assert rec['seal']==pin and rec['roster']==keys and len(keys)==2 and rec['defect']==b
  data={}
  checks=rec['checks']
  runs=dict(zip(['native','reference'],rec.get('probe',[None,None])))
  runs.update({x:checks.get(x,{}).get('output') for x in keys+['BUGBASE']})
  for name,calls in runs.items():
   vals,n=parse(calls);observed+=n
   if vals:data[name]=vals
  ready=sorted(set(data)&set(keys))
  valid=all(x in data for x in ('native','reference','BUGBASE')) and data['native']==data['BUGBASE']
  c=dict(errors=len(rec['errors']),interrupted='aborted' in rec,candidates=2,stable=len(ready),controls=valid,covered=0,leads=0)
  if valid:
   useful=[];split=[];excl=Counter();count=Counter();dif=set();items=[]
   for i in range(1,17):
    x,y=data['native'][i],data['reference'][i]
    z=expected[b][i-1]
    status='policy' if z is None else 'exception' if y.startswith('EX:') else 'unexpected' if y!=z else 'split' if x!=y else 'control'
    if status in ('split','control'):
     useful.append(i)
     if x!=y:split.append(i)
    else:excl[status]+=1
    agg=Counter()
    for k in ready:
     val=data[k][i]
     agg['equal' if val==y else 'different']+=1
     if val.startswith('EX:'):agg['exceptions']+=1
     if i in useful and val!=y:
      dif.add(k);count['discriminating' if x!=y else 'other']+=1
     notes[k].append(dict(input_index=i,eligibility=status,original=x,overlay=data['BUGBASE'][i],reference=y,observed=val))
    entry=dict(index=i,status=status,reference_exception=y.startswith('EX:'),original_exception=x.startswith('EX:'),candidates=agg)
    if b=='JacksonDatabind-83':
     def classify(v):
      if v.startswith('EX:'):return 'exception'
      fields=v.split('/')
      if len(fields)!=3 or not fields[1].isdigit():return 'unparsed'
      role='null' if fields[0]=='V:null' else 'replacement' if fields[0]=='V:21436587-1234-4321-9999-0123456789ab' else 'other'
      return role+'_'+fields[1]+'_'+('target_ok' if fields[2]=='true' else 'target_changed')
     entry['descriptive_calls']=dict(original=classify(x),reference=classify(y),candidates=Counter(classify(data[k][i]) for k in ready),
        same_value=sum(data[k][i].split('/')[0]==y.split('/')[0] for k in ready))
    items.append(entry)
   details[b]=items
   if split:covered.update(ready)
   flagged.update(dif)
   c.update(useful=useful,discriminating=split,excluded=excl,pairs=len(useful)*len(ready),
      differences=count,covered=len(ready) if split else 0,leads=len(dif))
  assert c==raw['outcomes'][b]
 assert covered<=missing-interior and flagged<=missing-interior
 for role,pack in packets.items():
  path=P/('focused-observations-'+role+'.json')
  save(path,[dict(case=t['case'],observations=notes.get(t['case'],[])) for t in pack])
  assert [x['case'] for x in read(path)]==[x['case'] for x in pack]
 assert idx(read(P/'focused-observations-A.json'))==idx(read(P/'focused-observations-B.json'))
 save(P/'focused-digests.json',dict(jobs=dig,packets={k:sha(P/('focused-observations-'+k+'.json')) for k in 'AB'}))
 out=dict(program=sha(D/'focused_check.py'),parents={f:sha(D/f) for f in ('focused-seal.json','focused-result.json','jd58-isolated-check.json')},
   assignments=219,changes=209,defects=2,candidates=4,planned=s['planned'],observations=observed,
   prior_public=181,extra_public=len(covered),public_after=209-len(missing-covered),mechanism_only=len(interior),
   missing_public=len(missing-covered),missing_either=len(missing-covered-interior),
   prior_leads=len(leads),overlap=len(leads&flagged),new_leads=len(flagged-leads),unique_leads=len(leads|flagged),
   new_labels=0,by_input=details)
 save(D/'focused-check.json',out)
 print('verified',observed,len(covered),len(flagged-leads),sha(D/'focused-check.json'))
if __name__=='__main__':main()
