"""Separate additive trigger checks with old JUnit 4 versions. Never replace first-pass evidence."""
import trial2 as t
import os,sys,time,fcntl,tempfile,traceback
from prepare import read,sha,save,raw,D,P,check
from probes import MARKER
def main():
 os.umask(0o077);check()
 lock=(P/'compat.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 while not (D/'evidence-report.json').exists():
  if '--watch' not in sys.argv:raise RuntimeError('First pass not complete')
  time.sleep(60)
 for k,h in read(D/'seal.json')['inputs'].items():assert sha((D/k).read_bytes())==h
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 t.MARKER=MARKER.replace('!a[1].equals(f.getDescription().getMethodName())','!f.getDescription().getDisplayName().startsWith(a[1]+"(")')
 assert 'getMethodName' not in t.MARKER
 out=P/'compat';out.mkdir(exist_ok=True)
 # Interface probes were already recorded separately in the first pass.
 t.PROBES={}
 stats={'retried_defects':0,'reproduced':0,'aborted':0,'with_diagnostics':0,'usable_variants':0,'tested':0,'difference_leads':0,'new_labels':0}
 for b,cases in sorted(t.inputs().items()):
  base=read(P/'evidence'/(b+'.json'))
  if not any(s.startswith('trigger ') and 'getMethodName' in s for s in base['errors']):continue
  f=out/(b+'.json')
  if not f.exists():
   t.wait()
   r=dict(defect=b,n=len(cases),checks={},errors=[],first_pass=sha(raw(base)))
   try:
    with tempfile.TemporaryDirectory(dir=P/'scratch') as w:t.evaluate(cases,t.Path(w),r)
   except Exception:r['aborted']=traceback.format_exc()
   save(f,r)
  r=read(f);assert r['first_pass']==sha(raw(base))
  stats['retried_defects']+=1
  stats['aborted']+=int('aborted' in r)
  stats['with_diagnostics']+=int(bool(r['errors']))
  if 'trigger' in r:
   orig,ref=r['trigger']
   stats['reproduced']+=int(t.stable(orig) and orig[0].startswith('fail:') and ref==['pass','pass'])
  stats['usable_variants']+=r.get('valid_variants',0)
  stats['tested']+=sum(row['status']=='tested' for row in r['checks'].values())
  stats['difference_leads']+=sum(bool(row['leads']) for row in r['checks'].values())
  print(b,stats)
 save(D/'compat-report.json',stats)
 print(stats)
if __name__=='__main__':main()
