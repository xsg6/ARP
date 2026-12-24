"""Check project IDs and Jaccard overlap without candidate or execution data."""
import csv,json,hashlib,re,sys,io,zipfile,time
from pathlib import Path
from collections import Counter,defaultdict
from eligibility import save as immutable
D=Path(__file__).resolve().parent
digest=lambda data:hashlib.sha256(data).hexdigest()
def windows(patch):
 groups=[]
 for h in re.split(r'(?m)^@@ [^\n]*\n',patch)[1:]:
  old=[];new=[]
  for line in h.splitlines():
   if line.startswith(('diff ','Index: ','--- ','+++ ')):break
   if not line or line[0] not in '+- ':continue
   if line[0]!='+':old.append(line[1:])
   if line[0]!='-':new.append(line[1:])
  groups.extend([old,new])
 out=[]
 for code in groups:
  ts=re.findall(r'\w+|[^\w\s]','\n'.join(code))
  keys={digest('\0'.join(ts[i:i+5]).encode('utf8','surrogateescape'))[:32] for i in range(len(ts)-4)}
  if len(keys)>=20:out.append(sorted(keys))
 return out,len(groups)
def save(dst,obj):
 data=(json.dumps(obj,sort_keys=True,separators=(',',':'))+'\n').encode()
 immutable(D/dst,data)
 return digest(data)
def prepare():
 z=(D/'gitbug.local').read_bytes()
 assert digest(z)==json.loads((D/'gitbug.json').read_bytes())['sha256']
 clip=zipfile.ZipFile(io.BytesIO(z));data={}
 for f in clip.namelist():
  if '/data/bugs/' not in f or not f.endswith('.json'):continue
  for line in clip.read(f).splitlines():
   if not line.strip():continue
   v=json.loads(line);ident=v['commit_hash'];assert ident not in data
   data[ident]=windows(v['bug_patch'])
 assert len(data)==199
 print('fingerprints',save('nearness.local',data),(D/'nearness.local').stat().st_size)
def find_similar(source,incoming,exclude=False):
 index=defaultdict(list);lengths={}
 for name,(blocks,_) in source.items():
  for i,block in enumerate(blocks):
   lengths[name,i]=len(block)
   for unit in block:index[unit].append((name,i))
 hits=set()
 for key,(blocks,_) in incoming.items():
  for block in blocks:
   counts=Counter(item for token in block for item in index.get(token,()))
   for pair,cap in counts.items():
    if exclude and pair[0]==key:continue
    if 5*cap>=4*(len(block)+lengths[pair]-cap):hits.add((key,pair[0]))
 return hits
def checks():
 from postcheck import enforce,guard,read,sha
 enforce();guard()
 inputs={k:sha(D/k) for k in ['ADMISSION.md','gitbug.csv','nearness.local','nearness.py','repository-map.json','identity-summary.json']}
 assert inputs['gitbug.csv']==read(D/'gitbug.json')['roster_sha256']
 assert inputs['repository-map.json']=='3686a72955993371c8ff16405daf107ff48d78dcc10c1c6c6f0545ba56883be7'
 toy={'a':([list(range(20))],1)}
 assert find_similar(toy,{'b':([list(range(25))],1)})=={('b','a')}
 assert not find_similar(toy,{'b':([list(range(26))],1)})
 assert not find_similar(toy,toy,True)
 registry=read(D/'repository-map.json');repos=registry['gitbug']
 org={v['id'] for v in registry['d4j'].values()}
 assert len(org)==17 and len(repos)==55
 rows={r['fix_id']:r for r in csv.DictReader((D/'gitbug.csv').open())}
 new=read(D/'nearness.local')
 assert len(rows)==199 and set(new)==set(rows) and {r['repository'] for r in rows.values()}==set(repos)
 versions=read(D/'private-review/identity-hits.json')['versions']
 assert digest(json.dumps(sorted(versions.items()),separators=(',',':')).encode())==read(D/'identity-summary.json')['d4j_version_digest']
 classic={}
 for key,h in sorted(versions.items()):
  if '-' not in key:continue
  if len(classic)%25==0:
   guard()
   while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>9:time.sleep(60);guard()
  proj,num=key.split('-')
  f=D.parent.parent/'tools/defects4j/framework/projects'/proj/'patches'/(num+'.src.patch')
  raw=f.read_bytes();assert digest(raw)==h
  classic[key]=windows(raw.decode('utf-8','surrogateescape'))
 assert len(classic)==835
 across=find_similar(classic,new);intra=find_similar(new,new,True)
 assert all((y,x) in intra for x,y in intra)
 same={x for x,y in intra if rows[x]['repository']==rows[y]['repository']}
 different={x for x,y in intra if rows[x]['repository']!=rows[y]['repository']}
 hits={x for x,y in across};layers=defaultdict(Counter)
 verified=[d for d in repos.values() if d['status']=='ok']
 for key,entry in rows.items():
  c=layers[entry['stratum']];name=entry['repository'];d=repos[name]
  c['n']+=1
  c['missing_project_metadata']+=d['status']!='ok'
  c['matches_d4j_repo_id']+=d.get('id') in org
  c['fork_of_d4j']+=any((d.get(tag) or {}).get('id') in org for tag in ['source','parent'])
  c['renamed']+=d['status']=='ok' and d['current'].lower()!=name.lower()
  c['windows']+=new[key][1];c['eligible_windows']+=len(new[key][0])
  c['no_long_window']+=not new[key][0];c['hits_with_d4j']+=key in hits
  c['hits_same_repository']+=key in same;c['hits_different_repository']+=key in different
 report=dict(inputs=inputs,d4j_projects=len(org),d4j_defects=len(classic),
  d4j_windows=sum(v[1] for v in classic.values()),d4j_eligible_windows=sum(len(v[0]) for v in classic.values()),
  d4j_without_long_windows=sum(not v[0] for v in classic.values()),gitbug_repositories=len(repos),
  public_metadata=len(verified),distinct_ids=len({d['id'] for d in verified}),explicit_forks=sum(d['fork'] for d in verified),
  d4j_pairs=len(across),within_gitbug_pairs=len(intra)//2,layers=layers,ranked=0,excluded=0)
 save('private-review/nearness-hits.json',dict(pairs=sorted(across),internal=sorted(intra),short=sorted(k for k,v in new.items() if not v[0])))
 print('summary',save('near-report.json',report))
 print(report)
if __name__=='__main__':
 if sys.argv[1:]==['prepare']:prepare()
 elif len(sys.argv)==1:checks()
 else:raise SystemExit('usage: nearness.py [prepare]')
