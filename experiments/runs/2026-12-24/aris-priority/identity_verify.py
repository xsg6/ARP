"""Direction-independent recheck with independent hunk parsing. No raw patch export."""
from fingerprints import D,signature,digest,io,json,csv,re,zipfile
from collections import Counter,defaultdict
from pathlib import Path
def fields(data):
 out=[];paths=set()
 for s in data.splitlines():
  if s.startswith(('--- ','+++ ')):
   path=s[4:].split()[0].strip('"').lower()
   if path.endswith('.java'):paths.add(signature('/'.join(path.split('/')[-3:])))
 for h in re.split('(?m)^@@ [^\\n]*\\n',data)[1:]:
  removed=[];added=[]
  for s in h.splitlines():
   if s.startswith(('diff ','--- ','+++ ','Index: ')):break
   if not s.startswith(('-','+')):continue
   value=re.sub(r'\s+','',s[1:])
   if value:(added if s[0]=='+' else removed).append(value)
  if removed or added:
   # Keep sequence inside each side. Sorting both sides makes direction irrelevant.
   out.append(signature(sorted([removed,added])))
 return dict(edit=sorted(out),suffix=sorted(paths))
def prepare():
 data=(D/'gitbug.local').read_bytes()
 assert digest(data)==json.loads((D/'gitbug.json').read_bytes())['sha256']
 z=zipfile.ZipFile(io.BytesIO(data));rows={}
 for f in z.namelist():
  if '/data/bugs/' not in f or not f.endswith('.json'):continue
  for line in z.read(f).splitlines():
   if not line.strip():continue
   t=json.loads(line);rows[t['commit_hash']]=fields(t['bug_patch'])
 assert len(rows)==199
 data=(json.dumps(rows,sort_keys=True,separators=(',',':'))+'\n').encode()
 dest=D/'reverse.local'
 if not dest.exists():dest.write_bytes(data)
 assert dest.read_bytes()==data
 print(digest(data))
def verify():
 from postcheck import read,save,sha,enforce,guard
 import time
 enforce();guard()
 raw=read(D/'identity.local');info=read(D/'identity-summary.json');new=read(D/'reverse.local')
 assert set(new)==set(raw) and sha(D/'identity.local')==info['gitbug_digest']
 hits=read(D/'private-review/identity-hits.json')
 versions=hits['versions'];assert signature(sorted(versions.items()))==info['d4j_version_digest']
 index=defaultdict(set);detail={};miss=Counter()
 for k,h in sorted(versions.items()):
  if '-' not in k:continue
  if len(detail)%50==0:
   guard()
   while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>9:time.sleep(60);guard()
  name,num=k.split('-')
  path=D.parent.parent/'tools/defects4j/framework/projects'/name/'patches'/(num+'.src.patch')
  data=path.read_bytes();assert digest(data)==h
  row=fields(data.decode('utf-8',errors='surrogateescape'))
  detail[k]=row
  for field,v in row.items():
   if not v:miss[field]+=1
   for a in v:index[field,a].add(k)
 assert len(detail)==835
 layers=defaultdict(Counter);private={}
 for key,t in new.items():
  c=layers[raw[key]['layer']];c['n']+=1
  matches={u:sorted(set().union(*(index[u,a] for a in t[u]))) for u in t}
  for u,v in matches.items():
   c[u+'_hits']+=bool(v);c[u+'_unavailable']+=not t[u]
  c['suffix_and_edit_same_bug']+=bool(set(matches['suffix'])&set(matches['edit']))
  c['basename_also_suffix']+=bool(set(hits['hits'][key]['names'])&set(matches['suffix']))
  private[key]=matches
 save(D/'private-review/reverse-hits.json',private)
 report=dict(prior=sha(D/'identity-summary.json'),script=sha(D/'identity_verify.py'),input=sha(D/'reverse.local'),
  d4j_defects=len(detail),d4j_unavailable=miss,by_layer=layers)
 save(D/'identity-verify.json',report)
 print(report)
if __name__=='__main__':
 import sys
 if sys.argv[1:]==['prepare']:prepare()
 elif len(sys.argv)==1:verify()
 else:raise SystemExit('usage: identity_verify.py [prepare]')
