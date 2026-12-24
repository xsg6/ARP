"""CPU-only check of the complete method and region prompts, using buggy code only."""
from method_gate import D,sys,os,re,json,read,save,sha,enforce,guard,dev,B,fcntl,subprocess,time,collections
from pathlib import Path
import tempfile,traceback,signal,hashlib,statistics,importlib.metadata as md
P=D/'private-review';T=P/'prompt-inputs'
model=D.parent.parent/'models/deepseek-coder-6.7b-instruct'
tool=D.parent.parent/'tools/defects4j/framework/bin/defects4j'
START='<bug_start>';STOP='<bug_end>';FENCE=chr(96)*3
TASK='Repair the Java method below. The suspicious lines are delimited by <bug_start> and <bug_end>. '
OUT={'method':'Return the entire corrected method, including its declaration and body.',
     'region':'Return just the code replacing the lines between the two markers.'}
STYLE=' Use one Java code block. Omit both markers and all explanation.\n'
def prompt(key,source):
 return TASK+OUT[key]+STYLE+FENCE+'java\n'+source+'\n'+FENCE
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def call(argv,root,seconds):
 guard()
 with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
  proc=subprocess.Popen(list(map(str,argv)),cwd=root,stdin=subprocess.DEVNULL,
   stdout=out,stderr=err,start_new_session=True)
  try:proc.wait(timeout=seconds)
  except subprocess.TimeoutExpired:
   try:os.killpg(proc.pid,signal.SIGKILL)
   except ProcessLookupError:pass
   proc.wait();raise
  if proc.returncode:
   err.seek(max(0,err.tell()-800));raise RuntimeError(err.read().decode(errors='replace'))
  out.seek(0);return out.read().decode('utf8',errors='replace')
def wait():
 guard()
 while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>8 or os.getloadavg()[0]>os.cpu_count()*.75:
  print('waiting for resources',flush=True);time.sleep(45);guard()
def read_tokens(tok,p):
 chat=[dict(role='user',content=p)]
 text=tok.apply_chat_template(chat,tokenize=False,add_generation_prompt=True)
 ids=tok.apply_chat_template(chat,tokenize=True,add_generation_prompt=True,truncation=False)
 assert text.count(p)==1 and ids==tok.encode(text,add_special_tokens=False) and len(ids)>1
 return len(ids),digest(text),digest(json.dumps(ids,separators=(',',':')))
def measure(src,a,b,span,tmp,classes,tok):
 raw=src.encode('utf-16-le')
 def offset(k):return len(src[:k].encode('utf-16-le'))//2
 def pos(k):return len(raw[:2*k].decode('utf-16-le'))
 f=tmp/'Input.java';f.write_bytes(src.encode('utf8'))
 infos=call(['java','-Xmx192m','-cp',classes,'MethodSpan',f,offset(a),offset(b)],tmp,30).strip().splitlines()
 if len(infos)!=1:return dict(reason='ambiguous_jdk' if infos else 'outside_jdk')
 start,br,finish,na,ctor=map(int,infos[0].split())
 start,br,finish=map(pos,[start,br,finish])
 assert src[br]=='{' and src[finish-1]=='}' and 0<=start<br<a<b<finish<=len(src)
 if [len(src[:br].splitlines())-int(br and not src[br-1] in '\r\n'),len(src[:finish].splitlines())]!=span:
  return dict(reason='brace_mismatch')
 method=src[start:finish];region=src[a:b]
 if any(t in method for t in (START,STOP,FENCE)):return dict(reason='delimiter_collision')
 prefix=src[start:a];suffix=src[b:finish]
 assert prefix.endswith(('\n','\r')) and region.endswith(('\n','\r'))
 marked=prefix+START+'\n'+region+STOP+'\n'+suffix
 assert marked.replace(START+'\n','').replace(STOP+'\n','')==method
 assert src[:start]+method+src[finish:]==src[:a]+region+src[b:]==src
 data=dict(annotation_count=na,constructor=ctor,loc=len(method.splitlines()),method_start=start,
   method_end=finish,region_start=a,region_end=b,method_sha=digest(method),region_sha=digest(region),marked_sha=digest(marked))
 for key,text in [('method',method),('region',region)]:
  chat=prompt(key,marked);n,h,i=read_tokens(tok,chat)
  data[key]=dict(input_tokens=n,formatted_sha=h,ids_sha=i,copy_tokens=len(tok.encode(
     FENCE+'java\n'+text+'\n'+FENCE,add_special_tokens=False)))
 assert data['method']['ids_sha']!=data['region']['ids_sha']
 data['reason']='ready' if max(data[k]['input_tokens'] for k in OUT)+2048<=16384 else 'context_limit'
 return data
def load_roster():
 prior=read(D/'method-check.json');h=read(D/'eligibility.json')
 assert sha(D/'checkout_gate.py')==prior['script'] and sha(D/'eligibility.json')==prior['initial']
 assert sha(P/'methods.json')==h['roster_sha'] and sha(D/'method_gate.py')==h['audit_script']
 roster=read(P/'methods.json');assert [v['id'] for v in roster]==dev()
 rows=[]
 for old in roster:
  b=old['id'];f=B/'new/roster'/(b+'.json');entry=read(P/'checkout'/(b+'.json'))
  assert sha(f)==old['source_digest'] and entry['script']==prior['script'] and entry['id']==b
  if entry['reason']=='single_body':assert entry['context_match']
  rows.append((b,entry,f))
 assert collections.Counter(r['reason'] for _,r,_ in rows)==prior['counts'] and prior['counts']['single_body']==30
 return rows
