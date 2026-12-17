from pathlib import Path
import json,hashlib,os,collections
os.nice(15)
x=Path(__file__).resolve().parents[2]/'expanded-validation-20261214'
q=x/'experiment_queue'/'20261214T103102Z'
read=lambda p:json.loads(p.read_bytes())
jobs=read(q/'queue_state.json')['jobs']
blocks=read(x/'blocks.json')
subjects={r['id'] for r in map(json.loads,(x/'subjects.jsonl').read_bytes().splitlines()) if r['phase']=='development'}
assert len(subjects)==78
for g,m in enumerate(['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']):
 c=collections.Counter()
 for i,grp in enumerate(blocks):
  if i>=70 or not grp or not set(grp)<=subjects:continue
  p=x/'pools'/m/'predictions'/(str(i)+'.jsonl')
  assert hashlib.sha256(p.read_bytes()).hexdigest()==jobs[f'predict-{g}-{i}']['sha256']
  rows=list(map(json.loads,p.read_bytes().splitlines()))
  for b in grp:
   d={r['arm']:r for r in rows if r['defect']==b}
   l=d['light']['audit']['scores'];co=d['light_cost']['audit']['scores'];sel=d['gate_cost']['audit']['selected']
   assert set(l)==set(co)
   c['bugs']+=1;c['n']+=len(l);c['zero']+=sum(v==0 for v in l.values());c['allzero']+=bool(l) and max(l.values())==0
   if not sel:continue
   c['triggered']+=1
   lo={j:(.5 if j in sel else 1)*co[j] for j in co}
   hi={j:(1.5 if j in sel else 1)*co[j] for j in co}
   top=d['light_cost']['order'][0]
   c['fixed_top']+=int(lo[top]>max(hi[j] for j in co if j!=top))
   # candidates that cannot beat the lower bound of the best, even with max multiplier
   c['n_called']+=len(sel)
   c['can_defer']+=sum(hi[j]<max(lo.values()) for j in sel)
   c['all_selected_later']+=int(all(hi[j]<max(lo.values()) for j in sel))
 print(m,c)
