"""Confirm the pinned benchmark's redirection and the Git ancestry evidence."""
import hashlib,json,csv,zipfile,re,itertools
from collections import Counter
from pathlib import Path
from eligibility import save
D=Path(__file__).resolve().parent
read=lambda f:json.loads((D/f).read_bytes())
sha=lambda f:hashlib.sha256((D/f).read_bytes()).hexdigest()
table=lambda f:list(csv.DictReader((D/f).read_text(encoding='utf8').splitlines()))
def signed(text):
 edits=Counter();paths=set();p=None;start=False
 for line in text.splitlines():
  if line.startswith('diff --git '):
   paths0=line.split(' ');assert paths0[2][2:]==paths0[3][2:]
   p=paths0[3][2:];paths.add(p);start=False
  elif line.startswith('@@ '):start=True
  elif start and line.startswith(('+','-')):edits[p,line]+=1
 return paths,edits
def main():
 assert sha('gitbug.local')==read('gitbug.json')['sha256']
 assert sha('gitbug.csv')==read('gitbug.json')['roster_sha256']
 roster={x['fix_id']:i for i,x in enumerate(table('gitbug.csv'),1)}
 mirrors={x['original']:x for x in table('mirror-ids.csv')};a=read('ari-revisions.json')
 assert len(mirrors)==len(set(t['id'] for t in mirrors.values()))==55
 assert not ({v['id'] for v in mirrors.values()} & {v['id'] for v in read('repository-map.json')['d4j'].values()})
 seen=set();paths={};changes={};when={};parents=read('pair-parents.json')
 with zipfile.ZipFile(D/'gitbug.local') as z:
  script=z.read(z.namelist()[0]+'gitbug/bug.py')
  assert b'https://github.com/gitbugactions/' in script and b'self.clone_url = re.sub(' in script and b'pygit2.clone_repository(self.clone_url' in script
  for f in z.namelist():
   if not f.endswith('.json') or '/data/bugs/' not in f:continue
   for line in z.read(f).splitlines():
    if not line.strip():continue
    t=json.loads(line);fix=t['commit_hash'];i=roster[fix]
    assert i not in seen;seen.add(i)
    u=mirrors[t['repository']]
    name=re.sub(r'https://github.com/.*/','https://github.com/gitbugactions/',t['clone_url']).removesuffix('.git')
    assert name=='https://github.com/'+u['requested'] and u['requested'].lower()==u['repo'].lower()
    if t['repository']=='retel-io/ari-proxy':
     assert a['mirror']['id']==u['id']==a['fixed']['repo']==a['reach']['repo']
     assert t['previous_commit_hash']==a['fixed']['base'] and fix==a['fixed']['head']==a['reach']['base']
     assert a['fixed']['ahead']==1 and a['reach']['ahead']==30
     for comp in (a['fixed'],a['reach']):
      assert comp['status']=='ahead' and comp['behind']==0 and comp['merge_is_base'] and comp['base_ok']
    if str(i) in parents:
     assert parents[str(i)]['fix']==fix and parents[str(i)]['parents'][0]==t['previous_commit_hash']
     paths[i],changes[i]=signed(t['bug_patch']);when[i]=t['commit_timestamp']
 assert len(seen)==199 and len(paths)==26
 lineages=read('pair-lineage.json')
 assert all(sha(k)==v for k,v in lineages['inputs'].items())
 ev={(v['earlier'],v['merge']):v for v in lineages['branch_evidence']}
 pairs=table('pair-paths.csv');count=Counter()
 for t in pairs:
  i=int(t['earlier']);j=int(t['later']);assert when[i]<=when[j]
  same=bool(paths[i]&paths[j])
  assert int(t['shared_path'])==int(same)
  if not same:count['distinct_paths']+=1
  elif (i,j) not in ev:count['same_path_other']+=1
  else:
   v=ev[i,j];count['second_parent_cases']+=1
   assert v['shared_signed_lines']==sum((changes[i]&changes[j]).values())
   assert v['earlier_signed_lines']==sum(changes[i].values())
   assert not v['whole_change_equal'] and changes[i]!=changes[j]
 assert count==Counter(distinct_paths=37,same_path_other=8,second_parent_cases=4)
 out=dict(verified_inputs={k:sha(k) for k in ['mirror_check.py','ari-revisions.json','mirror-ids.csv','pair-lineage.json','pair-paths.csv']},
  mirror_rewrite_sha=hashlib.sha256(script).hexdigest(),repositories=len(mirrors),resolved_mirror_ids=len(set(v['id'] for v in mirrors.values())),
  matched_routes=len(seen),verified_special_fix_parent=1,raw_ari_origin_404=True,pair_check=count,builds=0,ranked=0,dropped=0)
 save(D/'mirror-check.json',(json.dumps(out,sort_keys=True,indent=2)+'\n').encode())
 print(count,len(mirrors),len(seen))
if __name__=='__main__':main()
