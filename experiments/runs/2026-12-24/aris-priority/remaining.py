"""Further blind API observations on all four unresolved non-skipped defects."""
from review import R,up,dest,read,t,sha,check,save
from boundary_review import gate,cases,vector
from remaining_inputs import probes,answers,order
from pathlib import Path
import fcntl,tempfile,traceback,hashlib,os,sys,base64
project=R.parent.parent/'tools/defects4j/framework/projects'
folder=dest/'remaining'
seal=R/'remaining-seal.json'
summary=R/'remaining-result.json'
def setup():
 check()
 assert os.nice(0)>=19 and sha(R/'focused-check.json')=='72a7f21cee443d547c9b4ee89d24d412354b25462efb8a78415a35d7a21a0ff4'
 prior=read(R/'focused-check.json')
 assert all(sha(R/k)==v for k,v in prior['parents'].items())
 assert sha(up/'trial2.py')==read(R/'focused-seal.json')['trial']
 for k,v in read(up/'seal.json')['inputs'].items():assert sha(up/k)==v
 g=cases()
 weak={x['case'] for group in g.values() for x in group}
 for name in ['boundary','cli','jd58-isolated','focused']:
  sig=read(dest/(name+('-observation-digests.json' if name in ('boundary','cli') else '-digests.json')))
  f=dest/(name+'-observations-A.json');assert sha(f)==sig['packets']['A']
  weak-={x['case'] for x in read(f) if x['observations']}
 assert len(weak)==prior['missing_either']==6
 assert weak=={x['case'] for b in order+['JacksonDatabind-93'] for x in g[b]}
 pins={}
 for b in order:
  v,=g[b];assert not v['failure']
  a,i=b.split('-')
  for f in ['trigger_tests/'+i,'patches/'+i+'.src.patch','patches/'+i+'.test.patch']:
   pins[a+'/'+f]=sha(project/a/f)
 assert [pins[b.split('-')[0]+'/trigger_tests/'+b.split('-')[1]][:16] for b in order]==[
   '42f0e8226314c3e4','e82ab2df4829e17e','8f30f7d0e0bbfda1','14495d964d2d413d']
 return g,dict(order=order,each=12,repeated=2,versions=4,planned=384,cpu=35,nice=19,gpu=False,
   trial=sha(up/'trial2.py'),manifest={f:sha(R/f) for f in ['remaining.py','remaining_inputs.py','REMAINING_PLAN.md',
    'cases.py','review.py','boundary_review.py','boundary_inputs.py','focused-check.json','focused-seal.json']},
   programs={b:hashlib.sha256(probes[b][1].encode()).hexdigest() for b in order},pins=pins)
def report(rec):
 b=rec['defect']
 native,ref=[vector(x,12) for x in rec.get('probe',[None,None])]
 overlay,candidate=[vector(rec['checks'].get(x,{}).get('output'),12) for x in ('BUGBASE',rec['case'])]
 out=dict(errors=len(rec['errors']),aborted='aborted' in rec,controls=bool(native and native==overlay and ref),
  stable=bool(candidate),covered=False,normal_coverage=False,leads=False)
 if not out['controls']:return out
 useful=[i for i in range(12) if ref[i]==base64.b64encode(answers[b][i].encode()).decode()]
 split=[i for i in useful if native[i]!=ref[i]]
 normal=[i for i in split if answers[b][i]!='V:rejected']
 differences=[i for i in useful if candidate and candidate[i]!=ref[i]]
 ids=lambda xs:[i+1 for i in xs]
 return dict(out,eligible=ids(useful),split=ids(split),normal=ids(normal),differences=ids(differences),
    covered=bool(candidate and split),normal_coverage=bool(candidate and normal),leads=bool(differences))
def main():
 os.umask(0o077)
 lock=(dest/'remaining.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 g,s=setup()
 if sys.argv[1:]==['seal']:
  save(seal,s);print('sealed',sha(seal));return
 assert sys.argv[1:]==['run'] and s==read(seal) and not summary.exists()
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 folder.mkdir(mode=0o700,exist_ok=True)
 t.PROBES=probes
 counts={}
 for b in order:
  f=folder/(b+'.json');c,=g[b]
  if not f.exists():
   gate();print('start',b,flush=True)
   rec=dict(defect=b,case=c['case'],checks={},errors=[],seal=sha(seal))
   base=dict(c,case='BUGBASE',edit=[z['original'] for z in c['regions']])
   try:
    with tempfile.TemporaryDirectory(dir=dest) as w:t.evaluate([base,c],Path(w),rec)
   except Exception:rec['aborted']=traceback.format_exc()
   save(f,rec)
  rec=read(f)
  assert rec['seal']==sha(seal) and rec['case']==c['case'] and rec['defect']==b
  counts[b]=report(rec)
  print('committed',b,flush=True)
 assert [f.stem for f in sorted(folder.glob('*.json'))]==order
 save(summary,dict(seal=sha(seal),by_defect=counts,new_labels=0))
 print('finished',len(counts),flush=True)
if __name__=='__main__':main()
