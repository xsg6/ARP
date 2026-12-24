"""Create and independently check a redacted, one-row-per-defect Git history record."""
from mirror_commits import inputs,C,D,save,table,read,sha,valid,cached
from collections import Counter
import sys,csv,json,io,zipfile
def export():
 roster,heads=inputs();seen,used=cached(roster,heads)
 pages={};refs=read('mirror-refs.json')
 for f in sorted(C.glob('*.local')):
  p=json.loads(f.read_bytes())
  for k in p['matches']:
   assert any(x['fix_id']==k and x['id']==p['repo_id'] for x in roster.values())
   pages.setdefault(k,p['until'])
 assert len(pages)+len(refs)==199 and len(used)==64
 b=io.StringIO(newline='');w=csv.writer(b,lineterminator='\n')
 w.writerow(['index','repo_id','route','until_utc','first_parent','second_parent'])
 for i,x in roster.items():
  k=x['fix_id']
  if k in pages:
   parents=seen[k];route='default';until=pages[k]
  else:
   parents=refs[str(i)]['commit']['parents'];route='dedicated';until=''
  assert 1<=len(parents)<=2
  w.writerow([i,x['id'],route,until,*parents,*(['']*(2-len(parents)))])
 save(D/'mirror-lineage.csv',b.getvalue().encode())
def verify():
 assert sha('gitbug.local')==read('gitbug.json')['sha256']
 with zipfile.ZipFile(D/'gitbug.local') as z:
  b=z.read(z.namelist()[0]+'gitbug/bug.py')
  assert b'if len(self.non_code_patch) > 0 and len(self.bug_patch) > 0:' in b
  assert b'if len(self.test_patch) > 0:' in b
  meta={}
  for f in z.namelist():
   if '/data/bugs/' not in f or not f.endswith('.json'):continue
   for line in z.read(f).splitlines():
    if not line.strip():continue
    x=json.loads(line);k=x['commit_hash'];assert k not in meta
    meta[k]=(x['repository'],x['previous_commit_hash'],bool(x['bug_patch'] and x['non_code_patch']),bool(x['test_patch']))
 r,h=inputs();refs=read('mirror-refs.json');forks=read('mirror-forks.json')
 raw=table('mirror-lineage.csv');assert len(raw)==len(meta)==199
 ids={x['fix_id']:i for i,x in r.items()};assert set(ids)==set(meta)
 old=read('pair-parents.json');by={};merges={};special=[];matched=0
 for i,t in enumerate(raw,1):
  x=r[i];fix=x['fix_id'];repo,prior,other,test=meta[fix];head=h[x['id']]
  assert int(t['index'])==i and t['repo_id']==x['id'] and repo==x['repository']
  parents=[v for v in (t['first_parent'],t['second_parent']) if v]
  assert parents[0]==prior and all(map(valid,parents)) and fix not in parents
  if len(parents)>1:merges[str(i)]=parents
  if str(i) in old:
   assert old[str(i)]=={'fix':fix,'parents':parents};matched+=1
  c=by.setdefault(x['stratum'],Counter());c.update(['all',t['route'],'parents_'+str(len(parents))])
  c.update(['test' if test else 'no_test','other' if other else 'no_other'])
  if test and other:c['both']+=1
  if t['route']=='default':
   assert t['until_utc'] and x['date']<=t['until_utc'][:10]
  else:
   assert t['route']=='dedicated' and not t['until_utc']
   q=refs[str(i)];v=forks[str(i)];special.append(i)
   assert v['repo_full_name']==head['repo'] and v['base']==fix and v['head']==head['tip']
   assert v['status']=='diverged' and min(v['ahead'],v['behind'])>0 and valid(v['common'])
   assert q['commit']=={'sha':fix,'parents':parents}
   for mode,k in [('fix',fix),('prior',prior)]:
    assert q[mode]==dict(ref='refs/heads/'+k[:8],type='commit',sha=k)
 assert len(old)==matched==26 and set(refs)==set(forks)==set(map(str,special))
 graphs=read('mirror-merge-graph.json');base=read('mirror-merge-bases.json')
 assert set(graphs)==set(base)==set(merges)
 result={}
 for i,parents in merges.items():
  g=graphs[i];c=base[i];assert parents==[c['base'],c['head']]
  assert c['repo_full_name']==h[r[int(i)]['id']]['repo']
  assert all(valid(k) and p and all(map(valid,p)) for k,p in g.items())
  def history(start):
   tree={start}
   while True:
    extended=tree.union(*(g.get(k,[]) for k in tree))
    if tree==extended:return tree
    tree=extended
  a,b=map(history,parents);d=c['common']
  assert d in a&b and a&b==history(d)
  assert (a^b)<=g.keys() and len(a-b)==c['behind'] and len(b-a)==c['ahead']
  assert all(k not in history(p) for k,ps in g.items() for p in ps)
  result[i]=dict(first_only=len(a-b),second_only=len(b-a),first_rows=sorted(ids[k] for k in a-b if k in ids),
          second_rows=sorted(ids[k] for k in b-a if k in ids))
 out=dict(benchmarks=199,repositories=len(h),strata=by,dedicated=special,merges=result,
  checked_previous=matched,unresolved=0,builds=0,independent_confirmed=0,
  inputs={p:sha(p) for p in ['mirror_commits.py','mirror_branches.py','mirror_merge.py','mirror_proof.py',
  'gitbug.csv','gitbug.json','mirror-ids.csv','mirror-heads.csv','mirror-lineage.csv','mirror-forks.json',
  'mirror-refs.json','mirror-merge-bases.json','mirror-merge-graph.json','pair-parents.json','ari-revisions.json']})
 print(json.dumps({k:v for k,v in out.items() if k!='inputs'}))
 save(D/'mirror-verified.json',(json.dumps(out,sort_keys=True,indent=2)+'\n').encode())
if __name__=='__main__':
 if sys.argv[1:]==['export']:export()
 verify()
