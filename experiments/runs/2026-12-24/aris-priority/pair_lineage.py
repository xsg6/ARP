"""Follow-up for matching windows. Match signed lines with multiplicity, per exact path."""
from pair_locations import parse,read,sha,D,save
from collections import Counter
import csv,hashlib,json,zipfile
def edits(patch):
 changes=Counter()
 for h in parse(patch):
  changes.update((h['file'],s) for s in h['edit'])
 return changes
def main():
 parents=read('pair-parents.json')
 summary=read('pair-summary.json')
 assert len(parents)==26 and summary['ledger']==sha('pair-paths.csv')
 assert all(sha(k)==v for k,v in summary['inputs'].items())
 assert sha('gitbug.local')==read('gitbug.json')['sha256']
 row={i:t for i,t in enumerate(csv.DictReader((D/'gitbug.csv').open()),1)}
 lookup={v['fix']:int(k) for k,v in parents.items()}
 assert all(row[i]['fix_id']==key for key,i in lookup.items())
 ledger=list(csv.DictReader((D/'pair-paths.csv').open()))
 assert {int(t[k]) for t in ledger for k in ['earlier','later']}==set(lookup.values())
 changes={};merges=set();snapshot={}
 with zipfile.ZipFile(D/'gitbug.local') as z:
  for f in z.namelist():
   if '/data/bugs/' not in f or not f.endswith('.json'):continue
   for s in z.read(f).splitlines():
    if not s.strip():continue
    t=json.loads(s);key=t['commit_hash']
    if key not in lookup:continue
    i=lookup[key];ancestors=parents[str(i)]['parents']
    assert 1<=len(ancestors)<=2 and ancestors[0]==t['previous_commit_hash']
    if len(ancestors)==2:merges.add(i)
    changes[i]=edits(t['bug_patch'])
    snapshot[i]={v['file']:v['blob'][1] for v in parse(t['bug_patch'])}
 assert len(changes)==26
 branch={(v['earlier'],v['later']):v for v in read('pair-branch.json')}
 assert len(branch)==4 and set(branch)=={(int(z['earlier']),int(z['later'])) for z in ledger if z['ancestry']=='diverged'}
 out=[];counts=Counter();earliers=set()
 for v in ledger:
  i,j=int(v['earlier']),int(v['later'])
  shared=set(snapshot[i])&set(snapshot[j])
  assert bool(shared)==bool(int(v['shared_path']))
  hit=changes[i]&changes[j]
  assert sum(hit.values())<=sum(changes[i].values())
  if not shared:
   counts['disjoint_paths']+=1
   assert not hit
  elif (i,j) not in branch:counts['same_path_first_parent_lineage']+=1
  else:
   b=branch[i,j]
   assert j in merges and i not in merges
   assert b['status']==b['other_parent_status']=='ahead'
   assert b['behind']==b['other_parent_behind']==0 and b['merge_is_earlier'] and b['other_parent_merge_is_earlier']
   assert b['other_parent_ahead']>0 and b['ahead']>0
   counts['overlap_with_second_parent_history']+=1;earliers.add(i)
   entry=dict(earlier=i,merge=j,same_paths=len(shared),earlier_signed_lines=sum(changes[i].values()),
      shared_signed_lines=sum(hit.values()),overlap_hunk=bool(int(v['common_edit_same_path'])),
      whole_change_equal=changes[i]==changes[j])
   assert hit
   out.append(entry)
  counts['same_path_signed_lines_equal']+=changes[i]==changes[j]
 assert sum(counts[k] for k in ['disjoint_paths','same_path_first_parent_lineage','overlap_with_second_parent_history'])==len(ledger)
 result=dict(inputs={f:sha(f) for f in ['pair-parents.json','pair-branch.json','pair-summary.json','pair_lineage.py']},
  cases=len(changes),merges=sorted(merges),counts=counts,branch_evidence=out,
  policy='Review required. No automatic deletion, merging, correctness decision or new independent unit.',
  dropped=0,independent_samples_added=0)
 save(D/'pair-lineage.json',(json.dumps(result,sort_keys=True,indent=2)+'\n').encode())
 print(counts,sorted(merges),out)
if __name__=='__main__':main()
