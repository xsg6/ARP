"""Independent reconstruction of the two supplementary trigger runs. No relabeling."""
from collections import defaultdict,Counter
from postcheck import D,R,read,save,sha,enforce,guard,fcntl
def fail(pair):
 return isinstance(pair,list) and len(pair)==2 and pair[0]==pair[1] and pair[0].startswith('fail:')
def ok(pair):return pair==['pass','pass']
def main():
 enforce();guard()
 p=D/'private-review'
 lock=(p/'controls-check.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 h=read(D/'controls-plan.json');c=read(D/'controls-result.json');l=read(D/'legacy-result.json')
 assert h['prior']==sha(D/'packet-audit.json') and h['script']==c['script']==sha(D/'controls.py')
 assert l['script']==sha(D/'legacy.py') and l['parent']==sha(D/'controls-result.json')
 assert c['new_labels']==l['new_labels']==0
 packet=read(p/'packet-A.json')
 ids={i['case'] for i in packet}
 assert len(ids)==len(packet)==209
 assert {i['case']:i for i in read(p/'packet-B.json')}=={i['case']:i for i in packet}
 m=read(R/'private/map.json');assert len(m)==219 and {i['case'] for i in m}==ids
 source=read(p/'blind-summary.json')
 for k,v in source['marks'].items():assert sha(D.parent/k)==v
 groups=defaultdict(set)
 for item in packet:
  if not any(v.get('variants') or v.get('control')!=v.get('reference') for v in item['observations']):
   groups[item['defect']].add(item['case'])
 weak=set.union(*groups.values())
 assert len(groups)==17 and len(weak)==54
 primary={f.stem:f for f in (p/'controls').glob('*.json')}
 retries={f.stem:f for f in (p/'legacy').glob('*.json')}
 assert set(primary)==set(groups) and set(retries)==set(l['summary'])=={'Cli-8','Cli-19'}
 assert sorted(primary,key=lambda k:primary[k].stat().st_mtime_ns)==sorted(groups,key=lambda k:(-len(groups[k]),k))
 covered=set();flagged=set();skips=set();valid=Counter();attempts=Counter();notes={};stats=Counter()
 for bug,cases in sorted(groups.items()):
  a=read(primary[bug]);assert a['script']==c['script'] and a['defect']==bug and 'aborted' not in a
  if a.get('skip'):
   assert bug=='JacksonDatabind-93' and not a['checks'] and bug not in retries
   skips.update(cases);continue
  assert set(a['checks'])==cases|{'BUGBASE'}
  tag='primary'
  if a['errors']:
   assert bug in retries and all('org.junit.runner' in t and 'Marker.java' in t for t in a['errors'])
   assert all(v['status']=='no_usable_check' for v in a['checks'].values())
   a=read(retries[bug]);tag='legacy'
   assert a['parent']==sha(primary[bug]) and a['script']==l['script']
   assert a['defect']==bug and not a['errors'] and 'aborted' not in a
   assert set(a['checks'])==cases|{'BUGBASE'}
  else:assert bug not in retries
  rec=a['checks'];base=rec['BUGBASE']
  trigger=a.get('trigger')
  if trigger and fail(trigger[0]) and ok(trigger[1]):stats['stable_trigger_defects']+=1
  vs=a.get('variants',[])
  assert len(vs)<=2
  attempts[tag]+=len(vs)
  ref={f'variant_{i}':v for i,v in enumerate(vs) if ok(v.get('reference'))}
  assert len(ref)==a['valid_variants']
  assert {k for k in base if k.startswith('variant_')}==set(ref)
  tests={k:v for k,v in ref.items() if fail(base[k])}
  valid[tag]+=len(tests)
  if tests:
   assert fail(trigger[0]) and ok(trigger[1])
   stats['covered_defects']+=1
  for key in sorted(cases):
   row=rec[key];obs=[]
   for k,v in tests.items():
    assert k in row and (fail(row[k]) or ok(row[k]))
    if fail(row[k]):flagged.add(key)
    obs.append(dict(variant=k,version=v['mutant'],reference=v['reference'],original=base[k],observed=row[k]))
   if obs:
    assert key not in covered;covered.add(key)
    stats['case_variant_pairs']+=len(obs)
    notes[key]=obs
  if tag=='legacy':
   z=l['summary'][bug]
   assert z['cases']==len(cases) and z['tested']==len(covered&cases) and z['flags']==len(flagged&cases)
 assert c['statistics']['skipped']==len(skips)==2 and not skips&covered
 assert c['statistics']['with_errors']==len(retries)
 assert c['statistics']['contrasting_variants']==valid['primary']
 assert c['statistics']['extra_evidence']+sum(v['tested'] for v in l['summary'].values())==len(covered)
 assert c['statistics']['difference_leads']+sum(v['flags'] for v in l['summary'].values())==len(flagged)
 previous=set(source['flags']);assert len(previous)==22
 for reviewer in 'AB':
  order=read(p/('packet-'+reviewer+'.json'))
  save(p/('additional-'+reviewer+'.json'),[dict(case=v['case'],observations=notes.get(v['case'],[])) for v in order])
 report=dict(program=sha(D/'controls_check.py'),parents={k:sha(D/k) for k in ['controls-result.json','legacy-result.json','packet-audit.json']},
  assignments=len(m),unique=len(ids),weak_before=len(weak),attempted_cases=len(weak-skips),skipped_cases=len(skips),
  variants_attempted=attempts,variants_usable=valid,retried_cases=sum(len(groups[b]) for b in retries),additional_evidence=len(covered),
  remaining_without_such_evidence=len(weak-covered),attempted_no_usable=len(weak-covered-skips),new_difference_leads=len(flagged-previous),
  all_difference_leads=len(previous|flagged),new_labels=0,**stats)
 save(D/'controls-check.json',report);print(report)
if __name__=='__main__':main()
