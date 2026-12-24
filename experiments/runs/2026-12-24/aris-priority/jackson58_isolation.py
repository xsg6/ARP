"""Independent JVM per version, input, mode and repetition. Preserve private evidence."""
from jackson58 import input_group,check,gate,read,save,sha,t,dest,R,up
from pathlib import Path
import os,sys,json,fcntl,tempfile,hashlib,base64,subprocess,re,traceback,time
from collections import Counter
work=dest/'jd58-isolated'
modes=['plain','observed','plain','observed']
def adapter():
 source=(R/'Probe.java').read_text(encoding='utf8')
 i=source.index('    private static void observe(')
 j=source.index('        StringBuilder out = new StringBuilder();',i)
 change="""    private static int at=0, selected;
    private static boolean watch;
    private static void observe(StringBuilder out, Class<?> type, String input) {
        if (++at!=selected) return;
        Monitor m=watch ? new Monitor(type) : null;
        String result=read(type,input,m);
        out.append(encode(result)).append(',').append(watch ? m.trace() : "plain");
    }
    public static void main(String[] argv) {
        selected=Integer.parseInt(argv[0]);
        watch="observed".equals(argv[1]);
"""
 body=source[:i]+change+source[j:]
 assert body.count('observe(out,type,')==2 and 'String plain = read(' not in body
 return body
def metadata():
 assert sha(R/'jackson58-verified.json')=='8afd6016b52de8e07df6817bd046db5a166e529b8b8fb00f5b957793886495a4'
 prior=read(R/'jackson58-seal.json')
 assert all(sha(R/k)==v for k,v in prior['manifest'].items())
 assert sha(up/'trial2.py')==prior['trial']
 return dict(version_count=21,inputs=14,modes=modes,combinations=294,planned=1176,
  cpu=35,nice=19,gpu=False,heap_mib=768,seconds=40,
  probe_sha=hashlib.sha256(adapter().encode()).hexdigest(),
  parents={k:sha(R/k) for k in ['JACKSON58_ISOLATION.md','jackson58_isolation.py','jackson58-seal.json',
     'jackson58-result.json','jackson58-verified.json','jackson58_verify.py','jackson58.py','Probe.java']})
def build(root,g):
 repo=root/'base';guard=gate
 guard()
 t.run([t.exe,'checkout','-p','JacksonDatabind','-v','58b','-w',repo],root,480)
 t.run([t.exe,'compile'],repo,720)
 def export(k):return t.run([t.exe,'export','-p',k],repo,720).strip().splitlines()[-1]
 cp=':'.join(export(k) for k in ('dir.bin.classes','dir.bin.tests','cp.test'))
 empty=root/'empty';empty.mkdir()
 def compile_(k,name,txt,encoding):
  folder=root/k;folder.mkdir();src=folder/name
  src.write_bytes(txt.encode(encoding))
  t.run(['javac','-J-Xmx768m','-proc:none','-encoding',encoding,'-d',folder,'-sourcepath',empty,'-cp',cp,src],repo,150)
  return str(folder)
 probe=compile_('probe','Probe.java',adapter(),'utf-8')
 reg,=g[0]['regions'];f=(repo/reg['file']).resolve()
 assert repo in f.parents and f.name=='BeanDeserializerFactory.java'
 lines=f.read_bytes().decode(reg['encoding']).splitlines(keepends=True)
 i,j=reg['start'],reg['stop']
 assert '\n'.join(s.rstrip('\r\n') for s in lines[i:j])==reg['original']
 paths={'native':''}
 for x,edit in [('rebuilt',reg['original']),('reference',g[0]['reference'][0])]+[(v['case'],v['edit'][0]) for v in g]:
  assert x in ('reference','rebuilt') or re.fullmatch('[0-9a-f]{20}',x)
  src=''.join(lines[:i])+''.join(v+'\n' for v in edit.splitlines())+''.join(lines[j:])
  paths[x]=compile_(x,f.name,src,reg['encoding'])
 return repo,{k:':'.join(filter(None,[probe,v,cp])) for k,v in paths.items()}
def run_one(repo,classpath,i,mode):
 t.wait()
 cmd=['java','-Xmx768m','-Djava.awt.headless=true','-cp',classpath,'com.fasterxml.jackson.databind.Probe',str(i),mode]
 try:p=subprocess.run(cmd,cwd=repo,stdin=subprocess.DEVNULL,capture_output=True,timeout=40)
 except subprocess.TimeoutExpired:return {'mode':mode,'status':'timeout'}
 raw=p.stdout.decode(errors='replace');err=p.stderr.decode(errors='replace')
 lines=[v[4:] for v in raw.splitlines() if v.startswith('OBS=')]
 rec=dict(mode=mode,rc=p.returncode,stdout=raw[-4096:],stderr=err[-4096:])
 if p.returncode:rec['status']='exit'
 elif len(lines)!=1 or lines[0].count(',')!=1:rec['status']='invalid'
 else:
  encoded,trace=lines[0].split(',')
  try:
   result=base64.b64decode(encoded,validate=True).decode()
   assert result.startswith(('OK:','EX:'))
   assert trace in (['plain'] if mode=='plain' else ['00','01','10','11','none','multiple'])
   rec.update(status='observed',value=result,trace=trace)
  except Exception:rec['status']='invalid'
 return rec
