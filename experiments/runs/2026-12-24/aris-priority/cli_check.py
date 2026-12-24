"""Separate parser of the 182 isolated JVM observations and their parent records."""
from postcheck import D,R,read,sha,enforce,guard,save
from collections import Counter,defaultdict
import base64,re,hashlib,json,fcntl
P=D/'private-review'
def decode(x):
 if x.startswith('EX:'):
  assert re.fullmatch(r'EX:[\w.$]+Exception',x)
  return ('exception',x[3:])
 raw=base64.b64decode(x,validate=True).decode('utf-8')
 assert raw[:2]=='V:'
 return ('value',raw[2:])
def extract(row):
 if 'rc' not in row:
  assert row=={'kind':'timeout'}
  return ('timeout',None)
 log=row['stdout']+'\n'+row['stderr']
 if 'java.lang.OutOfMemoryError' in log:return ('memory',None)
 if row['rc']!=0:return ('exit',None)
 lines=[v for v in row['stdout'].splitlines() if v.startswith('OBS=')]
 if len(lines)!=1 or lines[0].count('|')!=1 or not lines[0].endswith('|'):return ('invalid',None)
 return decode(lines[0][4:-1])
def main():
 enforce();guard()
 handles=[(P/'cli-isolated.lock').open(),(P/'cli-check.lock').open('a')]
 for f in handles:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 seal=sha(D/'cli-seal.json');s=read(D/'cli-seal.json')
 assert seal=='962507767981857ac76a0358b8fa1b0ea1f328f9d8482a25e4a8ce8046c9d368'
 assert all(sha(D/k)==v for k,v in s['inputs'].items()) and s['trial']==sha(R/'trial2.py')
 assert len(set(s['input_sha']))==13 and (s['cases'],s['iterations'],s['planned'])==(4,2,182)
 old=read(D/'boundary-check.json');previous=read(P/'boundary/Cli-8.json')
 digests=read(P/'boundary-observation-digests.json')
 assert sha(P/'boundary/Cli-8.json')==digests['jobs']['Cli-8']
 assert previous['probe'][1]==['!error']*2 and len(previous['errors'])==2 and not previous['valid_probe']
 assert previous['probe'][0][0]==previous['probe'][0][1]
 native=list(map(decode,previous['probe'][0][0].split('|')[:-1]));assert len(native)==13
 keys=set(previous['roster']);assert len(keys)==4
 byid=lambda x:{v['case']:v for v in x}
 packets={k:read(P/('packet-'+k+'.json')) for k in 'AB'}
 earlier=set(read(P/'blind-summary.json')['flags'])
 for k in 'AB':
  f=P/('boundary-observations-'+k+'.json')
  assert sha(f)==digests['packets'][k]
  for row in read(f):
   assert not (row['case'] in keys and row['observations'])
   if any(v['reference']!=v['observed'] for v in row['observations']):earlier.add(row['case'])
  assert keys=={v['case'] for v in packets[k] if v['defect']=='Cli-8' and v['case'] in keys}
 assert len(earlier)==old['unique_leads']==23
 assert byid(packets['A'])==byid(packets['B']) and len(byid(packets['A']))==209
 files=sorted((P/'cli-isolated').glob('*.json'),key=lambda t:t.stat().st_mtime_ns)
 assert [v.stem for v in files]==['%02d'%i for i in range(1,14)]
 counts=defaultdict(Counter);all_calls=Counter();failure=[];eligible=[];diff=set();states={}
 notes=defaultdict(list);invalid=Counter();mismatch=Counter();fingerprints={}
 for j,f in enumerate(files,1):
  rec=read(f);assert rec['index']==j and rec['seal']==seal
  fingerprints[f.name]=sha(f)
  rows=rec['records'];assert set(rows)==keys|{'native','rebuilt','reference'}
  replies={}
  for name,pair in rows.items():
   assert len(pair)==2
   a,b=map(extract,pair)
   for val,row in zip([a,b],pair):
    assert val[0]==row['kind']
    if val[0] in ('value','exception'):assert decode(row['answer'])==val
    all_calls[val[0]]+=1
    counts['candidate' if name in keys else name][val[0]]+=1
   assert a==b
   replies[name]=a
  assert replies['native']==replies['rebuilt']==native[j-1]
  ref=replies['reference'];orig=replies['native']
  assert orig[0] in ('value','exception')
  if ref[0]!='value':
   failure.append(j);states[j]=ref[0];continue
  if ref==orig:states[j]='unchanged';continue
  eligible.append(j);states[j]='distinguishing'
  for k in keys:
   seen=replies[k]
   if seen[0] not in ('value','exception'):invalid[k]+=1;continue
   notes[k].append(dict(input_index=j,original=orig,overlay=replies['rebuilt'],reference=ref,observed=seen))
   if seen!=ref:mismatch[k]+=1
 covered={k for k in keys if eligible and not invalid[k] and len(notes[k])==len(eligible)}
 diff={k for k in covered if mismatch[k]}
 raw=read(D/'cli-result.json')
 assert raw==dict(seal=seal,observations=dict(all_calls),no_normal_reference=failure,eligible_inputs=eligible,
   cases=len(keys),covered=len(covered),contrasts=len(diff),new_labels=0)
 assert sum(all_calls.values())==182 and sum(counts['candidate'].values())==104
 for k,pack in packets.items():
  f=P/('cli-observations-'+k+'.json')
  save(f,[dict(case=t['case'],observations=notes.get(t['case'],[])) for t in pack])
  assert [z['case'] for z in read(f)]==[t['case'] for t in pack]
 assert byid(read(P/'cli-observations-A.json'))==byid(read(P/'cli-observations-B.json'))
 save(P/'cli-observation-digests.json',dict(jobs=fingerprints,
      packets={k:sha(P/('cli-observations-'+k+'.json')) for k in packets}))
 out=dict(checker=sha(D/'cli_check.py'),inputs={f:sha(D/f) for f in ('cli-seal.json','cli-result.json','boundary-check.json')},
  calls=sum(all_calls.values()),counts=counts,states=states,stable_pairs=91,native_prior_matches=len(native),
  assignments=old['assignments'],unique=old['unique'],covered=len(covered),pairs=len(covered)*len(eligible),
  weak_after=old['weak_after']-len(covered),ever_covered=old['ever_covered']+len(covered),
  contrasts=len(diff),new_leads=len(diff-earlier),unique_leads=len(diff|earlier),new_labels=0)
 save(D/'cli-check.json',out)
 print('checked',out['calls'],out['covered'],out['new_leads'],out['weak_after'],sha(D/'cli-check.json'))
if __name__=='__main__':main()
