"""Independent all-pairs check of the within-benchmark screen; descriptive groups only."""
import itertools,json,hashlib,csv,zipfile,re
from collections import Counter,defaultdict
from pathlib import Path
from eligibility import save
D=Path(__file__).resolve().parent
read=lambda k:json.loads((D/k).read_bytes())
sha=lambda k:hashlib.sha256((D/k).read_bytes()).hexdigest()
def main():
 report=read('near-report.json')
 for k,h in report['inputs'].items():assert sha(k)==h
 m=read('identity.local');w=read('nearness.local')
 rows={r['fix_id']:r for r in csv.DictReader((D/'gitbug.csv').open())}
 assert set(rows)==set(m)==set(w)
 sets={k:[set(s) for s in v[0]] for k,v in w.items()}
 assert all(len(block)>=20 for bs in sets.values() for block in bs)
 n=Counter();edges=defaultdict(set)
 for a,b in itertools.combinations(rows,2):
  scores=[len(x&y)/len(x|y) for x in sets[a] for y in sets[b] if min(len(x),len(y))>=.8*max(len(x),len(y))]
  if not scores or max(scores)<.80:continue
  assert rows[a]['repository']==rows[b]['repository']
  n['pairs']+=1;n['identical_window_sets']+=max(scores)==1
  n['shared_basename_pairs']+=bool(set(m[a]['names'])&set(m[b]['names']))
  n['same_base_revision_pairs']+=m[a]['base']==m[b]['base']
  n['common_exact_edit_hunk_pairs']+=bool(set(m[a]['exact'])&set(m[b]['exact']))
  n['adjacent_revision_pairs']+=(m[a]['base']==b or m[b]['base']==a)
  edges[a].add(b);edges[b].add(a)
 assert n['pairs']==report['within_gitbug_pairs']
 todo=set(edges);groups=defaultdict(list)
 while todo:
  seed=todo.pop();group={seed};work=[seed]
  while work:
   node=work.pop()
   for k in edges[node]-group:
    group.add(k);work.append(k);todo.remove(k)
  groups[rows[seed]['stratum']].append(len(group))
 for name,v in report['layers'].items():
  assert sum(groups[name])==v['hits_same_repository']
 data=(D/'gitbug.local').read_bytes();assert hashlib.sha256(data).hexdigest()==read('gitbug.json')['sha256']
 with zipfile.ZipFile(D/'gitbug.local') as z:
  root=z.namelist()[0]
  act=z.read(root+'bin/act')
  versions=sorted({s.decode() for s in re.findall(rb'\bGLIBC_[0-9]+\.[0-9.]+',act)})
  assert act.startswith(b'\x7fELF')
  assert b'python = "^3.12"' in z.read(root+'pyproject.toml')
  env=dict(act_sha256=hashlib.sha256(act).hexdigest(),act_elf_machine=int.from_bytes(act[18:20],'little'),glibc_strings=versions,
    manifest_python='^3.12',readme_recommends='3.11',executed=False)
 info=dict(input=sha('near-report.json'),script=sha('near_recheck.py'),within=n,
  component_sizes={k:sorted(v) for k,v in groups.items()},flagged_projects=len({rows[k]['repository'] for k in edges}),
  benchmark_metadata=env,excluded=0)
 save(D/'near-recheck.json',(json.dumps(info,sort_keys=True,indent=2)+'\n').encode())
 print(info)
if __name__=='__main__':main()
