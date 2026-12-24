"""Retry only JUnit marker classpath incompatibility. Preserve original controls."""
from controls import *
MARKER="""import junit.framework.*;
public class Marker {
 public static void main(String[] a) throws Exception {
  Class<?> c=Class.forName(a[0]);
  if(!TestCase.class.isAssignableFrom(c) ||
     !c.getMethod(a[1]).getReturnType().equals(Void.TYPE)) {
   System.out.println("RESULT=skip");return;
  }
  TestCase test;
  try {test=(TestCase)c.getConstructor().newInstance();test.setName(a[1]);}
  catch(NoSuchMethodException ignored) {test=(TestCase)c.getConstructor(String.class).newInstance(a[1]);}
  TestResult r=new TestResult();
  test.run(r);
  if(r.runCount()!=1 || r.failureCount()+r.errorCount()>1) {System.out.println("RESULT=skip");return;}
  if(r.wasSuccessful()) {System.out.println("RESULT=pass");return;}
  TestFailure f=(TestFailure)(r.errorCount()==1?r.errors():r.failures()).nextElement();
  Throwable e=f.thrownException();
  if(e instanceof LinkageError || e instanceof VirtualMachineError) {System.out.println("RESULT=error");return;}
  System.out.println("RESULT=fail:"+e.getClass().getName());
 }
}"""
def legacy():
 os.umask(0o077);check()
 lock=(dest/'legacy.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 for k,h in read(up/'seal.json')['inputs'].items():assert sha(up/k)==h
 assert sha(R/'controls.py')==read(R/'controls-plan.json')['script']
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 t.changes=additional;t.PROBES={};t.MARKER=MARKER
 groups=t.inputs();output=dest/'legacy';output.mkdir(mode=0o700,exist_ok=True)
 script=sha(Path(__file__));seen={};start=time.monotonic()
 while True:
  done=(R/'controls-result.json').exists()
  for f in sorted((dest/'controls').glob('*.json')):
   bug=f.stem;rec=read(f)
   if bug in seen:continue
   if not any('Marker.java' in msg and 'org.junit.runner' in msg and 'javac' in msg for msg in rec['errors']):continue
   cs=[c for c in groups[bug] if c['case'] in rec['checks']]
   assert cs and all(rec['checks'][c['case']]['status']=='no_usable_check' for c in cs)
   path=output/f.name
   if not path.exists():
    t.wait()
    while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>9:time.sleep(90);t.wait()
    base=dict(cs[0],case='BUGBASE',edit=[x['original'] for x in cs[0]['regions']])
    rec=dict(defect=bug,checks={},errors=[],script=script,parent=sha(f))
    try:
     with tempfile.TemporaryDirectory(dir=dest) as tmp:t.evaluate([base]+cs,Path(tmp),rec)
    except Exception:rec['aborted']=traceback.format_exc()
    save(path,rec)
   a=read(path)
   assert a['parent']==sha(f) and a['script']==script
   keys=[k for k,v in a['checks'].get('BUGBASE',{}).items() if k.startswith('variant_') and t.stable(v) and v[0].startswith('fail:')]
   valid=flags=0
   for c in cs:
    row=a['checks'].get(c['case'],{});out=[row[k] for k in keys if k in row and t.stable(row[k])]
    valid+=bool(out);flags+=any(v[0].startswith('fail:') for v in out)
   pair=a.get('trigger')
   seen[bug]=dict(cases=len(cs),tested=valid,flags=flags,errors=len(a['errors']),aborted='aborted' in a,
    stable_trigger=bool(pair and t.stable(pair[0]) and pair[0][0].startswith('fail:') and pair[1]==['pass']*2))
   print(bug,seen[bug],flush=True)
  if done:break
  if time.monotonic()-start>21600:raise RuntimeError('inspect original run')
  time.sleep(45)
 save(R/'legacy-result.json',dict(script=script,summary=seen,parent=sha(R/'controls-result.json'),new_labels=0))
if __name__=='__main__':legacy()
