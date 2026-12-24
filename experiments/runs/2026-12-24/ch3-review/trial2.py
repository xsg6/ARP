"""Blind, checkpointed supplemental checks in isolated Defects4J checkouts."""
from prepare import D,P,X,read,save,raw,sha,check,Path
from probes import PROBES,MARKER
import collections,os,signal,subprocess,re,tempfile,fcntl,time,traceback,sys,shutil
exe=D.parent.parent/'tools/defects4j/framework/bin/defects4j'
resident=D.parent/'budgeted-repair-20261213/live/historical/resident/jobs'
q=X/'experiment_queue/20261214T103102Z/queue_state.json'
def available():
 if not resident.is_dir():return False
 try:
  a=read(q);jobs=a.get('jobs',a)
  walls=[jobs[k]['status'] for k in ('wall-0','wall-1')]
  return walls==['completed']*2 or ('running' not in walls and len(list(resident.glob('*.json')))<1500)
 except Exception:return False
def wait():
 while not available() or shutil.disk_usage(P).free<6*1024**3:
  print('paused for original timing queue or free space',int(time.time()))
  time.sleep(180)
def run(cmd,cwd,t=90):
 wait()
 with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
  p=subprocess.Popen(list(map(str,cmd)),cwd=cwd,stdout=out,stderr=err,stdin=subprocess.DEVNULL,start_new_session=True)
  try:p.wait(timeout=t);rc=p.returncode
  except subprocess.TimeoutExpired:
   try:os.killpg(p.pid,signal.SIGKILL)
   except ProcessLookupError:pass
   p.wait();rc=-1
  def get(fp):
   fp.seek(max(0,fp.tell()-65536))
   return fp.read().decode(errors='replace')
  msg,other=get(out),get(err)
  if rc:raise RuntimeError(str((cmd[:2],rc,msg[-850:],other[-1250:])))
  return msg
def changes(src,method):
 # Conservative single-line literals in the trigger body. Reject comments/assertion lines.
 decl=re.search(r'\bvoid\s+'+re.escape(method)+r'\s*\(\s*\)\s*(?:throws\s+[\w.,\s]+)?\s*\{',src)
 if not decl:return
 depth=1
 for m in re.compile(r'/\*.*?\*/|//[^\r\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]|(?<![\w.-])\d{1,3}(?![\w.])',re.S).finditer(src,decl.end()):
  v=m[0]
  if v=='{':depth+=1
  if v=='}':depth-=1
  if not depth:return
  prefix=src[src.rfind('\n',0,m.start())+1:m.start()]
  if re.search(r'assert|expect|fail\s*\(|throw |timeout|sleep|while\s*\(|for\s*\(|\bcase\b',prefix,re.I):continue
  if re.fullmatch(r'"[a-zA-Z0-9 ._-]{0,40}"',v):
   opts=[v[:-1]+'x"','" '+v[1:-1]+' "']
  elif v.isdigit() and int(v)<=100:
   opts=[str(int(v)+1),str(max(0,int(v)-1))]
  else:continue
  for item in opts:
   if item!=v:yield src[:m.start()]+item+src[m.end():],(m.start(),v,item)
