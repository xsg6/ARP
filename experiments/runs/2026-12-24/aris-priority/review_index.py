"""Connect eight independent-order decks to each original form by case key. Never save a decision."""
from postcheck import D,Q,R,sha,read,save,enforce,guard
from boundary_review import gate
from collections import defaultdict,Counter
from pathlib import Path
import os,fcntl,sys
P=D/'private-review'
B=R/'private'
N=Q/'private'
names=['packet','additional','boundary-observations','cli-observations','jackson58-observations',
       'jd58-isolated-observations','focused-observations','remaining-observations']
def records(xs):
 a={v['case']:v for v in xs}
 assert len(a)==len(xs)==209
 return a
def keys(xs):return [v['case'] for v in xs]
def run():
 enforce();guard();gate()
 assert os.nice(0)>=19
 h=(P/'review-index.lock').open('a');fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
 frozen={}
 def consume(f):
  f=f.resolve()
  assert D.parent in f.parents
  k=str(f.relative_to(D.parent))
  assert frozen.setdefault(k,sha(f))==sha(f)
  return read(f)
 assert sha(D/'remaining-check.json')=='3ab2b8a863e8ef6d982881d74634182dad0e34b3bae46d31482312c703d99860'
 for f,key in [('remaining-check.json','inputs'),('focused-check.json','parents'),('jd58-isolated-check.json','parents'),
    ('jackson58-verified.json','inputs'),('cli-check.json','inputs'),('boundary-check.json','inputs'),('controls-check.json','parents')]:
  doc=consume(D/f)
  for name,hashval in doc[key].items():assert sha(D/name)==hashval
  assert doc['new_labels']==0
 order={};requested={};roles={};composite={};positions={}
 for role in 'AB':
  form=consume(B/('reviewer_'+role+'.json'))
  order[role]=keys(form);assert len(records(form))==209
  first=consume(N/('uncovered-'+role+'.json'))
  later=consume(N/('remaining-'+role+'.json'))
  requested[role]=keys(first+later)
  high=set(keys(first))
  assert len(high)==160 and len(later)==49
  assert requested[role]==sorted(order[role],key=lambda k:k not in high)
  roles[role]={}
  for n in names:
   deck=consume(P/(n+'-'+role+'.json'))
   assert keys(deck)==requested[role]
   roles[role][n]=records(deck)
  positions[role]={k:i for i,k in enumerate(requested[role],1)}
  composite[role]=dict(items=[dict(case=k,defect=roles[role]['packet'][k]['defect'],
      sources=[dict(file=n+'-'+role+'.json',row=positions[role][k],entries=len(roles[role][n][k]['observations'])) for n in names])
       for k in order[role]],visit_rows=[order[role].index(k)+1 for k in requested[role]])
 assert roles['A']==roles['B'] and order['A']!=order['B']
 assert set(requested['A'][:160])==set(requested['B'][:160])
 bank=roles['A']['packet']
 assert len({bank[k]['defect'] for k in high})==40
 total=consume(B/'map.json')
 assert len(total)==219 and {x['case'] for x in total}==set(bank)
 assert all(bank[x['case']]['defect']==x['defect'] for x in total)
 # Verify each initial check and restore every scheduled observation in its historical order.
 raw=consume(P/'blind-summary.json')
 initial=defaultdict(list);initial_flags=set();verified=Counter()
 for name,digest in sorted(raw['marks'].items()):
  f=(D.parent/name).resolve()
  assert (B in f.parents or P in f.parents) and sha(f)==digest
  a=consume(f);verified['initial']+=1
  for k,z in a['checks'].items():
   if z['status']!='tested':continue
   v=dict(run=f.parent.name)
   if 'output' in z:
    assert a['valid_probe']
    v.update(control=a['probe'][0],reference=a['probe'][1],candidate=z['output'])
   vset={i:y for i,y in z.items() if i.startswith('variant_')}
   if vset:v.update(trigger=a.get('trigger'),variants=vset)
   if z['leads']:initial_flags.add(k)
   initial[k].append(v)
 assert initial_flags==set(raw['flags']) and len(initial_flags)==22
 for k,packet in bank.items():
  assert packet==dict(**consume(B/'blind'/(k+'.json')),observations=initial[k])
 # Reconstruct additional observations including the two compatibility retries.
 secondary=defaultdict(list)
 for f in sorted((P/'controls').glob('*.json')):
  a=consume(f);verified['controls']+=1
  assert a['script']==sha(D/'controls.py') and 'aborted' not in a
  if a.get('skip'):
   assert f.stem=='JacksonDatabind-93' and not a['checks'];continue
  if a['errors']:
   a=consume(P/'legacy'/f.name);verified['compatibility']+=1
   assert a['parent']==sha(f) and a['script']==sha(D/'legacy.py') and not a['errors']
  baseline=a['checks']['BUGBASE']
  for i,v in enumerate(a.get('variants',[])):
   tag='variant_'+str(i)
   if v.get('reference')!=['pass','pass']:continue
   z=baseline[tag]
   if z[0]!=z[1] or not z[0].startswith('fail:'):continue
   for k,m in a['checks'].items():
    if k=='BUGBASE':continue
    secondary[k].append(dict(variant=tag,version=v['mutant'],reference=v['reference'],original=z,observed=m[tag]))
 assert verified['controls']==17 and verified['compatibility']==2
 for k,row in roles['A']['additional'].items():assert row['observations']==secondary[k]
 # Pin the six later series to both stored decks and the previously verified raw records.
 for n in names[2:]:
  batch=n.removesuffix('-observations')
  manifest=batch+('-observation-digests.json' if batch in ('boundary','cli','jackson58') else '-digests.json')
  a=consume(P/manifest)
  for r in 'AB':assert sha(P/(n+'-'+r+'.json'))==a['packets'][r]
  if batch=='jackson58':jobs={P/'jackson58.json':a['job']}
  else:
   folder=P/('cli-isolated' if batch=='cli' else batch)
   jobs={folder/(k if k.endswith('.json') else k+'.json'):v for k,v in a['jobs'].items()}
   assert set(jobs)==set(folder.glob('*.json'))
  for f,digest in jobs.items():
   assert sha(f)==digest
   frozen[str(f.relative_to(D.parent))]=digest
   verified[batch]+=1
 assert list(verified[x] for x in ['boundary','cli','jackson58','jd58-isolated','focused','remaining'])==[11,13,1,294,2,4]
 # All role-specific indexes are pointers only. Do not put derived categories, flags or judgments in them.
 types={};leads=set();changes=set(bank)
 for k,x in bank.items():
  stages=[roles['A'][n][k]['observations'] for n in names]
  base,add,boundary,cli,jd,iso,focus,late=stages
  positive=any(v.get('control')!=v.get('reference') or v.get('variants') for v in base)
  if k in initial_flags or any(t['observed']!=t['reference'] for t in add+boundary+cli):leads.add(k)
  if jd or iso:
   assert len(jd)==len(iso)==14 and x['defect']=='JacksonDatabind-58'
   for a in (jd,iso):
    if any(v['input_index'] not in (9,10) and v['observed'][0]!=v['reference'][0] for v in a):leads.add(k)
  for z in focus+late:
   if z['eligibility'] in ('control','split','same_control','different_control','rejection') and z['observed']!=z['reference']:leads.add(k)
  choices=[positive,bool(add),bool(boundary),bool(cli),bool(iso),any(z['eligibility']=='split' for z in focus),
    any(z['eligibility']=='different_control' for z in late),any(z['eligibility']=='rejection' for z in late),x['defect']=='JacksonDatabind-93' and not positive]
  assert sum(choices)==1
  types[k]=('external','external','external','external','mechanism','external','external','rejection','skipped')[choices.index(True)]
 assert Counter(types.values())==dict(external=188,rejection=1,mechanism=18,skipped=2) and len(leads)==29
 count=Counter(v['case'] for v in total)
 defects=lambda ids:{bank[k]['defect'] for k in ids}
 assert len(defects(changes))==57 and len(defects(changes-high))==17
 def overview(group):
  def tally(xs):return dict(assignments=sum(count[k] for k in xs),cases=len(xs),defects=len(defects(xs)))
  def stats(xs):return dict(all=tally(xs),with_lead=tally(xs&leads),without_lead=tally(xs-leads))
  buckets={label:stats({k for k in group if types[k]==label}) for label in ('external','rejection','mechanism','skipped')}
  return dict(total=stats(group),categories=buckets,all_cases_flagged=len(defects(group)-defects(group-leads)),
    at_least_one_external_unflagged=len(defects({k for k in group-leads if types[k]=='external'})))
 info=dict(program=sha(D/'review_index.py'),protocol=sha(D/'REVIEW_INDEX_PLAN.md'),history=verified,
   order={a:sum(x!=y for x,y in zip(order[a],requested[a])) for a in 'AB'},
   coverage={k:overview(z) for k,z in [('priority',high),('remaining',changes-high),('all',changes)]},
   deck_entries=[sum(len(v['observations']) for v in roles['A'][n].values()) for n in names],new_labels=0)
 assert all(sha(D.parent/k)==v for k,v in frozen.items())
 if sys.argv[1:]==['check']:
  print('ok',sum(verified.values()),info['order'],len(leads));return
 assert sys.argv[1:]==['build']
 for a,v in composite.items():save(P/('evidence-index-'+a+'.json'),v)
 save(P/'review-index-digests.json',dict(original=frozen,outputs={a:sha(P/('evidence-index-'+a+'.json')) for a in 'AB'}))
 save(D/'review-index.json',info)
 print('built',sha(D/'review-index.json'))
if __name__=='__main__':run()
