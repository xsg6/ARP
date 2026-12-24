"""Collect final evidence summaries separately from independent human opinions."""
from prepare import D,P,raw,save,read,sha,check,collections,os,sys
from trial2 import inputs
import time,fcntl,subprocess
def collect():
 groups=inputs()
 done=read(D/'finish.json')
 assert done['active'] is None and done['checkpointed']==len(groups)==57
 rows={};vetted=collections.Counter();tally=collections.Counter();digests={};follow=[]
 for b,cases in groups.items():
  p=P/'evidence'/(b+'.json');r=read(p);digests[b]=sha(p.read_bytes())
  assert r['defect']==b and r['n']==len(cases)
  if 'aborted' in r:tally['aborted']+=1
  else:assert set(r['checks'])=={c['case'] for c in cases}
  if r.get('trigger') and r['trigger'][0][0].startswith('fail:') and len(set(r['trigger'][0]))==1 and r['trigger'][1]==['pass']*2:tally['reproduced_trigger']+=1
  tally['attempted_variants']+=len(r.get('variants',[]))
  tally['usable_variants']+=r.get('valid_variants',0)
  tally['usable_probes']+=int(bool(r.get('valid_probe')))
  for c in cases:
   k=c['case'];row=r['checks'].get(k,{'status':'aborted','leads':[]})
   assert k not in rows
   for lead in row['leads']:
    if lead=='interface_difference':
     assert r['valid_probe'] and len(set(row['output']))==1 and row['output']!=r['probe'][1] and not row['output'][0].startswith('!')
    else:
     idx=int(lead.split('_')[1])
     assert r['variants'][idx]['reference']==['pass']*2 and len(set(row[lead]))==1 and row[lead][0].startswith('fail:') and r['trigger'][1]==['pass']*2
   if row['leads']:vetted['distinct_with_leads']+=1
   if row['status']!='tested' or row['leads']:follow.append({'case':k,'status':row['status'],'leads':row['leads']})
   rows[k]=row
 mapped=read(P/'map.json')
 assert len(rows)==209 and set(rows)==set(r['case'] for r in mapped) and len(mapped)==219
 assert vetted['distinct_with_leads']==done['difference_leads']
 counts=lambda a:dict(collections.Counter(t['status'] for t in a))
 save(P/'manual-followup.json',follow);save(P/'evidence-index.json',digests)
 save(D/'evidence-report.json',dict(checkpoints=57,distinct=counts(rows.values()),mapped=counts(rows[t['case']] for t in mapped),n_with_difference_leads=vetted['distinct_with_leads'],tests=dict(tally),new_labels=0,review_required=True,evidence_digest=sha(raw(digests))))
if __name__=='__main__':
 os.umask(0o077);check()
 lock=(P/'collector.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 for name,h in read(D/'seal.json')['inputs'].items():assert sha((D/name).read_bytes())==h
 if '--watch' in sys.argv:
  while not (D/'finish.json').exists():
   time.sleep(60)
   if (D/'finish.json').exists():break
   with (P/'worker.lock').open('a') as fd:
    try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:continue
   # One restart at most for an unexpected exit. Never retry completed checkpoints.
   with (P/'recovery.local').open('x') as f:f.write(str(int(time.time())))
   subprocess.run([sys.executable,'-B','-u',str(D/'trial2.py')],check=True)
 collect()
 print(read(D/'evidence-report.json'))
