"""Pre-registered supplementary API control batches, independent of ranking or model identity."""
from review import R,up,dest,read,t,sha,check,save
from boundary_review import gate,cases,vector
from focused_inputs import order,values,probes,expected
from pathlib import Path
from collections import Counter
import sys,os,fcntl,tempfile,traceback,hashlib,base64
seal=R/'focused-seal.json'
summary=R/'focused-result.json'
folder=dest/'focused'
project=R.parent.parent/'tools/defects4j/framework/projects'
def setup():
 check()
 assert os.nice(0)>=19 and sha(up/'trial2.py')=='8003d5ecb27623cde21550389368155adca6cee489e32215c28ad33fb03faaf6'
 for k,h in read(up/'seal.json')['inputs'].items():assert sha(up/k)==h
 assert sha(R/'jd58-isolated-check.json')=='973f76632af16e507a2e09c4720ed7aad455a8581ffcc1ab996cb66894223bd0'
 assert sha(R/'boundary-check.json')=='5723752c3d427e606209540964a76618633cc5a68beb7d2c361004b94b1f6cce'
 prev=read(R/'jd58-isolated-check.json')
 assert (prev['missing_public_after'],prev['missing_either'],prev['union_leads'])==(28,10,27)
 g=cases()
 weak={x['case'] for group in g.values() for x in group}
 for prefix in ('boundary','cli','jd58-isolated'):
  f=dest/(prefix+'-observations-A.json')
  sig=dest/(prefix+('-digests.json' if prefix=='jd58-isolated' else '-observation-digests.json'))
  assert sha(f)==read(sig)['packets']['A']
  weak-={v['case'] for v in read(f) if v['observations']}
 assert len(weak)==10
 pins={}
 for b in order:
  assert len(g[b])==2 and all(x['case'] in weak and not x['failure'] for x in g[b])
  assert len({x['case'] for x in g[b]})==2
  assert all(x['regions']==g[b][0]['regions'] and x['reference']==g[b][0]['reference'] for x in g[b])
  p,n=b.split('-')
  for k in [p+'/trigger_tests/'+n,p+'/patches/'+n+'.test.patch',p+'/patches/'+n+'.src.patch']:
   pins[k]=sha(project/k)
 assert pins['Jsoup/trigger_tests/24']=='62e554662a1856cb94e93fb4af5440e28da07961534c87d499a447aa82a0d6ca'
 assert pins['JacksonDatabind/trigger_tests/83']=='e2d1a29b4421bd10d6b24313e82296e922f086c4d06892314bd31ce016f75b49'
 meta=dict(inputs={k:sha(R/k) for k in ['focused_inputs.py','focused.py','FOCUSED_PLAN.md','cases.py','review.py',
        'boundary_review.py','boundary_inputs.py','boundary-check.json','cli-check.json','jd58-isolated-check.json']},
   trial=sha(up/'trial2.py'),patches=pins,order=order,versions=5,repeats=2,inputs_each=16,planned=320,
   probes={k:hashlib.sha256(probes[k][1].encode('utf8')).hexdigest() for k in order},
   cpu=35,nice=19,heap_mib=768,timeout=40,gpu=False)
 return g,meta
def runstats(rec):
 b=rec['defect'];n=len(values[b]);assert n==16
 result=dict(errors=len(rec['errors']),interrupted='aborted' in rec,candidates=2,stable=0,controls=False,covered=0,leads=0)
 pair=rec.get('probe',[None,None])
 raw,ref=[vector(v,n) for v in pair]
 get=lambda k:vector(rec['checks'].get(k,{}).get('output'),n)
 valid={k:get(k) for k in rec['roster'] if get(k)}
 result['stable']=len(valid)
 if not raw or not ref or get('BUGBASE')!=raw:return result
 useful=[];dist=[];excl=Counter()
 for i,x in enumerate(expected[b]):
  if x is None:excl['policy']+=1
  elif ref[i].startswith('EX:'):excl['exception']+=1
  elif ref[i]!=base64.b64encode(x.encode()).decode():excl['unexpected']+=1
  else:
   useful.append(i)
   if raw[i]!=ref[i]:dist.append(i)
 bad=Counter()
 for v in valid.values():
  delta=[i for i in useful if v[i]!=ref[i]]
  for i in delta:bad['discriminating' if i in dist else 'other']+=1
  if delta:result['leads']+=1
 result.update(controls=True,covered=len(valid) if dist else 0,excluded=excl,
    useful=[i+1 for i in useful],discriminating=[i+1 for i in dist],pairs=len(useful)*len(valid),differences=bad)
 return result
def main():
 os.umask(0o077)
 lock=(dest/'focused.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 g,meta=setup()
 if sys.argv[1:]==['seal']:
  save(seal,meta);print('sealed',sha(seal));return
 assert sys.argv[1:]==['run'] and read(seal)==meta and not summary.exists()
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 folder.mkdir(mode=0o700,exist_ok=True)
 t.PROBES=probes
 data={}
 for b in order:
  f=folder/(b+'.json');group=g[b]
  roster=[x['case'] for x in group]
  if not f.exists():
   gate();print('start',b,flush=True)
   rec=dict(defect=b,seal=sha(seal),errors=[],checks={},roster=roster)
   c=group[0];base=dict(c,case='BUGBASE',edit=[z['original'] for z in c['regions']])
   try:
    with tempfile.TemporaryDirectory(dir=dest) as w:t.evaluate([base]+group,Path(w),rec)
   except Exception:rec['aborted']=traceback.format_exc()
   save(f,rec)
  rec=read(f)
  assert rec['seal']==sha(seal) and rec['defect']==b and rec['roster']==roster
  data[b]=runstats(rec);print('committed',b,flush=True)
 assert sorted(f.stem for f in folder.glob('*.json'))==order
 save(summary,dict(seal=sha(seal),outcomes=data,new_labels=0))
 print('finished',len(data),flush=True)
if __name__=='__main__':main()
