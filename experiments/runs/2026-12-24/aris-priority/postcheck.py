"""Independent consistency and coverage checks after sealed producers finish."""
import os,sys,json,fcntl,time,traceback,hashlib,textwrap
from pathlib import Path
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent
Q=D.parent/'ch3-quality-20261224'
R=D.parent/'ch3-review-20261224'
sys.path.insert(0,str(Q))
from audit import read,save,sha,X,B,P,models,labels,enforce,guard,dev
def norm(x):return textwrap.dedent(x.replace('\r\n','\n')).strip('\n')
def quality():
 h=read(Q/'manifest.json');seal=read(Q/'end.json')
 assert seal['jobs']==h['new']==505
 assert seal['paired']==sha(Q/'paired.json')
 assert seal['seal']==sha(Q/'manifest.json')==read(Q/'start.json')['seal']
 assert sha(P/'groups.json')==h['groups_sha'] and sha(P/'new.json')==h['jobs_sha']
 for f,d in h['inputs'].items():assert sha(Q/f)==d
 sets=defaultdict(set);values=defaultdict(Counter);rows=read(P/'groups.json')
 todo=read(P/'new.json');items={(t['i'],t['k2']):t for t in todo}
 assert len(items)==505 and {(i,f.stem) for i in (0,1) for f in (P/'jobs'/str(i)).glob('*.json')}==set(items)
 assert len(rows)==140 and {(r['i'],r['defect']) for r in rows}=={(i,b) for b in dev() for i in (0,1)}
 status=Counter();seen=set();records=[]
 for row in rows:
  i=row['i'];b=row['defect'];name=labels[i];root=X/'pools'/models[i]
  for side,attr in [('old','before'),('after','after')]:
   ids=row[side];assert len(ids)==len(set(ids))
   metrics=Counter()
   for k in ids:
    key=(i,k)
    if key in items:
     assert side=='after' and items[key]['b']==b
     outcome=read(P/'jobs'/str(i)/(k+'.json'));edit=items[key]['replacements'];seen.add(key)
     status[outcome['status']]+=1
    else:
     outcome=read(root/'evidence'/(k+'.json'));edit=read(root/'spool'/(k+'.json'))['replacements']
    assert outcome['id']==k and hashlib.sha256(json.dumps([b,edit],ensure_ascii=True).encode()).hexdigest()==k
    tag=outcome['status'];metrics['n']+=1;metrics['status_'+tag]+=1
    if tag in ('passed','tests_failed','test_harness_error','test_timeout'):metrics['compiled']+=1
    if tag=='passed':
     metrics['passing']+=1
     ref=read(B/'new/references'/(b+'.json'))['replacements']
     if list(map(norm,edit))==list(map(norm,ref)):metrics['reference_match']+=1
   values[name,attr].update(metrics)
   for k in ('compiled','passing','reference_match'):
    if metrics[k]:sets[name,attr,k].add(b)
   records.append(dict(index=dev().index(b),source=name,arm=attr,stats=metrics))
 assert set(items)==seen and status==Counter(read(Q/'progress.json')['counts'])
 summary=read(Q/'paired.json');changes={}
 for name in [*labels,'union']:
  changes[name]={}
  for k in ('compiled','passing','reference_match'):
   for arm in ('before','after'):
    if name=='union':sets[name,arm,k]=set.union(*(sets[m,arm,k] for m in labels))
    else:
     vals=values[name,arm];vals['bugs_'+k]=len(sets[name,arm,k])
     ref=summary[name][arm]
     assert vals[k]==ref[k] and len(sets[name,arm,k])==ref['bugs_'+k]
   a=sets[name,'before',k];b=sets[name,'after',k]
   changes[name][k]=dict(before=len(a),after=len(b),gained=len(b-a),lost=len(a-b),same=70-len(a^b))
   if name!='union':
    for kind in ['gained','lost','same']:
     assert summary[name]['delta'].get(k+'_'+kind,0)==changes[name][k][kind]
 for (name,arm),v in values.items():
  assert all(v[k]==summary[name][arm].get(k,0) for k in set(v)|set(summary[name][arm]))
 save(D/'private-review'/'quality-by-defect.json',records)
 save(D/'checks.json',dict(script=sha(Path(__file__)),seal=seal,records=len(records),source_status=status,coverage=changes))
def blind():
 m=read(R/'private/map.json')
 assert len(m)==219
 ids={v['case'] for v in m};assert len(ids)==209
 todo={x['case'] for x in read(P/'uncovered-A.json')};assert len(todo)==160
 seen=set();flags=set();control=set();failed=set();marks={}
 for dir_ in (R/'private/evidence',R/'private/compat',D/'private-review/jobs',D/'private-review/short'):
  for f in sorted(dir_.glob('*.json')):
   rec=read(f);pair=rec.get('probe')
   marks[str(f.relative_to(D.parent))]=sha(f)
   for k,v in rec['checks'].items():
    assert k in ids
    if v['status']=='tested':
     seen.add(k)
     if v.get('leads'):flags.add(k)
     if rec.get('valid_probe') and pair and pair[0]!=pair[1]:control.add(k)
    else:failed.add(k)
 assert len(list((D/'private-review/jobs').glob('*.json')))==39
 assert (seen|failed)==ids
 stats=read(D/'blind-stats.json')
 assert len(seen)>=stats['covered']>=97
 assert len(flags)>=stats['old_differences']+stats['new_differences']
 save(D/'private-review'/'blind-summary.json',dict(marks=marks,flags=sorted(flags),untested=sorted(ids-seen),checked=sorted(seen)))
 save(D/'evidence.json',dict(script=sha(Path(__file__)),initial=sha(D/'blind-stats.json'),supplement=sha(D/'probes.json'),
  records=len(m),covered_records=sum(t['case'] in seen for t in m),unique=len(ids),tested=len(seen),pending=len(ids-seen),
  defects=len({t['defect'] for t in m}),complete_defects=len({t['defect'] for t in m}-{t['defect'] for t in m if t['case'] not in seen}),
  high_priority_checked=len(todo&seen),reference_differences=len(flags),api_controls_distinguished=len(control),
  new_correctness_labels=0))
if __name__=='__main__':
 enforce()
 lock=(D/'post.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 jobs=[('checks.json',[Q/'end.json'],quality),('evidence.json',[D/'blind-stats.json',D/'probes.json'],blind)]
 t=time.monotonic();failed=set()
 while time.monotonic()-t<48*3600:
  for name,needs,fn in jobs:
   if name in failed or (D/name).exists() or not all(p.exists() for p in needs):continue
   try:
    guard();fn();print('verified',name,sha(D/name),flush=True)
   except Exception:
    traceback.print_exc();failed.add(name)
  if all((D/n).exists() or n in failed for n,_,_ in jobs):break
  time.sleep(45)
 if not all((D/n).exists() for n,_,_ in jobs):raise RuntimeError('inspect logs and parent jobs')
