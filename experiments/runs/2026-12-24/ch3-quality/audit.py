"""Retrospective aggregate diagnostics. No candidate-level holdout export."""
from pathlib import Path
from collections import Counter,defaultdict
import zipfile,time,json,re,os,sys,hashlib
D=Path(__file__).resolve().parent
X=D.parent/'expanded-validation-20261214'
B=D.parent/'budgeted-repair-20261213'
E=D.parent/'dev-screen-20261215'
P=D/'private'
models=['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']
labels=['Qwen','DeepSeek']
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(f,x,replace=False):
 f.parent.mkdir(exist_ok=True,parents=True)
 data=(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)+'\n').encode()
 if f.exists() and not replace:
  assert data==f.read_bytes(),f.name
  return
 t=f.with_name(f.name+'.part')
 t.write_bytes(data)
 if replace:t.replace(f)
 else:os.link(t,f);t.unlink()
def enforce():
 os.umask(0o077)
 assert __debug__ and os.sched_getaffinity(0)=={35} and os.nice(0)>=18 and os.getenv('CUDA_VISIBLE_DEVICES')==''
 assert sha(E/'e27/sealed.json')=='0442a8fc82006e83b0e5b1e9cc72f3567d7544784e9d5c128d12dca9295713eb'
 assert sha(X/'subjects.jsonl')=='f31c2dd59a81da3f8758b5a73aab5ddfbf850c4bafbc5fdcb9d5d7109e60e035'
 assert sha(X/'blocks.json')=='2846c60facc26c5c8fe8fa26e6ed4d6aad05c1a09eecd1b139b70c38218613e1'
def dev():return sorted(read(E/'e27/sealed.json')['metadata'])
def guard():
 while True:
  q=read(X/'experiment_queue/20261214T103102Z/queue_state.json')
  walls=[q['jobs']['wall-'+k]['status'] for k in '01']
  hist=B/'live/historical/resident/jobs'
  if walls==['completed']*2 or (walls==['pending']*2 and hist.is_dir() and 0<len(list(hist.glob('*.json')))<1500):return
  time.sleep(120)
def first(p):
 if not p.exists():return 'no_log'
 m=re.search(r'\.java:(\d+): (?:error: )?([^\n]{1,220})',p.read_text(errors='replace'))
 if not m:return 'no_java_diagnostic'
 s=m.group(2).strip()
 if s.startswith('illegal character: \\92') or 'illegal character' in s and '\\' in s:return 'illegal_backslash'
 for pattern,name in [
  ('cannot find symbol|does not exist|cannot be resolved','symbol'),
  ('incompatible types|cannot be applied|no suitable|bad operand|non-static|cannot be converted|ambiguous|has private access','type_or_call'),
  ('unreachable statement|missing return|already defined|unreported exception|might not have been initialized','flow_or_redeclare'),
  ('not supported in -source|not supported in source','language_level'),
  ('illegal start|class, interface|orphaned|without |reached end| expected|not a statement|unclosed|illegal character|invalid method declaration|invalid character','syntax')]:
  if re.search(pattern,s):return name
 return 'other'
def main():
 enforce();guard()
 z=X/'publication/replay-20261216/replay.zip'
 assert sha(z)=='733b8dbc75919d9ccc95f2e51ea1fa97f204f5a3a4f290496b81169c39bab93b'
 frozen=json.loads(zipfile.ZipFile(z).read('checks/jobs.json'))
 subjects=[json.loads(s) for s in (X/'subjects.jsonl').read_bytes().splitlines()]
 phases={'development':dev(),'holdout':sorted(s['id'] for s in subjects if s['phase']=='independent')}
 assert [len(x) for x in phases.values()]==[70,323]
 which={b:k for k,ids in phases.items() for b in ids}
 out={};pairs=defaultdict(dict)
 for i,model in enumerate(models):
  root=X/'pools'/model; pool=defaultdict(list)
  for j,bs in enumerate(read(X/'blocks.json')):
   if not set(bs)&which.keys():continue
   p=root/'validated'/f'{j}.jsonl'
   assert sha(p)==frozen[f'validate-{i}-{j}']['sha256']
   for line in p.read_bytes().splitlines():
    r=json.loads(line)
    if r['defect'] in which:pool[r['defect']].append(r)
  for ph,ids in phases.items():
   guard()
   s=Counter();causes=Counter();parses=Counter();by=defaultdict(Counter)
   for b in ids:
    obj=read(root/'generation'/(b+'.json'));rows=pool[b]
    assert sorted(r['id'] for r in rows)==sorted(obj['ids'])
    s['allocated']+=1;s['draws']+=obj['draws'];s['unique']+=len(rows)
    s[obj['status']]+=1;parses.update(obj.get('counts',{}))
    if not rows:continue
    s['nonempty']+=1
    reg=read(root/'spool'/(rows[0]['id']+'.json'))['regions']
    key='insertion' if any(not r['original'] for r in reg) else 'single' if len(reg)==1 else 'multi'
    t=by[key];t['pools']+=1;t['n']+=len(rows)
    ncomp=npass=nref=0
    for r in rows:
     status=r['status'];s[status]+=1;t[status]+=1
     if status=='compile_failed':
      cat=first(root/'validation-logs'/r['id']/str(r['attempts'])/'compile.log')
      causes[cat]+=1
     if status in ('passed','test_timeout','test_harness_error','tests_failed'):ncomp+=1
     if status=='passed':npass+=1
     if r['correct']==1:assert status=='passed';nref+=1
    s['reference_patches']+=nref;s['any_reference']+=bool(nref);s['any_pass']+=bool(npass)
    s['any_compile']+=bool(ncomp);s['compiled']+=ncomp
    pairs[ph,b][i]=(len(rows),ncomp,npass,nref)
   assert sum(parses.values())==s['draws']
   assert s['unique']==([1509,1264] if ph=='development' else [7014,5158])[i]
   assert sum(causes.values())==s['compile_failed']
   s['duplicate']=parses['parsed']-s['unique']
   out.setdefault(ph,{})[labels[i]]=dict(total=s,failures=causes,structure=by,parse=parses)
   print(ph,labels[i],s['unique'],s['any_pass'],s['any_reference'])
 for ph in phases:
  d=Counter()
  for (part,b),v in pairs.items():
   if part!=ph or len(v)<2:continue
   d['both_nonempty']+=1
   for j,key in enumerate(['compile','pass','reference'],1):
    a,bv=[bool(v[i][j]) for i in [0,1]]
    d[key+('_both' if a and bv else '_qwen' if a else '_deepseek' if bv else '_neither')]+=1
  out[ph]['paired']=d
 save(D/'audit.json',out)
if __name__=='__main__':main()
