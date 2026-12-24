"""Second-stage triage of previously flagged pairs. No new threshold search."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,hashlib,io,json,re,zipfile,itertools
from eligibility import save
D=Path(__file__).resolve().parent
sha=lambda file:hashlib.sha256((D/file).read_bytes()).hexdigest()
read=lambda file:json.loads((D/file).read_bytes())
def parse(diff):
 out=[]
 for seg in re.split(r'(?m)^diff --git ',diff)[1:]:
  name=re.search(r'(?m)^\+\+\+ b/([^\r\n]+)$',seg)
  if not name:name=re.search(r'(?m)^--- a/([^\r\n]+)$',seg)
  assert name
  blob=re.search(r'(?m)^index ([a-f0-9]{7})\.\.([a-f0-9]{7})',seg)
  assert blob
  h=re.split(r'(?m)^@@ ',seg)[1:]
  for chunk in h:
   hdr,body=chunk.split('\n',1)
   m=re.match(r'-(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',hdr)
   assert m
   start=[int(m[1]),int(m[3])]
   sizes=[int(m[2] or 1),int(m[4] or 1)]
   lines=[[],[]];coords=[set(),set()];edits=[]
   for line in body.splitlines():
    if not line or line.startswith('\\ No newline'):continue
    assert line[0] in '+- '
    if line[0]!=' ':edits.append(line)
    for side,sign in enumerate('-+'):
     if line[0] not in (sign,' '):continue
     if line[0]==sign:coords[side].add(start[side]+len(lines[side]))
     lines[side].append(line[1:])
   assert list(map(len,lines))==sizes and edits
   windows=[]
   for code in lines:
    t=re.findall(r'\w+|[^\w\s]','\n'.join(code))
    windows.append({tuple(t[k:k+5]) for k in range(len(t)-4)})
   out.append(dict(file=name[1],blob=blob.groups(),coords=coords,edit=tuple(edits),blocks=windows))
 assert len(out)==len(re.findall('(?m)^@@ ',diff))
 return out
def inspect(a,b):
 common=False;matched=False;same_location=False;exact_edit=False;equal_text=False
 changed_overlap=False;continuous=False;same_input=False;same_edit_at_path=False
 first=defaultdict(set);second=defaultdict(set)
 for p,q in itertools.product(a,b):
  same=p['file']==q['file'];common|=same
  exact_edit|=p['edit']==q['edit']
  same_edit_at_path|=same and p['edit']==q['edit']
  if same:
   continuous|=p['blob'][1]==q['blob'][0] and p['blob'][1]!='0000000'
   same_input|=p['blob'][0]==q['blob'][0] and p['blob'][0]!='0000000'
   for older,newer in [(0,0),(1,0),(1,1)]:
    changed_overlap|=bool(p['coords'][older]&q['coords'][newer])
  for x,y in itertools.product(p['blocks'],q['blocks']):
   if min(len(x),len(y))<20 or 5*len(x&y)<4*len(x|y):continue
   equal_text|=x==y
   matched=True
   if same:same_location=True
 assert matched
 for h in a:first[h['file']].add(h['edit'])
 for h in b:second[h['file']].add(h['edit'])
 return dict(shared_path=common,similar_window_same_path=same_location,
   any_intersecting_changed_line_number=changed_overlap,
   any_old_blob_prefix_equal=same_input,any_new_to_old_blob_prefix_equal=continuous,
   common_edit_hunk=exact_edit,common_edit_same_path=same_edit_at_path,
   equal_window_set=equal_text,equal_all_path_edit_sets=first==second)
def main():
 rows={i:t for i,t in enumerate(csv.DictReader((D/'gitbug.csv').open(encoding='utf8')),1)}
 assert len(rows)==199 and sha('gitbug.csv')==read('gitbug.json')['roster_sha256']
 assert sha('gitbug.local')==read('gitbug.json')['sha256']
 assert sha('near-report.json')==read('near-recheck.json')['input']
 edges=list(csv.DictReader((D/'pair-revisions.csv').open(encoding='utf8')))
 keys=[(int(x['earlier']),int(x['later'])) for x in edges]
 undirected=sorted(tuple(sorted(x)) for x in keys)
 assert len(undirected)==len(set(undirected))==49
 assert hashlib.sha256((json.dumps(undirected)+'\n').encode()).hexdigest()=='bfd89e5c9424b15d33391a35a08af0b0d9bc5f087136f28f49d96ecf5fc286b0'
 indices={rows[k]['fix_id']:k for pair in keys for k in pair}
 meta={};hunks={}
 with zipfile.ZipFile(D/'gitbug.local') as z:
  for f in z.namelist():
   if '/data/bugs/' not in f or not f.endswith('.json'):continue
   for line in z.read(f).splitlines():
    if not line.strip():continue
    t=json.loads(line);code=t['commit_hash']
    if code not in indices:continue
    i=indices[code];assert t['repository']==rows[i]['repository']
    meta[i]=(t['commit_timestamp'],t['previous_commit_hash'])
    hunks[i]=parse(t['bug_patch'])
 assert len(meta)==26
 stats=Counter();groups=Counter();out=[];layers=defaultdict(Counter)
 for entry,(i,k) in zip(edges,keys):
  assert rows[i]['repository']==rows[k]['repository'] and rows[i]['stratum']==rows[k]['stratum']
  assert (meta[i][0],i)<(meta[k][0],k) and meta[i][1]!=meta[k][1]
  assert rows[i]['fix_id']!=meta[k][1] and rows[k]['fix_id']!=meta[i][1]
  assert int(entry['base_ok']) and int(entry['ahead'])>0
  status=entry['status'];assert status in ('ahead','diverged')
  assert bool(int(entry['merge_is_earlier']))==(status=='ahead')==(int(entry['behind'])==0)
  facts=inspect(hunks[i],hunks[k]);stats.update(facts)
  place='separate_files' if not facts['shared_path'] else 'same_path_similar' if facts['similar_window_same_path'] else 'similar_elsewhere'
  groups[(status,place)]+=1
  part=rows[i]['stratum'];layers[part][place]+=1
  out.append(dict(earlier=i,later=k,layer=part,ancestry=status,location=place,**{j:int(v) for j,v in facts.items()}))
 prev=read('near-recheck.json')['within']
 assert stats['common_edit_hunk']==prev['common_exact_edit_hunk_pairs']
 assert stats['equal_window_set']==prev['identical_window_sets']
 buf=io.StringIO(newline='');w=csv.DictWriter(buf,fieldnames=list(out[0]),lineterminator='\n')
 w.writeheader();w.writerows(out);save(D/'pair-paths.csv',buf.getvalue().encode())
 results=dict(inputs={k:sha(k) for k in ['gitbug.csv','near-recheck.json','pair-revisions.csv','pair_locations.py']},
  ledger=sha('pair-paths.csv'),counts=stats,pairs=len(keys),commits=len(meta),strata=layers,
  groups={k+'/'+p:n for (k,p),n in groups.items()},dropped=0,confirmed_duplicate_bugs=0)
 save(D/'pair-summary.json',(json.dumps(results,sort_keys=True,indent=2)+'\n').encode())
 print(stats,groups,dict(layers))
if __name__=='__main__':main()
