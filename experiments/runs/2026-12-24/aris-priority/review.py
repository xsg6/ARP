"""Additional blind API probes only, excluding previously tested edits."""
from pathlib import Path
import sys,json,hashlib,time,fcntl,tempfile,os,traceback,collections
R=Path(__file__).resolve().parent
up=R.parent/'ch3-review-20261224'
dest=R/'private-review'
from cases import P
sys.path.insert(0,str(up))
import trial2 as t
from prepare import read,save,check
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 os.umask(0o077);check()
 assert Path(t.__file__).resolve()==up/'trial2.py'
 for k,h in read(up/'seal.json')['inputs'].items():assert sha(up/k)==h
 dest.mkdir(exist_ok=True,mode=0o700)
 lock=(dest/'review.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 groups=t.inputs()
 tested=set();leads=set()
 for folder in ['evidence','compat']:
  for f in (up/'private'/folder).glob('*.json'):
   for k,v in read(f)['checks'].items():
    if v['status']=='tested':tested.add(k)
    if v['leads']:leads.add(k)
 priority={v['case'] for v in read(R.parent/'ch3-quality-20261224/private/uncovered-A.json')}
 assert len(tested)==97 and len(leads)==13 and len(priority)==160
 left={b:[dict(c,failure='') for c in v if c['case'] not in tested] for b,v in groups.items()}
 left={b:v for b,v in left.items() if v}
 assert set(left)==set(P) and len(left)==39 and sum(map(len,left.values()))==112
 assert len({c['case'] for v in left.values() for c in v}|tested)==209
 t.PROBES=P
 save(R/'input-audit.json',dict(scripts={k:sha(R/k) for k in ['review.py','cases.py']},sealed=sha(up/'seal.json'),prior=97,remaining=112,defects=39,assignments=219))
 todo=sorted(left,key=lambda b:(-sum(c['case'] in priority for c in left[b]),-len(left[b]),b))
 def log(b):
  records=[read(f) for f in (dest/'jobs').glob('*.json')]
  seen=set();flags=set();separate=set();inform=set()
  for x in records:
   pair=x.get('probe')
   ok=x.get('valid_probe') and pair and pair[0]!=pair[1]
   for key,row in x['checks'].items():
    if row['status']=='tested':seen.add(key)
    if row['leads']:flags.add(key)
    if ok and key in seen:separate.add(key)
    if row['leads'] or key in separate:inform.add(key)
  assert seen.isdisjoint(tested) and flags<=seen
  summary=dict(active=b,total=39,done=len(records),old=len(tested),additional=len(seen),covered=len(tested|seen),
    priority_covered=len(priority&(tested|seen)),new_differences=len(flags),old_differences=len(leads),
    discriminates_buggy_reference=len(separate),distinguishes_any_version=len(inform),
    pending_without_extra_test=209-len(tested|seen),aborted=sum('aborted' in v for v in records),
    diagnostics=sum(bool(v['errors']) for v in records),new_correctness_labels=0)
  tmp=R/'review.tmp';tmp.write_text(json.dumps(summary)+'\n');tmp.replace(R/'review-progress.json')
  print(int(time.time()),summary)
  return summary
 for b in todo:
  f=dest/'jobs'/(b+'.json')
  if f.exists():continue
  log(b);t.wait()
  rec=dict(defect=b,n=len(left[b]),checks={},errors=[])
  try:
   with tempfile.TemporaryDirectory(dir=dest) as nm:t.evaluate(left[b],Path(nm),rec)
  except Exception:rec['aborted']=traceback.format_exc()
  save(f,rec)
 summary=log(None)
 assert summary['done']==39
 save(R/'blind-stats.json',summary)
if __name__=='__main__':main()
