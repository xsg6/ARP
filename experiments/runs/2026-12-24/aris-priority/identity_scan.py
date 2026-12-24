"""Compare all active D4J reference patches with GitBug-Java identity digests.
Read reference metadata only. No outcomes, ranking, prompts or candidate material.
"""
from fingerprints import D,record,digest,signature,json,csv,io,re
from postcheck import enforce,guard,read,save,sha
from collections import Counter,defaultdict
from pathlib import Path
import time
def main():
 enforce();guard()
 source=D/'identity.local'
 assert sha(source)=='42ea6ffd7421cbb952c459458412fd6c25d1288ee09686fd1c4222da31c78fe5'
 fresh=read(source);assert len(fresh)==199
 root=D.parent.parent/'tools/defects4j/framework/projects'
 allids={};versions={};revs=set();missing=Counter();links=defaultdict(set)
 for meta in sorted(root.glob('*/active-bugs.csv')):
  guard()
  while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>9:time.sleep(60);guard()
  name=meta.parent.name
  versions[name]=sha(meta)
  for row in csv.DictReader(io.StringIO(meta.read_text(encoding='utf-8'))):
   bug=row['bug.id'];key=name+'-'+bug
   assert key not in allids and re.fullmatch('[0-9]+',bug)
   revs.update(row[k] for k in ('revision.id.fixed','revision.id.buggy') if re.fullmatch('[0-9a-f]{40}',row[k]))
   path=meta.parent/'patches'/(bug+'.src.patch')
   data=path.read_bytes();versions[key]=digest(data)
   r=record(data.decode('utf-8',errors='surrogateescape'))
   allids[key]=r
   for k,v in r.items():
    if not v:missing[k]+=1
    for x in v:links[k,x].add(key)
   for k in ['exact','edits']:
    if r[k]:links[k+'_patch',signature(r[k])].add(key)
 assert len(allids)==835 and len(versions)==852
 # Include sign and sorted list of all hunk hashes for patch-level comparisons.
 counts={};traces={};internal=Counter(signature(r['exact']) for r in fresh.values() if r['exact'])
 for layer in ['pending_screen','shared_project']:
  rows={k:r for k,r in fresh.items() if r['layer']==layer}
  count=Counter()
  for k,v in rows.items():
   hits={}
   for field in ('names','exact','edits','windows'):
    hits[field]=sorted(set().union(*(links[field,x] for x in v[field])))
    count[field+'_hits']+=bool(hits[field]);count[field+'_unavailable']+=not v[field]
   for field in ('exact','edits'):
    value=v[field];tag=field+'_patch'
    hits[tag]=sorted(links[tag,signature(value)]) if value else []
    count[tag+'_hits']+=bool(hits[tag])
   count['revision_hits']+=bool({k,v['base']}&revs)
   count['repeated_exact_in_gitbug']+=internal[signature(v['exact'])]>1
   count['edit_and_filename_hits_same_bug']+=bool(set(hits['names'])&set(hits['edits']))
   traces[k]=hits
  counts[layer]=dict(n=len(rows),**count)
 assert sum(c['n'] for c in counts.values())==199
 save(D/'private-review/identity-hits.json',dict(versions=versions,hits=traces))
 out=dict(scripts={k:sha(D/k) for k in ['fingerprints.py','identity_scan.py']},
  d4j_version_digest=signature(sorted(versions.items())),gitbug_digest=sha(source),
  d4j_defects=len(allids),d4j_full_git_ids=len(revs),d4j_unavailable=missing,
  gitbug_defects=len(fresh),layers=counts,independent_confirmed=0,
  exclusions=0,comment='Exact source signatures only. Aliases, forks, near-duplicates, build and contamination checks pending.')
 save(D/'identity-summary.json',out);print(out)
if __name__=='__main__':main()
