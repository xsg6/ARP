"""Reconstruct counts from the pointers and observed behavior. Never load candidate rankings."""
from postcheck import D,R,Q,sha,save,read,enforce,guard
from boundary_review import gate
from collections import defaultdict,Counter
import os,fcntl,re
P=D/'private-review'
def check_set(rows):
 def summarize(ids):
  out={}
  for name,want in [('all',None),('with_lead',True),('without_lead',False)]:
   z=[r for r in ids if want is None or r['different']==want]
   out[name]=dict(assignments=sum(i['n'] for i in z),cases=len(z),defects=len({i['defect'] for i in z}))
  return out
 group=defaultdict(list)
 for t in rows:group[t['defect']].append(t)
 return dict(total=summarize(rows),categories={t:summarize([r for r in rows if r['kind']==t]) for t in ('external','mechanism','skipped','rejection')},
      all_cases_flagged=sum(all(r['different'] for r in vals) for vals in group.values()),
      at_least_one_external_unflagged=sum(any(r['kind']=='external' and not r['different'] for r in vals) for vals in group.values()))
def main():
 enforce();guard();gate()
 assert os.nice(0)>=19
 handles=[(P/'review-index.lock').open(),(P/'review-join.lock').open('a')]
 for stream in handles:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert sha(D/'review-index.json')=='ab4b82cd80ff5b5abe27bd9b8e315c468c481a9382ed88716cf7c4096f2deb38'
 raw=read(D/'review-index.json')
 assert sha(D/'review_index.py')==raw['program'] and sha(D/'REVIEW_INDEX_PLAN.md')==raw['protocol']
 manifest=read(P/'review-index-digests.json')
 for rel,val in manifest['original'].items():
  f=(D.parent/rel).resolve();assert D.parent in f.parents and sha(f)==val
 assert sum(raw['history'].values())==453
 source=read(R/'private/map.json');assert len(source)==219
 counts=Counter(t['case'] for t in source)
 assert len(counts)==209
 outcome={};table={};audit={}
 for role in 'AB':
  index=P/('evidence-index-'+role+'.json')
  assert sha(index)==manifest['outputs'][role]
  book=read(index)
  assert set(book)=={'visit_rows','items'} and sorted(book['visit_rows'])==list(range(1,210))
  form=read(R/'private'/('reviewer_'+role+'.json'))
  assert len(form)==len(book['items'])==209
  requested=[v['case'] for name in ['uncovered','remaining'] for v in read(Q/'private'/(name+'-'+role+'.json'))]
  assert requested==[form[i-1]['case'] for i in book['visit_rows']]
  top=set(requested[:160])
  files=['packet','additional','boundary-observations','cli-observations','jackson58-observations',
         'jd58-isolated-observations','focused-observations','remaining-observations']
  decks={n+'-'+role+'.json':read(P/(n+'-'+role+'.json')) for n in files}
  assert set(requested)==set(counts)
  data={};hist=Counter();visited=set();unique=set();collisions=0
  for row,v in enumerate(book['items']):
   assert set(v)=={'case','defect','sources'}
   k=v['case'];b=v['defect']
   assert k==form[row]['case'] and k not in data and k in counts
   assert [r['file'] for r in v['sources']]==list(decks)
   assert all(t['defect']==b for t in source if t['case']==k)
   gathered=[]
   for link in v['sources']:
    assert set(link)=={'file','row','entries'}
    name,at=link['file'],link['row']
    assert 1<=at<=209 and (name,at) not in visited
    visited.add((name,at))
    item=decks[name][at-1]
    assert k==item['case'] and link['entries']==len(item['observations'])
    hist[name]+=link['entries']
    gathered.append(item['observations'])
    if name.startswith('packet-'):
     assert b==item['defect']
     collisions+=int(decks[name][row]['case']!=k)
   first,more,bound,cli,shared,fresh,extra,last=gathered
   kind=None;delta=False
   for t in first:
    if 'candidate' in t:
     if t['control']!=t['reference']:kind='external'
     delta|=t['candidate']!=t['reference']
    for vals in t.get('variants',{}).values():
     kind='external';assert len(vals)==2 and vals[0]==vals[1]
     delta|=vals[0].startswith('fail:')
   for t in more+bound+cli:
    kind='external';assert t['original']!=t['reference']
    delta|=t['observed']!=t['reference']
   if fresh:
    assert kind is None and b=='JacksonDatabind-58' and len(shared)==len(fresh)==14
    kind='mechanism'
    for x,y in zip(shared,fresh):
     assert x['input_index']==y['input_index']
     assert x['observed'][0]==y['observed'][0] and x['reference'][0]==y['reference'][0]
     if y['reference'][0].startswith('OK:'):
      delta|=y['observed'][0]!=y['reference'][0]
   for t in extra+last:
    if t['eligibility'] in ('policy','exception','unexpected','unusable'):continue
    delta|=t['observed']!=t['reference']
    if t['original']!=t['reference']:
     kind='rejection' if t['reference']=='V:rejected' else 'external'
   if kind is None:
    assert b=='JacksonDatabind-93';kind='skipped'
   data[k]=dict(defect=b,kind=kind,n=counts[k],different=delta,priority=k in top)
  assert collisions==raw['order'][role] and len(visited)==8*209 and list(hist.values())==raw['deck_entries']
  assert all({v['priority'] for v in data.values() if v['defect']==b} in ({True},{False}) for b in {v['defect'] for v in data.values()})
  outcome[role]=data
  audit[role]=dict(rows=len(data),source_pointers=len(visited),observation_entries=sum(hist.values()),
     pointer_mismatches=0,position_only_mismatches=collisions)
  for group,flag in [('all',None),('priority',True),('remaining',False)]:
   rows=[x for x in data.values() if flag is None or x['priority']==flag]
   result=check_set(rows)
   assert result==raw['coverage'][group]
   table[group]=dict(defects=result['total']['all']['defects'],
      with_leads=result['total']['with_lead']['defects'],all_flagged=result['all_cases_flagged'],
      with_external_unflagged=result['at_least_one_external_unflagged'],
      external_unflagged_cases=result['categories']['external']['without_lead']['cases'])
 assert outcome['A']==outcome['B']
 for role in 'AB':
  name='ch3-review-20261224/private/reviewer_'+role+'.json'
  assert sha(D.parent/name)==manifest['original'][name]
 report=dict(program=sha(D/'review_join_check.py'),summary=sha(D/'review-index.json'),verified_per_order=audit,
  groups=table,source_rows=219,cases=209,parents_unchanged=True,forms_unchanged=True,new_labels=0)
 save(D/'review-join.json',report)
 print('verified',sha(D/'review-join.json'))
if __name__=='__main__':main()
