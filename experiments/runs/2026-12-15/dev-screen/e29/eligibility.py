"""Metadata-only gate. Never opens candidate bodies, logs or independent results."""
from pathlib import Path
from collections import Counter
import sys,json,hashlib
if not __debug__:raise ValueError('assertions required')
D=Path(__file__).resolve().parent
rd=lambda p:json.loads(p.read_bytes())
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
lock=rd(D/'lock.json')
names=set(lock['targets']);fields=lock['fields']
assert len(names)==len(lock['targets'])==70 and {k.split('-')[0] for k in names}=={'Codec','Csv','Gson','JacksonCore'}
assert len(set(fields))==len(fields)==6 and lock['budgets']==[10,20,50]
for name,h in lock['inputs'].items():
 p=D.parent/name
 assert p.resolve().is_relative_to(D.parent.resolve()) and digest(p)==h
for g in ('qwen','deepseek'):assert set(rd(D.parent/'e1'/(g+'_frozen.json')))==names
def gate(src):
 assert set(src)=={'id','profile','name','ref','evidence','pairs'}
 assert all(isinstance(src[k],str) and src[k].strip() for k in ('id','name','ref'))
 assert src['profile'] in lock['profiles']
 if src['profile']=='public':assert src['ref'].startswith('https://')
 e=src['evidence'];assert set(e)==set(fields)
 for k,v in e.items():
  assert isinstance(v,list) and len(v)==2 and v[0] in ('yes','no','unknown') and isinstance(v[1],str) and len(v[1].strip())>=5
 miss=[k for k in fields if e[k][0]!='yes']
 pairs=src['pairs'];assert isinstance(pairs,list)
 if not miss:assert pairs
 if pairs:
  assert not miss and len({tuple(t) for t in pairs})==len(pairs)
  for bug,k in pairs:assert bug in names and type(k) is int and k in lock['budgets']
 return dict(id=src['id'],unverified=miss,pairs=pairs)
def evaluate(items):
 assert items and len({s['id'] for s in items})==len(items)
 assert set(r['profile'] for r in items)==set(lock['profiles'])
 checked=list(map(gate,items));n=sum(len(z['pairs']) for z in checked)
 return dict(run=lock['run'],sources=len(items),screen=checked,target_count=len(names),source_pair_entries_pending=n,
   verified_pairs=0 if not n else None,
   pending_match_check=bool(n),status='manual_check_required' if n else 'evidence_gap',
   missing_or_ineligible={k:sum(k in z['unverified'] for z in checked) for k in fields},outcome_estimate=None)
def smoke():
 import copy
 example=dict(id='demo',name='synthetic',profile='internal',ref='synthetic',evidence={k:['yes','synthetic'] for k in fields},pairs=[[sorted(names)[0],10]])
 assert gate(example)['pairs']
 assert evaluate([example,dict(example,id='web',profile='public',ref='https://example.org/')])['verified_pairs'] is None
 for k in fields:
  for state in ('no','unknown'):
   s=copy.deepcopy(example);s['evidence'][k][0]=state;s['pairs']=[]
   assert gate(s)['unverified']==[k]
 for bad in [[],[['x-1',10]],[[sorted(names)[0],100]],example['pairs']*2]:
  try:gate(dict(example,pairs=bad))
  except AssertionError:pass
  else:raise ValueError('invalid pair accepted')
 print('metadata gate self-check passed')
if __name__=='__main__':
 if sys.argv[1:]==['smoke']:smoke()
 else:
  assert not sys.argv[1:]
  seal=rd(D/'seal.json')
  assert set(seal['inputs'])=={'lock.json','PLAN.md','eligibility.py'}
  assert all(digest(D/k)==v for k,v in seal['inputs'].items())
  p=D/'sources.json';out=evaluate(rd(p));out.update(source_sha256=digest(p),seal_sha256=digest(D/'seal.json'))
  if (D/'screen.json').exists():assert rd(D/'screen.json')==out
  print(json.dumps(out,indent=2,ensure_ascii=False))

