"""Post-failure isolation of the complete registered Cli-8 vector. No relabeling."""
from review import R,up,dest,read,t,check,save,sha
from boundary_review import cases,gate
from boundary_inputs import PROBES
from collections import Counter
from pathlib import Path
import sys,os,tempfile,re,fcntl,subprocess,json,hashlib,base64,traceback,time
B='Cli-8'
work=dest/'cli-isolated'
def digest(x):return hashlib.sha256(x.encode()).hexdigest()
def one():
 cls,src=PROBES[B]
 opening='for(String s:new String[]{'
 a=src.index(opening)+len(opening);z=src.index('}) {',a)
 values=json.loads('['+src[a:z]+']')
 assert len(values)==len(set(values))==13 and src.count(opening)==1
 tool=src[:z+4]+'\n    if (index++ != selected) continue;'+src[z+4:]
 tool=tool.replace(opening,'int index=0, selected=Integer.parseInt(args[0]);\n  '+opening)
 return cls,tool,values
def versions():
 check()
 assert os.nice(0)>=19 and t.available()
 h=read(R/'boundary-seal.json')
 assert all(sha(R/k)==v for k,v in h['manifest'].items()) and h['script']==sha(up/'trial2.py')
 assert sha(R/'boundary-check.json')=='5723752c3d427e606209540964a76618633cc5a68beb7d2c361004b94b1f6cce'
 for k,v in read(up/'seal.json')['inputs'].items():assert sha(up/k)==v
 g=cases()[B];path=dest/'boundary'/(B+'.json');a=read(path)
 assert sha(path)==read(dest/'boundary-observation-digests.json')['jobs'][B]
 assert [x['case'] for x in g]==a['roster'] and len(g)==4
 assert a['probe'][1]==['!error']*2 and not a['valid_probe'] and len(a['errors'])==2
 assert all(x['status']=='no_usable_check' for x in a['checks'].values())
 assert all(x['regions']==g[0]['regions'] and x['reference']==g[0]['reference'] for x in g)
 assert len(g[0]['regions'])==1
 return g
def setup(w,g,tool):
 repo=w/'base'
 def d4(*a):return t.run([t.exe,*a],repo,720).strip().splitlines()[-1]
 gate();t.run([t.exe,'checkout','-p','Cli','-v','8b','-w',repo],w,480)
 t.run([t.exe,'compile'],repo,720)
 cp=':'.join(d4('export','-p',p) for p in ('dir.bin.classes','dir.bin.tests','cp.test'))
 empty=w/'empty';empty.mkdir()
 def compile_file(k,name,text,encoding):
  out=w/k;out.mkdir()
  file=out/name;file.write_bytes(text.encode(encoding))
  t.run(['javac','-J-Xmx768m','-proc:none','-encoding',encoding,'-d',out,'-sourcepath',empty,'-cp',cp,file],repo,150)
  return str(out)
 probe=compile_file('probe','Probe.java',tool,'utf-8')
 reg=g[0]['regions'][0];f=(repo/reg['file']).resolve()
 assert repo in f.parents and f.suffix=='.java'
 lines=f.read_bytes().decode(reg['encoding']).splitlines(keepends=True)
 i,j=reg['start'],reg['stop'];assert '\n'.join(x.rstrip('\r\n') for x in lines[i:j])==reg['original']
 paths={'native':''}
 for k,val in [('rebuilt',reg['original']),('reference',g[0]['reference'][0])]+[(v['case'],v['edit'][0]) for v in g]:
  code=''.join(lines[:i])+''.join(s+'\n' for s in val.splitlines())+''.join(lines[j:])
  assert k in ('reference','rebuilt') or re.fullmatch('[0-9a-f]{20}',k)
  paths[k]=compile_file(k,f.name,code,reg['encoding'])
 return repo,{k:':'.join(filter(None,[probe,v,cp])) for k,v in paths.items()}
def invoke(repo,path,cls,i):
 t.wait()
 cmd=['java','-Xmx96m','-Djava.awt.headless=true','-cp',path,cls,str(i)]
 try:
  v=subprocess.run(cmd,cwd=repo,stdin=subprocess.DEVNULL,capture_output=True,timeout=8)
 except subprocess.TimeoutExpired:
  return {'kind':'timeout'}
 out=v.stdout.decode(errors='replace');err=v.stderr.decode(errors='replace')
 obs=re.findall(r'^OBS=([^|]+)\|$',out,re.M)
 rec={'rc':v.returncode,'stdout':out[-2048:],'stderr':err[-2048:]}
 if 'OutOfMemoryError' in err or 'OutOfMemoryError' in out:kind='memory'
 elif v.returncode:kind='exit'
 elif len(obs)!=1:kind='invalid'
 elif obs[0].startswith('EX:'):
  kind='exception' if obs[0].endswith('Exception') else 'exit'
 else:
  try:
   s=base64.b64decode(obs[0],validate=True).decode('utf8')
   kind='value' if s.startswith('V:') else 'invalid'
  except Exception:kind='invalid'
 if kind in ('exception','value'):rec['answer']=obs[0]
 rec['kind']=kind;return rec
def stable(two):
 if len(two)!=2 or two[0]['kind'] not in ('value','exception'):return
 if two[0].get('answer')==two[1].get('answer'):return two[0]['answer']
def main():
 os.umask(0o077)
 lock=(dest/'cli-isolated.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 g=versions();cls,tool,values=one()
 meta=dict(protocol='separate JVM for each input and repetition',defect=B,cases=len(g),
    iterations=2,heap_mib=96,timeout=8,planned=182,probe_sha=digest(tool),input_sha=[digest(v) for v in values],
    inputs={k:sha(R/k) for k in ['CLI_ISOLATION.md','cli_isolate.py','boundary-seal.json','boundary-check.json',
         'boundary_review.py','boundary_inputs.py','cases.py','review.py']},trial=sha(up/'trial2.py'))
 seal=R/'cli-seal.json'
 if sys.argv[1:]==['seal']:
  save(seal,meta);print('seal',sha(seal),len(g),len(values));return
 assert sys.argv[1:]==['run'] and meta==read(seal) and not (R/'cli-result.json').exists()
 work.mkdir(mode=0o700,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=dest) as w:
  repo,paths=setup(Path(w),g,tool)
  assert len(paths)==7
  counts=Counter();use=[];problems=[];answers={}
  for i in range(len(values)):
   f=work/('%02d.json'%(i+1))
   if not f.exists():
    gate()
    rows={k:[invoke(repo,path,cls,i) for rep in (0,1)] for k,path in paths.items()}
    save(f,dict(index=i+1,seal=sha(seal),records=rows))
   rec=read(f);rows=rec['records'];j=i+1
   assert rec['index']==j and rec['seal']==sha(seal) and set(rows)==set(paths)
   counts.update(d['kind'] for x in rows.values() for d in x)
   ans=answers[j]={k:stable(v) for k,v in rows.items()}
   if not ans['reference'] or ans['reference'].startswith('EX:'):problems.append(j)
   elif ans['native'] and ans['rebuilt']==ans['native']!=ans['reference']:use.append(j)
   print('recorded',j,flush=True)
  valid={v['case'] for v in g if use and all(answers[j][v['case']] for j in use)}
  diff={k for k in valid if any(answers[j][k]!=answers[j]['reference'] for j in use)}
  assert sum(counts.values())==182
  save(R/'cli-result.json',dict(seal=sha(seal),observations=counts,eligible_inputs=use,
   no_normal_reference=problems,cases=4,covered=len(valid),contrasts=len(diff),new_labels=0))
  print('complete',sum(counts.values()),flush=True)
if __name__=='__main__':main()
