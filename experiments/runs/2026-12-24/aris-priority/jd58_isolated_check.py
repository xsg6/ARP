"""Reconcile the full fresh-JVM series with the registered schedule and previous blind notes."""
from postcheck import D,R,read,sha,save,guard,enforce
from collections import Counter,defaultdict
import base64,re,fcntl
P=D/'private-review'
def decode(row):
 if 'rc' not in row:
  assert row['status']=='timeout'
  return 'timeout',None
 if row['rc']:return 'exit',None
 lines=[x for x in row['stdout'].splitlines() if x.startswith('OBS=')]
 if len(lines)!=1:return 'invalid',None
 m=re.fullmatch(r'OBS=([A-Za-z0-9+/=]+),(plain|none|multiple|[01][01])',lines[0])
 if m is None:return 'invalid',None
 value=base64.b64decode(m[1],validate=True).decode('utf8')
 if not value.startswith(('OK:','EX:')) or (row['mode']=='plain')!=(m[2]=='plain'):return 'invalid',None
 assert row['value']==value and row['trace']==m[2]
 return 'observed',(value,m[2])
def main():
 enforce();guard()
 locks=[(P/'jd58-isolated.lock').open(),(P/'jd58-check.lock').open('a')]
 for f in locks:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 pin=sha(D/'jd58-isolated-seal.json')
 assert pin=='e8bbd9d4126a4f7ee3181dab910b7228a37b17f7451039b56fa50cd1fffbe239'
 s=read(D/'jd58-isolated-seal.json')
 assert all(sha(D/k)==v for k,v in s['parents'].items())
 mode=['plain','observed']*2
 assert s['modes']==mode and s['planned']==1176
 before=read(D/'jackson58-verified.json')
 digests=read(P/'jackson58-observation-digests.json')
 assert sha(P/'jackson58.json')==digests['job']
 keys=read(P/'jackson58.json')['roster'];assert len(set(keys))==len(keys)==18 and keys==sorted(keys)
 versions=['native','rebuilt','reference']+keys;seq=range(1,15)
 packs={k:read(P/('packet-'+k+'.json')) for k in 'AB'}
 index=lambda xs:{x['case']:x for x in xs}
 assert index(packs['A'])==index(packs['B']) and len(index(packs['A']))==209
 assert set(keys)=={t['case'] for t in packs['A'] if t['defect']=='JacksonDatabind-58'}
 prior={}
 for k in 'AB':
  f=P/('jackson58-observations-'+k+'.json')
  assert sha(f)==digests['packets'][k]
  prior[k]=read(f)
  assert [t['case'] for t in prior[k]]==[t['case'] for t in packs[k]]
 assert index(prior['A'])==index(prior['B'])
 old={k:{t['input_index']:t for t in index(prior['A'])[k]['observations']} for k in keys}
 prior_use=read(D/'jackson58-result.json')['public']
 prior_diff={k for k in keys if any(old[k][i]['reference'][0]!=old[k][i]['observed'][0] for i in prior_use)}
 assert len(prior_diff)==before['new_leads']==4
 assert set(keys).isdisjoint(read(P/'blind-summary.json')['flags'])
 for prefix in ['additional','boundary-observations','cli-observations']:
  assert all(not x['observations'] for x in read(P/(prefix+'-A.json')) if x['case'] in keys)
 fs=sorted((P/'jd58-isolated').glob('*.json'),key=lambda x:x.stat().st_mtime_ns)
 assert len(fs)==294
 data=defaultdict(dict);counts=Counter();hashes={};unstable=0
 for j,f in enumerate(fs):
  name=versions[j//14];i=j%14+1
  assert f.name=='%03d.json'%(j+1)
  obs=read(f);hashes[f.name]=sha(f)
  assert (obs['seal'],obs['index'],obs['version'],obs['input'])==(pin,j+1,name,i)
  assert [v['mode'] for v in obs['rows']]==mode
  v=[]
  for t in obs['rows']:
   status,x=decode(t);assert status==t['status']
   counts[status]+=1;v.append(x)
  if None in v:continue
  if v[:2]!=v[2:]:unstable+=1;continue
  data[name][i]=(v[0][0],v[1][0],v[1][1])
 assert sum(counts.values())==1176
 ready={k for k in keys if len(data[k])==14}
 result=read(D/'jd58-isolated-result.json')
 a,b,r=[data[k] for k in versions[:3]]
 stable=bool(a==b and len(a)==len(r)==14)
 out=dict(seal=pin,statuses=counts,stable_candidates=len(ready),new_labels=0,stable_controls=stable,
          cases=18,combinations=294)
 detail=[];external=set();different=set();eligible=set();contrasts=set()
 mechanism=set();observed_change=set();hit=set();n=Counter();per=defaultdict(list);info=Counter()
 if stable:
  for i in seq:
   original,reference=a[i],r[i]
   neutral=original[0]==original[1] and reference[0]==reference[1]
   if neutral and reference[0].startswith('OK:'):
    external.add(i)
    if original[0]!=reference[0]:different.add(i)
    elif i<9 and re.fullmatch('[01]{2}',original[2]) and re.fullmatch('[01]{2}',reference[2]):
     if original[2][0]==reference[2][0] and original[2][1]!=reference[2][1]:eligible.add(i)
   prev=old[keys[0]][i]
   assert all(old[k][i]['original']==prev['original'] and old[k][i]['reference']==prev['reference'] for k in keys)
   tally=Counter()
   if original[2]!=prev['original'][2]:info['original_flag_changes']+=1
   if reference[2]!=prev['reference'][2]:info['reference_flag_changes']+=1
   if original[0]!=prev['original'][0] or reference[0]!=prev['reference'][0]:info['control_return_changes']+=1
   for k in ready:
    z=data[k][i]
    per[k].append(dict(input_index=i,original=original,rebuilt=b[i],reference=reference,observed=z))
    if z[0]!=old[k][i]['observed'][0]:tally['changed_return']+=1
    if z[0]!=z[1]:tally['mode_change']+=1;observed_change.add(k);continue
    tally['normal' if z[0].startswith('OK:') else 'exception']+=1
    if i in external and z[0]!=reference[0]:
     tally['different']+=1;contrasts.add(k);n['delta_pairs']+=1
    if i in eligible:
     kind='missing' if z[2] in ('none','multiple') else 'reference' if z[2]==reference[2] else 'original' if z[2]==original[2] else 'other'
     tally['flag_'+kind]+=1
   detail.append(dict(index=i,original=original[2],reference=reference[2],prior_original=prev['original'][2],
     prior_reference=prev['reference'][2],public_match=original[0]==reference[0],
     reference_normal=reference[0].startswith('OK:'),counts=tally))
  for k in ready:
   usable={i for i in seq if data[k][i][0]==data[k][i][1]}
   if different and different<=usable:hit.add(k)
   if not eligible or not eligible<=usable or any(data[k][i][2] in ('none','multiple') for i in eligible):
    n['uncovered']+=1;continue
   mechanism.add(k)
   sig=lambda row:tuple(row[i][2] for i in sorted(eligible))
   n['reference' if sig(data[k])==sig(r) else 'original' if sig(data[k])==sig(a) else 'other']+=1
  for label,size in [('unavailable',18-len(ready)),('mode_changes',len(observed_change)),('leads',len(contrasts)),('api_coverage',len(hit))]:
   if size:n[label]=size
  out.update(public=sorted(external),split=sorted(different),mechanism=sorted(eligible),counts=dict(n))
 assert result==out
 for k in 'AB':
  dest=P/('jd58-isolated-observations-'+k+'.json')
  save(dest,[dict(case=x['case'],observations=per[x['case']]) for x in packs[k]])
  assert [x['case'] for x in read(dest)]==[x['case'] for x in packs[k]]
 assert index(read(P/'jd58-isolated-observations-A.json'))==index(read(P/'jd58-isolated-observations-B.json'))
 save(P/'jd58-isolated-digests.json',dict(jobs=hashes,packets={k:sha(P/('jd58-isolated-observations-'+k+'.json')) for k in 'AB'}))
 report=dict(program=sha(D/'jd58_isolated_check.py'),parents={f:sha(D/f) for f in ['jd58-isolated-seal.json',
   'jd58-isolated-result.json','jackson58-verified.json']},full=209,defects=1,cases=18,attempts=sum(counts.values()),
   unstable_combinations=unstable,stable_candidates=len(ready),stable_controls=stable,all_inputs=detail,
   control_changes=info,prior_leads=len(prior_diff),overlap=len(contrasts&prior_diff),new_leads=len(contrasts-prior_diff),
   union_leads=before['unique_leads']+len(contrasts-prior_diff),mechanism_coverage=len(mechanism),
   api_coverage=len(hit),missing_public_after=before['missing_public_after']-len(hit),
   missing_either=before['missing_public_after']-len(hit|mechanism),new_labels=0)
 save(D/'jd58-isolated-check.json',report)
 print('verified',stable,len(ready),n,sha(D/'jd58-isolated-check.json'))
if __name__=='__main__':main()
