"""Supplement only. Keep blind observations private and all counts separate from labels."""
from review import R,up,dest,read,t,sha,check,save
from boundary_inputs import PROBES,COUNT
from pathlib import Path
from collections import Counter
import os,sys,fcntl,tempfile,traceback,time,base64
expected={'JacksonDatabind-58':18,'Cli-8':4,'Jsoup-20':3,'JacksonDatabind-83':2,
 'JacksonDatabind-93':2,'Jsoup-24':2,'Compress-31':1,'Compress-34':1,
 'JxPath-12':1,'JxPath-20':1,'JxPath-21':1}
def cases():
 a={v['case']:v for v in read(dest/'packet-A.json')}
 y={v['case']:v['observations'] for v in read(dest/'additional-A.json')}
 assert a=={v['case']:v for v in read(dest/'packet-B.json')}
 assert y=={v['case']:v['observations'] for v in read(dest/'additional-B.json')}
 assert len(a)==len(y)==209 and set(a)==set(y)
 weak={k for k,c in a.items() if not any(v.get('variants') or v.get('control')!=v.get('reference') for v in c['observations'])}
 left=weak-{k for k in y if y[k]}
 assert len(weak)==54 and Counter(a[k]['defect'] for k in left)==expected
 assert set(expected)-{'JacksonDatabind-93'}==set(COUNT)
 groups=t.inputs()
 for b in expected:
  group=[]
  for c in groups[b]:
   k=c['case']
   if k not in left:continue
   assert all(c[n]==a[k][n] for n in ('defect','reference','edit','regions'))
   group.append(dict(c,failure=''))
  assert len(group)==expected[b]
  groups[b]=sorted(group,key=lambda x:x['case'])
 return {b:groups[b] for b in sorted(expected,key=lambda k:(-expected[k],k))}
def vector(pair,n):
 if not pair or len(pair)!=2 or pair[0]!=pair[1] or not pair[0].endswith('|'):return
 ls=pair[0].split('|')[:-1]
 if len(ls)!=n or not all(ls):return
 for s in ls:
  if not s.startswith('EX:'):
   try:y=base64.b64decode(s,validate=True).decode('utf8')
   except Exception:return
   if not (y=='NULL' or y.startswith('V:')):return
 return ls
def stats(rec,n):
 info=Counter();ncase=len(rec['roster'])
 info.update(cases=ncase,errors=len(rec['errors']),aborted=int('aborted' in rec))
 if rec.get('skipped'):info['skipped']=ncase;return dict(info)
 info.update(attempted=ncase,inputs=n)
 if 'probe' not in rec or 'BUGBASE' not in rec['checks']:return dict(info)
 raw,fixed=[vector(v,n) for v in rec['probe']]
 rebuilt=vector(rec['checks']['BUGBASE'].get('output'),n)
 if raw is None or fixed is None or rebuilt!=raw:return dict(info)
 sel=[i for i in range(n) if raw[i]!=fixed[i] and not fixed[i].startswith('EX:')]
 info.update(stable_controls=1,discriminating_inputs=len(sel))
 for k in rec['roster']:
  v=vector(rec['checks'].get(k,{}).get('output'),n)
  if not v:continue
  info['stable_candidates']+=1
  if not sel:continue
  info['covered']+=1
  if any(v[i]!=fixed[i] for i in sel):info['contrasts']+=1
 return dict(info)
def gate():
 while True:
  t.wait()
  path=Path('/proc/pressure/io')
  io=float(path.read_text().split()[1].split('=')[1]) if path.exists() else 0
  if io<8 and os.getloadavg()[0]<0.75*os.cpu_count():return
  time.sleep(30)
def main():
 os.umask(0o077);check()
 assert os.nice(0)>=19
 lock=(dest/'boundary.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert sha(R/'controls-check.json')=='75b27f675c36d6c383b27d05f795660f34bce5b1c0324a1159458add4e50561e'
 assert sha(up/'trial2.py')=='8003d5ecb27623cde21550389368155adca6cee489e32215c28ad33fb03faaf6'
 for k,h in read(up/'seal.json')['inputs'].items():assert sha(up/k)==h
 for k,h in read(R/'input-audit.json')['scripts'].items():assert sha(R/k)==h
 assert sha(R/'cases.py')=='1d950d8f60b17f33e1418dcf5b85744cf3f20e036a072de588850d5ba0587bc8'
 groups=cases();assert sum(COUNT.values())==112
 seal=dict(manifest={k:sha(R/k) for k in ['BOUNDARY.md','boundary_inputs.py','boundary_review.py','cases.py','review.py','controls-check.json']},
  script=sha(up/'trial2.py'),groups=expected,order=list(groups),planned_inputs=COUNT,gpu=False,assigned_labels=0)
 save(R/'boundary-seal.json',seal)
 if sys.argv[1:]==['seal']:
  print('ready',len(groups),sum(expected.values()),sum(COUNT.values()),sha(R/'boundary-seal.json'));return
 assert sys.argv[1:]==['run'] and not (R/'boundary-summary.json').exists()
 folder=dest/'boundary';folder.mkdir(mode=0o700,exist_ok=True)
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 t.PROBES=PROBES;summary={};total=Counter()
 for b,group in groups.items():
  f=folder/(b+'.json')
  if not f.exists():
   rec=dict(defect=b,roster=[c['case'] for c in group],checks={},errors=[],seal=sha(R/'boundary-seal.json'))
   if b not in PROBES:rec['skipped']='same class policy exclusion'
   else:
    gate();print('begin',b,flush=True)
    try:
     c=group[0]
     base=dict(c,case='BUGBASE',edit=[v['original'] for v in c['regions']])
     with tempfile.TemporaryDirectory(dir=dest) as w:t.evaluate([base]+group,Path(w),rec)
    except Exception:rec['aborted']=traceback.format_exc()
   save(f,rec)
  rec=read(f);assert rec['defect']==b and rec['roster']==[c['case'] for c in group]
  assert rec['seal']==sha(R/'boundary-seal.json')
  summary[b]=stats(rec,COUNT.get(b,0));total.update(summary[b]);print('recorded',b,flush=True)
 assert len(summary)==11 and total['cases']==36 and total['attempted']==34
 save(R/'boundary-summary.json',dict(seal=sha(R/'boundary-seal.json'),summary=summary,counts=total,new_labels=0))
 print('finished',len(summary),flush=True)
if __name__=='__main__':main()