def main():
 os.umask(0o077);enforce()
 assert os.nice(0)>=19 and os.getenv('HF_HUB_OFFLINE')=='1'
 lock=(P/'prompt-inputs.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 wait()
 from transformers import AutoTokenizer
 tok=AutoTokenizer.from_pretrained(str(model),use_fast=True,local_files_only=True,trust_remote_code=False)
 assert tok.is_fast and tok.model_max_length==read(model/'config.json')['max_position_embeddings']==16384
 assert tok.chat_template and tok.bos_token_id==32013 and tok.eos_token_id==32021
 classesjar=Path(os.environ['JAVA_HOME'])/'lib/tools.jar'
 assert classesjar.is_file()
 rows=load_roster()
 with tempfile.TemporaryDirectory(dir=P) as temp:
  folder=Path(temp);cp=str(folder)+':'+str(classesjar)
  call(['javac','-J-Xmx192m','-proc:none','-cp',classesjar,'-d',folder,D/'MethodSpan.java'],folder,45)
  demo='class X {\r\n // \U0001F680\r\n @Deprecated\r\n public int v(){\r\n  return 1;\r\n }\r\n}\r\n'
  left=demo.index('  return');right=demo.index(' }\r\n')
  sample=measure(demo,left,right,[3,6],folder,cp,tok)
  assert sample['reason']=='ready' and sample['annotation_count']==1 and demo[sample['method_start']]=='@'
  demo2='class X {\n X() {\n  int a=0;\n }\n}\n'
  c=measure(demo2,demo2.index('  int'),demo2.index(' }\n'),[1,4],folder,cp,tok)
  assert c['reason']=='ready' and c['constructor']==1
  meta=dict(inputs={k:sha(D/k) for k in ('SAME_MODEL.md','MethodSpan.java','method_inputs.py',
    'method-check.json','eligibility.json','checkout_gate.py','method_gate.py')},model=model.name,
    tokenizer={k:sha(model/k) for k in ['tokenizer.json','tokenizer_config.json','config.json','generation_config.json']},
    packages={k:md.version(k) for k in ['tokenizers','transformers','jinja2','javalang']},
    jdk_tools=sha(classesjar),limit=16384,reserve=2048,allocated=len(rows),eligible=30,
    synthetic_checks=2,cpu=35,gpu=False,weights_loaded=False,generated=0)
  seal=D/'prompt-seal.json'
  if sys.argv[1:]==['seal']:
   save(seal,meta);print('ready',sha(seal),flush=True);return
  assert sys.argv[1:]==['run'] and read(seal)==meta and not (D/'prompt-summary.json').exists()
  T.mkdir(mode=0o700,exist_ok=True)
  allrows=[]
  for b,entry,f in rows:
   target=T/(b+'.json')
   if not target.exists():
    rec=dict(id=b,seal=sha(seal),previous=entry['reason'],project=b.split('-')[0],reason='outside_prior_gate')
    if entry['reason']=='single_body':
     wait()
     try:
      info=read(f);reg,=info['regions']
      assert b==info['project']+'-'+str(info['bug'])
      with tempfile.TemporaryDirectory(dir=T) as tmp:
       tmp=Path(tmp);base=tmp/'buggy'
       call([tool,'checkout','-p',info['project'],'-v',str(info['bug'])+'b','-w',base],tmp,480)
       file=(base/reg['file']).resolve()
       assert base in file.parents and file.suffix=='.java' and sha(file)==entry['file_sha']
       blob=file.read_bytes();enc=reg['encoding'];src=blob.decode(enc)
       lines=src.splitlines(keepends=True);i=reg['start'];j=reg['stop']
       assert '\n'.join(t.rstrip('\r\n') for t in lines[i:j])==reg['original']
       a=len(''.join(lines[:i]));z=len(''.join(lines[:j]))
       assert src.encode(enc)==blob and 0<=a<z<len(src)
       rec.update(measure(src,a,z,entry['span'],tmp,cp,tok))
       rec['file_sha']=entry['file_sha']
     except Exception:rec.update(reason='error',error=traceback.format_exc())
    save(target,rec)
   rec=read(target);assert rec['id']==b and rec['seal']==sha(seal) and rec['previous']==entry['reason']
   allrows.append(rec)
   if entry['reason']=='single_body':print('progress',len(allrows),rec['reason'],flush=True)
  counts=collections.Counter(t['reason'] for t in allrows)
  tested=[v for v in allrows if 'method' in v]
  projects={k:collections.Counter(v['reason'] for v in allrows if v['project']==k) for k in sorted({t['project'] for t in allrows})}
  def stats(n):return [min(n),statistics.median(n),max(n)] if n else []
  out=dict(seal=sha(seal),counts=counts,projects=projects,allocated=len(allrows),measured=len(tested),
   constructors=sum(t['constructor'] for t in tested),annotated=sum(t['annotation_count']>0 for t in tested),
   input_tokens={k:stats([t[k]['input_tokens'] for t in tested]) for k in OUT},
   copy_tokens={k:stats([t[k]['copy_tokens'] for t in tested]) for k in OUT},
   over_reserve={k:sum(t[k]['copy_tokens']>2048 for t in tested) for k in OUT},generated=0)
  save(D/'prompt-summary.json',out);print('complete',counts,flush=True)
if __name__=='__main__':main()
