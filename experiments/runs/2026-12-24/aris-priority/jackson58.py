"""Supplement for a single defect. No classifier, feedback loop or label writes."""
from review import R,up,dest,read,t,sha,check,save
from boundary_review import cases,gate
from pathlib import Path
from collections import Counter
import sys,os,base64,fcntl,tempfile,traceback
B='JacksonDatabind-58'
def input_group():
 check();assert os.nice(0)>=19
 for k,v in read(up/'seal.json')['inputs'].items():assert sha(up/k)==v
 assert sha(R/'cli-check.json')=='54cf367e5d871297ed2c5976e375341bb393d9c715388221fc8036f56d636881'
 for name in ['boundary','cli']:
  prior=read(dest/(name+'-observation-digests.json'))
  for role,d in prior['packets'].items():assert sha(dest/(name+'-observations-'+role+'.json'))==d
 ids={v['case'] for v in read(dest/'packet-A.json') if v['defect']==B}
 remaining={v['case'] for group in cases().values() for v in group}
 for name in ['boundary','cli']:
  remaining-={v['case'] for v in read(dest/(name+'-observations-A.json')) if v['observations']}
 group=cases()[B]
 assert len(remaining)==28 and ids<=remaining and len(ids)==18 and ids=={v['case'] for v in group}
 assert all(v['regions']==group[0]['regions'] and v['reference']==group[0]['reference'] and not v['failure'] for v in group)
 assert len(group[0]['regions'])==1
 return group
def vector(v):
 if not v or len(v)!=2 or v[0]!=v[1] or not v[0].endswith('|'):return None
 values=[]
 for s in v[0][:-1].split('|'):
  a,b,k=s.split(',')
  a,b=[base64.b64decode(x,validate=True).decode('utf8') for x in (a,b)]
  assert k in ('00','01','10','11','none','multiple')
  assert all(x.startswith(('OK:','EX:')) for x in (a,b))
  values.append((a,b,k))
 assert len(values)==14
 return values
def aggregate(rec):
 rows=rec['checks'];out=Counter(cases=len(rec['roster']),aborted=int('aborted' in rec),errors=len(rec['errors']))
 plain=[];different=[];track=[];fail=[];changed=set();using=set();detail=[]
 def clean(q):return q[0]==q[1]
 if 'probe' in rec:
  a,z=[vector(v) for v in rec['probe']]
  b=vector(rows.get('BUGBASE',{}).get('output'))
  if a and b==a and z:
   out['stable_controls']=1
   for i,(x,y) in enumerate(zip(a,z)):
    if y[0].startswith('EX:'):fail.append(i+1)
    if not clean(x) or not clean(y):
     out['observer_control_changes']+=1;continue
    if not y[0].startswith('OK:'):continue
    plain.append(i)
    if x[0]!=y[0]:different.append(i)
    elif i<8 and x[2] in ('00','01','10','11') and y[2] in ('00','01','10','11') and x[2][0]==y[2][0] and x[2][1]!=y[2][1]:
     track.append(i)
   for key in rec['roster']:
    v=vector(rows.get(key,{}).get('output'))
    if v is None:out['unavailable']+=1;continue
    out['stable_candidates']+=1
    if any(not clean(x) for x in v):out['observer_changed_candidates']+=1
    delta=[i for i in plain if clean(v[i]) and v[i][0]!=z[i][0]]
    if delta:
     changed.add(key);out['public_difference_pairs']+=len(delta)
    if any(i in different for i in delta):out['differing_control_leads']+=1
    if any(i not in different for i in delta):out['matching_control_leads']+=1
    if different and all(clean(v[i]) for i in different):out['external_evidence']+=1
    if track and all(clean(v[i]) and v[i][2] not in ('none','multiple') for i in track):
     using.add(key)
     if all(v[i][2]==z[i][2] for i in track):out['reference_trace']+=1
     elif all(v[i][2]==a[i][2] for i in track):out['original_trace']+=1
     else:out['other_trace']+=1
   for i in range(14):
    c=Counter()
    for key in rec['roster']:
     v=vector(rows.get(key,{}).get('output'))
     if not v:c['unavailable']+=1
     elif not clean(v[i]):c['observer_changed']+=1
     else:
      c['normal' if v[i][0].startswith('OK:') else 'exception']+=1
      if i in plain and v[i][0]!=z[i][0]:c['difference']+=1
      if i in track:
       c['trace_'+('reference' if v[i][2]==z[i][2] else 'original' if v[i][2]==a[i][2] else
         'missing' if v[i][2] in ('none','multiple') else 'other')]+=1
    detail.append(c)
 return dict(seal=rec['seal'],counts=out,public=[i+1 for i in plain],different_controls=[i+1 for i in different],
  mechanism=[i+1 for i in track],reference_exceptions=fail,mechanism_coverage=len(using),
  public_leads=len(changed),per_input=detail,new_labels=0)
def main():
 os.umask(0o077)
 lock=(dest/'jackson58.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 group=input_group()
 project=R.parent.parent/'tools/defects4j/framework/projects/JacksonDatabind'
 src=(R/'Probe.java').read_text(encoding='utf8')
 assert all(x not in src for x in ['setSecurityManager','setAccessible','getDeclaredField','trySetAccessible'])
 patches={f:sha(project/'patches'/f) for f in ('58.src.patch','58.test.patch')}
 assert patches=={'58.src.patch':'c5fcf9c418539f735072777d626f8bbbdb2ac9d1b96a67faf0eaeca67a74aa10',
                  '58.test.patch':'7d3e7b64ddab2ae09d4e566f2450b7754927af812582d58d4e66aa9ec605e9eb'}
 meta=dict(defect=B,cases=18,defects=1,inputs=14,targets=8,comparators=6,repeats=2,modes=2,heap_mib=768,timeout=40,
  cpu=35,gpu=False,patches=patches,trial=sha(up/'trial2.py'),manifest={k:sha(R/k) for k in [
   'JACKSON58_PLAN.md','jackson58.py','Probe.java','review.py','boundary_review.py','controls-check.json',
   'boundary-check.json','cli-check.json']})
 seal=R/'jackson58-seal.json'
 if sys.argv[1:]==['seal']:
  save(seal,meta);print('ready',len(group),sha(seal));return
 assert sys.argv[1:]==['run'] and meta==read(seal) and not (R/'jackson58-result.json').exists()
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 t.PROBES={B:('com.fasterxml.jackson.databind.Probe',src)}
 path=dest/'jackson58.json'
 if not path.exists():
  gate()
  rec=dict(defect=B,roster=[x['case'] for x in group],checks={},errors=[],seal=sha(seal))
  c=group[0];control=dict(c,case='BUGBASE',edit=[r['original'] for r in c['regions']])
  print('begin',B,flush=True)
  try:
   with tempfile.TemporaryDirectory(dir=dest) as w:t.evaluate([control]+group,Path(w),rec)
  except Exception:rec['aborted']=traceback.format_exc()
  save(path,rec)
 rec=read(path);assert rec['seal']==sha(seal) and rec['roster']==[x['case'] for x in group]
 out=aggregate(rec);save(R/'jackson58-result.json',out)
 print('completed',out['counts']['cases'],out['counts']['errors'],out['counts']['aborted'],flush=True)
if __name__=='__main__':main()