def evaluate(cases,w,rec):
 c=cases[0];b=c['defect'];proj,num=b.split('-');repo=w/'base'
 def d4(*args):return run([exe,*args],repo,720).strip()
 run([exe,'checkout','-p',proj,'-v',num+'b','-w',repo],w,480)
 d4('compile')
 def export(name):return d4('export','-p',name).splitlines()[-1].strip()
 cp=':'.join(export(p) for p in ('dir.bin.classes','dir.bin.tests','cp.test'))
 empty=w/'empty';empty.mkdir()
 def compile_(name,src,enc='utf-8'):
  root=w/name;out=root/'bin';out.mkdir(parents=True);files=[]
  for i,(key,val) in enumerate(src.items()):
   p=root/str(i)/Path(key).name;p.parent.mkdir()
   p.write_bytes(val.encode(enc));files.append(p)
  run(['javac','-J-Xmx768m','-proc:none','-encoding',enc,'-d',out,'-sourcepath',empty,'-cp',cp,*files],repo,150)
  return str(out)
 def overlay(k,edits):
  assert len(edits)==len(c['regions'])
  by=collections.defaultdict(list);sources={}
  for reg,s in zip(c['regions'],edits):by[reg['file']].append((reg,s))
  enc,={r['encoding'] for r in c['regions']}
  for f,mods in by.items():
   p=(repo/f).resolve();assert repo in p.parents and p.suffix=='.java'
   lines=p.read_bytes().decode(enc).splitlines(keepends=True)
   for r,s in sorted(mods,key=lambda z:z[0]['start'],reverse=True):
    i,j=r['start'],r['stop']
    assert '\n'.join(a.rstrip('\r\n') for a in lines[i:j])==r['original'],('mismatch',f,i,j)
    lines[i:j]=[v+'\n' for v in s.splitlines()]
   sources[f]=''.join(lines)
  return compile_(k,sources,enc)
 def twice(ov,tool,args,marker):
  vals=[]
  for i in range(2):
   try:
    msg=run(['java','-Xmx768m','-Djava.awt.headless=true','-cp',':'.join(filter(None,[tool,ov,cp])),*args],repo,40)
    v=re.findall('^'+marker+'=(.*)$',msg,re.M)
    vals.append(v[0] if len(v)==1 else '!missing')
   except Exception as ex:vals.append('!error');rec['errors'].append(str(ex)[-510:])
  return vals
 ref=overlay('reference',c['reference'])
 probes=[];tests=[]
 if b in PROBES:
  try:
   cls,code=PROBES[b];tool=compile_('probe',{'Probe.java':code})
   base=twice('',tool,[cls],'OBS');fixed=twice(ref,tool,[cls],'OBS')
   rec['probe']=[base,fixed]
   if stable(base) and stable(fixed):probes.append((tool,cls,fixed))
  except Exception as e:rec['errors'].append('probe '+str(e))
 m=re.search(r'^--- ([\w.$]+)::(\w+)\s*$',c['failure'],re.M)
 if m:
  try:
   cls,method=m.groups()
   marker=compile_('marker',{'Marker.java':MARKER})
   args=['Marker',cls,method]
   base=twice('',marker,args,'RESULT');fixed=twice(ref,marker,args,'RESULT')
   rec['trigger']=[base,fixed]
   if stable(base) and base[0].startswith('fail:') and fixed==['pass']*2:
    f=repo/export('dir.src.tests')/(cls.split('$')[0].replace('.','/')+'.java')
    try:enc='utf-8';src=f.read_bytes().decode(enc)
    except UnicodeDecodeError:enc='iso-8859-1';src=f.read_bytes().decode(enc)
    import itertools
    for index,(mut,meta) in enumerate(itertools.islice(changes(src,method),2)):
     trace=dict(change=meta,mutant=sha(mut.encode(enc)));rec.setdefault('variants',[]).append(trace)
     try:
      tool=compile_('mut'+str(index),{f.name:mut},enc)+':'+marker
      trace['reference']=twice(ref,tool,args,'RESULT')
      if trace['reference']==['pass']*2:tests.append((str(index),tool,args))
     except Exception as e:rec['errors'].append('variant '+str(e))
  except Exception as e:rec['errors'].append('trigger '+str(e))
 rec['valid_variants']=len(tests);rec['valid_probe']=bool(probes)
 for case in cases:
  assert case['regions']==c['regions'] and case['reference']==c['reference']
  key=case['case'];row=rec['checks'][key]={'leads':[]}
  if not probes and not tests:
   row['status']='no_usable_check';continue
  try:
   ov=overlay('c'+key,case['edit']);row['status']='tested'
   for tool,cls,fixed in probes:
    out=twice(ov,tool,[cls],'OBS');row['output']=out
    if not stable(out):row['status']='unstable_or_tool'
    elif out!=fixed:row['leads'].append('interface_difference')
   for index,tool,args in tests:
    v=twice(ov,tool,args,'RESULT');row['variant_'+index]=v
    if stable(v) and v[0].startswith('fail:'):row['leads'].append('variant_'+index)
    elif v!=['pass']*2:row['status']='unstable_or_tool'
  except Exception as e:row.update(status='tool_error',error=str(e))
def stable(pair):return pair[0]==pair[1] and not pair[0].startswith('!')
def inputs():
 cases={k:read(P/'blind'/(k+'.json')) for k in read(P/'codes.json')}
 assert sha(raw(cases))==read(D/'coverage.json')['blind_digest']
 groups=collections.defaultdict(list)
 for case in cases.values():groups[case['defect']].append(case)
 assert len(groups)==57 and len(cases)==209
 return groups
def main():
 os.umask(0o077)
 lock=(P/'worker.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 check();assert exe.exists()
 groups=inputs()
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 stamp={k:sha((D/k).read_bytes()) for k in ('PLAN.md','coverage.json','prepare.py','probes.py',Path(__file__).name)}
 save(D/'seal.json',dict(inputs=stamp,defects=57,unique=209,cpu=35,gpu=False))
 scratch=P/'scratch';scratch.mkdir(exist_ok=True)
 E=P/'evidence';E.mkdir(exist_ok=True)
 def snapshot(active):
  records=[read(p) for p in E.glob('*.json')]
  rows=[v for t in records for v in t['checks'].values()]
  status=collections.Counter(v['status'] for v in rows)
  s=dict(active=active,checkpointed=len(records),total=57,unique_accounted=sum(t['n'] for t in records),aborted_defects=sum('aborted' in t for t in records),with_diagnostics=sum(bool(t['errors']) for t in records),stable_probes=sum(bool(t.get('valid_probe')) for t in records),stable_variants=sum(t.get('valid_variants',0) for t in records),cases=dict(status),difference_leads=sum(bool(v['leads']) for v in rows),new_labels=0)
  tmp=D/'progress.tmp';tmp.write_bytes(raw(s)+b'\n');tmp.replace(D/'progress.json')
  print(int(time.time()),s)
  return s
 for b,cases in sorted(groups.items(),key=lambda kv:(kv[0] not in PROBES,-len(kv[1]),kv[0])):
  f=E/(b+'.json')
  if f.exists():continue
  snapshot(b);wait()
  rec=dict(defect=b,n=len(cases),checks={},errors=[])
  try:
   with tempfile.TemporaryDirectory(dir=scratch) as t:evaluate(cases,Path(t),rec)
  except Exception:rec['aborted']=traceback.format_exc()
  save(f,rec)
 s=snapshot(None)
 assert s['checkpointed']==57 and s['unique_accounted']==209
 save(D/'finish.json',s)
if __name__=='__main__':main()