def summarize(rows):
 outcomes=Counter(r['status'] for row in rows for r in row)
 if any(r['status']!='observed' for row in rows for r in row):return None,outcomes
 vals=[]
 for row in rows:
  a,b,c,d=[(r['value'],r['trace']) for r in row]
  if a!=c or b!=d:return None,outcomes
  vals.append((a[0],b[0],b[1]))
 return vals,outcomes
def report(allrows,pin):
 freq=Counter();v=[]
 for rows in allrows:
  measured,counts=summarize(rows);freq.update(counts);v.append(measured)
 assert len(v)==21 and sum(freq.values())==1176
 a,b,f=v[:3];cases=v[3:]
 out=dict(seal=pin,statuses=freq,stable_candidates=sum(k is not None for k in cases),new_labels=0,
  stable_controls=bool(a and a==b and f),cases=18,combinations=294)
 if not out['stable_controls']:return out
 clean=lambda x:x[0]==x[1]
 valid=[i for i in range(14) if clean(a[i]) and clean(f[i]) and f[i][0].startswith('OK:')]
 split=[i for i in valid if a[i][0]!=f[i][0]]
 trac=[i for i in valid if i<8 and i not in split and len(a[i][2])==len(f[i][2])==2
       and a[i][2][0]==f[i][2][0] and a[i][2]!=f[i][2]]
 counts=Counter()
 for candidate in cases:
  if not candidate:counts['unavailable']+=1;continue
  if any(not clean(x) for x in candidate):counts['mode_changes']+=1
  d=[i for i in valid if clean(candidate[i]) and candidate[i][0]!=f[i][0]]
  if d:counts['leads']+=1;counts['delta_pairs']+=len(d)
  if split and all(clean(candidate[i]) for i in split):counts['api_coverage']+=1
  if not trac or any(not clean(candidate[i]) or len(candidate[i][2])!=2 for i in trac):counts['uncovered']+=1
  elif all(candidate[i][2]==a[i][2] for i in trac):counts['original']+=1
  elif all(candidate[i][2]==f[i][2] for i in trac):counts['reference']+=1
  else:counts['other']+=1
 return dict(out,public=[i+1 for i in valid],split=[i+1 for i in split],mechanism=[i+1 for i in trac],counts=counts)
def main():
 os.umask(0o077);check()
 lock=(dest/'jd58-isolated.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 g=input_group();meta=metadata();seal=R/'jd58-isolated-seal.json'
 assert sha(dest/'jackson58.json')==read(dest/'jackson58-observation-digests.json')['job']
 assert [v['case'] for v in g]==read(dest/'jackson58.json')['roster']
 if sys.argv[1:]==['seal']:
  save(seal,meta);print('ready',sha(seal));return
 assert sys.argv[1:]==['run'] and read(seal)==meta and not (R/'jd58-isolated-result.json').exists()
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 work.mkdir(mode=0o700,exist_ok=True)
 pin=sha(seal);jobs=sorted(work.glob('*.json'))
 assert [p.name for p in jobs]==['%03d.json'%i for i in range(1,len(jobs)+1)]
 with tempfile.TemporaryDirectory(dir=dest) as w:
  print('start',len(jobs),flush=True)
  repo,paths=build(Path(w),g)
  assert len(paths)==21
  matrix=[]
  for n,(k,cp) in enumerate(paths.items()):
   rows=[]
   for i in range(1,15):
    j=n*14+i;f=work/('%03d.json'%j)
    if not f.exists():
     gate()
     save(f,dict(seal=pin,index=j,version=k,input=i,rows=[run_one(repo,cp,i,mode) for mode in modes]))
    rec=read(f)
    assert rec['seal']==pin and rec['index']==j and rec['version']==k and rec['input']==i
    assert [a['mode'] for a in rec['rows']]==modes
    rows.append(rec['rows'])
   matrix.append(rows)
   print('completed version',n+1,flush=True)
  assert len(list(work.glob('*.json')))==294
  save(R/'jd58-isolated-result.json',report(matrix,pin))
  print('finished',len(matrix),flush=True)
if __name__=='__main__':main()
