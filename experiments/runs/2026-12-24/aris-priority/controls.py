"""Extra trigger variants for cases lacking a discriminating API or a usable variant.
Retain a variant only when the buggy overlay fails twice and the reference passes twice.
All observable differences require independent review. This does not relabel any patch.
"""
from review import t,R,up,dest,check,save,sha,read
import collections,hashlib,json,tempfile,re,os,fcntl,time,traceback
from pathlib import Path
base_changes=t.changes
def additional(src,method):
 seen=set()
 # The previous study used the first two mutations from the original generator.
 original=list(base_changes(src,method))
 for val,_ in original[:2]:seen.add(val)
 # Find basic input literals inside this exact method. Preserve paths, class names and test oracles.
 m=re.search(r'\bvoid\s+'+re.escape(method)+r'\s*\(\s*\)\s*(?:throws\s+[\w.,\s]+)?\s*\{',src)
 if not m:return
 candidates=[];depth=1
 pattern=re.compile(r'/\*.*?\*/|//[^\r\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]',re.S)
 for k in pattern.finditer(src,m.end()):
  s=k[0]
  if s=='{':depth+=1
  if s=='}':depth-=1
  if not depth:break
  if not s.startswith('"') or len(s)>300:continue
  line=src[src.rfind('\n',0,k.start())+1:src.find('\n',k.end())]
  if re.search(r'assert|expect|throw|fail\s*\(|while\s*\(|\bfor\s*\(|sleep|timeout|file|class\.|system\.|url|http|jdbc|exec|socket|runtime|process|loader|reference',line,re.I):continue
  body=s[1:-1]
  if not body or '..' in body or '://' in body:continue
  structured=body.lstrip().startswith(('{','[','<'))
  if structured and body.rstrip().endswith(('}',']','>')):
   values=[' '+body,body+' ']
  elif re.fullmatch(r'[a-zA-Z0-9 _-]{1,40}',body):
   values=[body+'Z',body+'00']
  else:continue
  pair=[]
  for value in values:
   out=src[:k.start()]+'"'+value+'"'+src[k.end():]
   if out in seen:continue
   seen.add(out);pair.append((out,dict(offset=k.start(),input_sha=hashlib.sha256(value.encode()).hexdigest())))
  if pair:candidates.append((not structured,k.start(),pair))
 for i in range(2):
  for _,_,pair in sorted(candidates):
   if len(pair)>i:yield pair[i]
def main():
 os.umask(0o077);check()
 lock=(dest/'controls.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 for k,h in read(up/'seal.json')['inputs'].items():assert sha(up/k)==h
 assert sha(R/'evidence.json')==read(R/'packet-audit.json')['source']
 os.environ.update(TZ='America/Los_Angeles',JAVA_TOOL_OPTIONS='-Djava.awt.headless=true',LC_ALL='C.UTF-8')
 cases=read(dest/'packet-A.json')
 weak={v['case'] for v in cases if not any(row.get('variants') or row.get('control')!=row.get('reference') for row in v['observations'])}
 assert len(weak)==54
 groups={b:[c for c in cs if c['case'] in weak] for b,cs in t.inputs().items()}
 groups={b:cs for b,cs in groups.items() if cs}
 assert len(groups)==17 and sum(map(len,groups.values()))==54
 t.changes=additional;t.PROBES={}
 t.MARKER=t.MARKER.replace('!a[1].equals(f.getDescription().getMethodName())','!f.getDescription().getDisplayName().startsWith(a[1]+"(")')
 assert 'getMethodName' not in t.MARKER
 jobs=dest/'controls';jobs.mkdir(mode=0o700,exist_ok=True)
 script=sha(Path(__file__))
 save(R/'controls-plan.json',dict(cases=54,defects=17,script=script,prior=sha(R/'packet-audit.json'),
  max_per_method=2,buggy_overlay='two matching failures',reference='two passes',test_selection='no model or rank fields',
  same_cases_as_initial=True,assigned_labels=0))
 report=collections.Counter()
 for bug,cs in sorted(groups.items(),key=lambda x:(-len(x[1]),x[0])):
  file=jobs/(bug+'.json')
  if not file.exists():
   t.wait()
   while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>9:
    print('waiting_io',bug,flush=True);time.sleep(90);t.wait()
   rec=dict(defect=bug,checks={},errors=[],script=script)
   if bug=='JacksonDatabind-93':
    rec['skip']='No literal edits to class policy tests'
   else:
    original=cs[0];baseline=dict(original,case='BUGBASE',edit=[x['original'] for x in original['regions']])
    try:
     with tempfile.TemporaryDirectory(dir=dest) as tmp:t.evaluate([baseline]+cs,Path(tmp),rec)
    except Exception:rec['aborted']=traceback.format_exc()
   save(file,rec)
  rec=read(file);assert rec['script']==script
  base=rec['checks'].get('BUGBASE',{})
  valid=[key for key,v in base.items() if key.startswith('variant_') and t.stable(v) and v[0].startswith('fail:')]
  report['attempted_defects']+=1;report['roster']+=len(cs)
  report['skipped']+=len(cs) if rec.get('skip') else 0
  report['aborted']+=int('aborted' in rec)
  report['with_errors']+=bool(rec['errors'])
  report['contrasting_variants']+=len(valid)
  for c in cs:
   row=rec['checks'].get(c['case'],{})
   outputs=[row[key] for key in valid if key in row and t.stable(row[key])]
   report['extra_evidence']+=bool(outputs)
   report['difference_leads']+=any(v[0].startswith('fail:') for v in outputs)
  print(bug,dict(report),flush=True)
 assert report['roster']==54
 save(R/'controls-result.json',dict(script=script,statistics=report,new_labels=0))
if __name__=='__main__':main()
