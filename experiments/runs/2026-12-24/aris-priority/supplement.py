"""Additive JXPath probes after 40s Java timeout. Do not overwrite the original run."""
from review import R,up,t,dest,sha,read,save,check
import os,fcntl,traceback,tempfile,time
from pathlib import Path
from cases import P,put
def main():
 os.umask(0o077);check()
 lock=(dest/'short.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 for k,h in read(up/'seal.json')['inputs'].items():assert sha(up/k)==h
 for k,h in read(R/'input-audit.json')['scripts'].items():assert sha(R/k)==h
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 groups=t.inputs()
 saved=dest/'short';saved.mkdir(exist_ok=True,mode=0o700)
 bugs=['JxPath-16','JxPath-12','JxPath-22']
 # Counts and direct child/namespace queries avoid the previous iterator and path stringification.
 for b in bugs:
  put(b,'org.apache.commons.jxpath',[
   'count(/x/node())','count(/x/*)','count(/x/text())','count(/x/comment())',
   'count(/x/a)','count(/x/b)','count(/x/y)','count(/x/y/z)','count(/x/@k)'],'''
   javax.xml.parsers.DocumentBuilderFactory f=javax.xml.parsers.DocumentBuilderFactory.newInstance();
   f.setNamespaceAware(true);
   Object doc=f.newDocumentBuilder().parse(new ByteArrayInputStream(
     "<x k='t'><a/>text<!-- cm --><b/><y xmlns='urn:t'><z xmlns=''/></y></x>".getBytes("UTF-8")));
   v=JXPathContext.newContext(doc).getValue(s);
   ''')
 t.PROBES=P
 hashes={};record={}
 for b in bugs:
  parent=dest/'jobs'/(b+'.json')
  start=time.monotonic()
  while not parent.exists():
   if (R/'blind-stats.json').exists() or time.monotonic()-start>21600:raise RuntimeError('check parent process')
   time.sleep(60)
  hashes[b]=sha(parent)
  bad={k for k,v in read(parent)['checks'].items() if v['status']!='tested'}
  if not bad:continue
  cases=[dict(c,failure='') for c in groups[b] if c['case'] in bad]
  assert len(cases)==len(bad)
  f=saved/parent.name
  if not f.exists():
   rec=dict(defect=b,checks={},errors=[],source=hashes[b],script=sha(Path(__file__)))
   try:
    with tempfile.TemporaryDirectory(dir=dest) as w:t.evaluate(cases,Path(w),rec)
   except Exception:rec['aborted']=traceback.format_exc()
   save(f,rec)
  rec=read(f)
  assert rec['source']==hashes[b] and rec['script']==sha(Path(__file__))
  pair=rec.get('probe')
  record[b]=dict(attempted=len(cases),tested=sum(v['status']=='tested' for v in rec['checks'].values()),
    separates_controls=bool(rec.get('valid_probe') and pair[0]!=pair[1]),
    flags=sum(bool(v['leads']) for v in rec['checks'].values()),errors=len(rec['errors']),aborted='aborted' in rec)
  print(b,record[b],flush=True)
 save(R/'probes.json',dict(supplement=record,parents=hashes,script=sha(Path(__file__)),new_correctness_labels=0))
if __name__=='__main__':main()
