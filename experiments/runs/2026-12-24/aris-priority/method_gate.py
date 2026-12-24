"""Development input audit. No weights, labels, generations or model selection."""
from pathlib import Path
import sys,os,json,subprocess,re,hashlib,collections,fcntl,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'ch3-quality-20261224'))
from audit import enforce,guard,sha,dev,read,save,B,X,models
import javalang as j
repos={'Codec':'commons-codec','Csv':'commons-csv','Gson':'gson','JacksonCore':'jackson-core'}
def locate(src,reg):
 # javalang positions are one-based, edit boundaries are zero-based and half-open.
 lines=src.splitlines();a,b=reg['start'],reg['stop']
 if not 0<=a<=b<=len(lines) or '\n'.join(lines[a:b])!=reg['original']:return 'source_mismatch',None
 if a==b:return 'insertion_needs_review',None
 try:
  unit=j.parse.parse(src);toks=list(j.tokenizer.tokenize(src))
 except (j.tokenizer.LexerError,j.parser.JavaSyntaxError,RecursionError):return 'parse_error',None
 candidates=[]
 for _,node in unit:
  if not isinstance(node,(j.tree.MethodDeclaration,j.tree.ConstructorDeclaration)) or node.body is None or not node.position:continue
  if node.position.line-1>a:continue
  depth=0;opened=None;parens=0
  for token in toks:
   if token.position<node.position:continue
   t=token.value
   if opened is None:
    if t=='(':parens+=1
    if t==')':parens-=1
    if t=='{' and parens==0:opened=token.position.line-1
    else:continue
   if t=='{':depth+=1
   if t=='}':
    depth-=1
    if not depth:
     end=token.position.line
     if opened<a and b<end:candidates.append((opened,end))
     break
 if len(candidates)!=1:return ('ambiguous' if candidates else 'outside_strict_body'),None
 return 'single_body',candidates[0]
def inspect(s,info):
 rs=info.get('regions',[])
 if len(rs)!=1:return ('multiple_regions' if rs else 'no_regions'),None
 r=rs[0];path=Path(r['file'])
 if path.is_absolute() or '..' in path.parts or path.suffix!='.java':return 'non_java_or_invalid',None
 rev=s['buggy_revision']
 assert rev==info['buggy_revision'] and re.fullmatch('[0-9a-f]{40}',rev)
 git=D.parent.parent/'tools/defects4j/project_repos'/(repos[s['project']]+'.git')
 try:
  src=subprocess.check_output(['git','--no-pager','--git-dir='+str(git),'cat-file','blob',rev+':'+path.as_posix()],stderr=subprocess.DEVNULL,timeout=35)
 except (subprocess.CalledProcessError,subprocess.TimeoutExpired):return 'missing_buggy_blob',None
 try:text=src.decode(r['encoding'])
 except UnicodeError:return 'encoding',None
 return locate(text,r)
def main():
 enforce()
 lock=(D/'method.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert locate('class X {\n int f(){\n return 0;\n }\n}',{'start':2,'stop':3,'original':' return 0;'})==('single_body',(1,4))
 ids=dev();assert len(ids)==70
 meta={s['id']:s for s in map(json.loads,(X/'subjects.jsonl').read_bytes().splitlines()) if s['phase']=='development'}
 out=[];counts=collections.Counter();cross=collections.Counter()
 for idx,b in enumerate(ids):
  guard()
  while float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])>9:
   print('waiting_io',idx,flush=True);time.sleep(60);guard()
  f=B/'new/roster'/(b+'.json')
  s=meta[b];assert s['project'] in repos
  flag,span=inspect(s,read(f))
  draws=[read(X/'pools'/m/'generation'/(b+'.json')).get('draws',0) for m in models]
  counts[flag]+=1;cross[flag+'__'+('both50' if draws==[50,50] else 'limited')]+=1
  out.append(dict(id=b,source_digest=sha(f),reason=flag,body_span=span,original_draws=draws))
 assert len(out)==sum(counts.values())==70
 dest=D/'private-review/methods.json'
 save(dest,out)
 stats=dict(audit_script=sha(Path(__file__)),roster_sha=sha(dest),parser='javalang '+j.__version__,
   counts=counts,coverage=cross,rows=70,generated=0,model_loaded=False)
 save(D/'eligibility.json',stats);print(stats)
if __name__=='__main__':main()
