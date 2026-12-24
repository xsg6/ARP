"""Confirm all single-region coordinates using actual Defects4J buggy checkouts."""
from method_gate import D,sys,os,re,json,read,save,sha,enforce,guard,dev,B,locate,fcntl,subprocess,time,collections
import tempfile,traceback,signal
from pathlib import Path
def run():
 enforce()
 lock=(D/'checkout.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 p=D/'private-review';dest=p/'checkout';dest.mkdir(mode=0o700,exist_ok=True)
 h=read(D/'eligibility.json')
 assert h['audit_script']==sha(D/'method_gate.py') and h['roster_sha']==sha(p/'methods.json')
 rows=read(p/'methods.json');assert [r['id'] for r in rows]==dev()
 tool=D.parent.parent/'tools/defects4j/framework/bin/defects4j'
 tag=sha(Path(__file__))
 def verify(s,t):
  reg=s['regions'][0]
  with tempfile.TemporaryDirectory(dir=dest) as d:
   root=Path(d)/'buggy'
   proc=subprocess.Popen([tool,'checkout','-p',s['project'],'-v',str(s['bug'])+'b','-w',root],cwd=d,
      stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
   try:out=proc.communicate(timeout=480)[0]
   except subprocess.TimeoutExpired:
    try:os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    proc.wait();raise
   if proc.returncode:raise RuntimeError(out[-500:].decode(errors='replace'))
   f=(root/reg['file']).resolve()
   assert root in f.parents and f.suffix=='.java' and f.is_file()
   text=f.read_bytes().decode(reg['encoding'])
   a,b=reg['start'],reg['stop']
   actual=''.join(text.splitlines(keepends=True)[max(0,a-16):b+16])
   t.update(file_sha=sha(f),context_match=actual.replace('\r\n','\n')==reg['context'].replace('\r\n','\n'))
   t['reason'],t['span']=locate(text,reg)
   if not t['context_match']:t['reason']='context_mismatch'
 n=collections.Counter();cross=collections.Counter();recover=collections.Counter()
 for r in rows:
  b=r['id'];f=B/'new/roster'/(b+'.json')
  assert sha(f)==r['source_digest']
  s=read(f);g=dest/(b+'.json')
  if not g.exists():
   t=dict(id=b,reason=r['reason'],script=tag)
   if len(s.get('regions',[]))==1:
    guard()
    while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>9:
     print('waiting_io',b,flush=True);time.sleep(60);guard()
    try:verify(s,t)
    except Exception:
     t.update(reason='checkout_error',error=traceback.format_exc())
   save(g,t)
  t=read(g);assert t['script']==tag and t['id']==b
  n[t['reason']]+=1;cross[t['reason']+'__'+('both50' if r['original_draws']==[50,50] else 'limited')]+=1
  if r['reason']=='source_mismatch':recover[t['reason']]+=1
  print(sum(n.values()),b,t['reason'],flush=True)
 assert sum(n.values())==70 and sum(recover.values())==20
 data=dict(script=tag,initial=sha(D/'eligibility.json'),confirmed_from='Defects4J buggy checkout, original region and context',
     allocated=70,single_region=44,counts=n,coverage=cross,prior_mismatch_recheck=recover,model_loaded=False,generated=0)
 save(D/'method-check.json',data);print(data)
if __name__=='__main__':run()
