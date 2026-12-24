"""Dev-only paired repair output processing. Never adjust old outcomes."""
from audit import *
import textwrap,fcntl,tempfile,subprocess,signal,traceback,datetime
def normalize(s):return textwrap.dedent(s.replace('\r\n','\n')).strip('\n')
def changed(reg,v):
 flags=[];old=v
 if not any(c in v for c in '\r\n') and re.search(r'\\(?:n|r|t|")',v):
  try:
   u=json.loads('"'+v+'"')
   u.encode('utf8')
   if '\0' not in u and u!=v and ('\n' in u or '"' in u or '\t' in u):v=u;flags.append('decode')
  except (ValueError,UnicodeError):pass
 x=reg['context'].splitlines()
 start=min(reg['start'],16);n=reg['stop']-reg['start']
 if '\n'.join(x[start:start+n])==reg['original']:
  def overlap(a,b):
   for size in range(min(len(a),len(b)),0,-1):
    tail=[s.strip() for s in a[-size:]]
    if tail==[s.strip() for s in b[:size]]:
     content=[s for s in tail if s]
     if (len(content)>=2 or len(''.join(content))>=16) and re.search(r'[a-zA-Z_$]\w*',' '.join(content)):return size
   return 0
  lines=v.splitlines()
  l=overlap(x[:start],lines);r=overlap(lines,x[start+n:])
  if l+r and l+r<len(lines):
   u='\n'.join(lines[l:len(lines)-r])
   if u.strip():v=u;flags.append('trim')
 if not v.strip() or normalize(v)==normalize(old):return old,[]
 return v,flags
def cid(b,edit):return hashlib.sha256(json.dumps([b,edit],ensure_ascii=True).encode()).hexdigest()
def prep():
 tasks={};groups=[];new=Counter()
 for i,name in enumerate(models):
  root=X/'pools'/name
  for b in dev():
   group={'i':i,'defect':b,'old':[],'after':[],'pairs':[]}
   ids=read(root/'generation'/(b+'.json'))['ids']
   for k in ids:
    c=read(root/'spool'/(k+'.json'))
    assert c['id']==k==cid(b,c['replacements']) and c['defect']==b and c['project']+'-'+c['bug']==b
    revised=[];ops=set()
    for reg,v in zip(c['regions'],c['replacements'],strict=True):
     v,flags=changed(reg,v);revised.append(v);ops.update(flags)
    if all(normalize(r['original'])==normalize(u) for r,u in zip(c['regions'],revised,strict=True)):
     revised=c['replacements'];ops=set()
    k2=cid(b,revised);group['old'].append(k)
    if k2 not in group['after']:group['after'].append(k2)
    if k!=k2:
     assert ops
     group['pairs'].append(dict(before=k,after=k2,ops=sorted(ops),draws=c['source_draws']))
     if k2 not in ids:
      tasks.setdefault((i,k2),dict(i=i,b=b,k=k,k2=k2,replacements=revised))
   groups.append(group)
  assert sum(len(row['old']) for row in groups if row['i']==i)==[1509,1264][i]
 assert len(groups)==140
 for r in groups:
  l=labels[r['i']]
  new[l+'_changed']+=len(r['pairs'])
  new[l+'_corrected_pool']+=len(r['after'])
  new[l+'_original']+=len(r['old'])
  for v in r['pairs']:
   for op in v['ops']:new[l+'_'+op]+=1
 todo=sorted(tasks.values(),key=lambda t:hashlib.sha256(('dev-only-24'+str(t['i'])+t['k2']).encode()).digest())
 for t in todo:new[labels[t['i']]+'_new_to_run']+=1
 save(P/'groups.json',groups);save(P/'new.json',todo)
 save(D/'manifest.json',dict(dev=70,pools=140,inputs={f:sha(D/f) for f in ['PLAN.md','audit.py',Path(__file__).name]},new=len(todo),stats=new,
       groups_sha=sha(P/'groups.json'),jobs_sha=sha(P/'new.json'),evaluator=sha(B/'live.py'),harness=sha(B.parent/'full-analysis-code/full_suite.py')))
 print('sealed',new,len(todo))
 return groups,todo
def jobpath(t):return P/'jobs'/str(t['i'])/(t['k2']+'.json')
def run(todo):
 sys.path[:0]=[str(X),str(B)]
 import shared as sh
 import live
 assert Path(live.__file__).resolve()==B/'live.py'
 assert Path(sh.fs.__file__).resolve()==B.parent/'full-analysis-code/full_suite.py'
 live.ROOT=P;(P/'live-work').mkdir(parents=True,exist_ok=True)
 if not (D/'start.json').exists():
  save(D/'start.json',dict(time=datetime.datetime.now(datetime.timezone.utc).isoformat(),cuda=False,cpu=35,nice=os.nice(0),seal=sha(D/'manifest.json'),limit=180))
 assert read(D/'start.json')['seal']==sha(D/'manifest.json')
 counter=Counter()
 for j,t in enumerate(todo):
  f=jobpath(t)
  if not f.exists():
   guard();i=t['i']
   c=read(X/'pools'/models[i]/'spool'/(t['k']+'.json'))
   assert c['defect']==t['b'] and cid(t['b'],t['replacements'])==t['k2']
   c.update(id=t['k2'],replacements=t['replacements'])
   log=P/'logs'/str(i)/t['k2']
   attempt=0
   while (log/str(attempt)).exists():attempt+=1
   a=live.validate(c,log/str(attempt),time.monotonic()+180,sh.fs)
   assert a['id']==t['k2']
   save(f,dict(a,attempt=attempt))
  x=read(f);counter[x['status']]+=1
  save(D/'progress.json',dict(total=len(todo),finished=j+1,counts=counter,updated=int(time.time())),True)
  if j%10==0 or j+1==len(todo):print('measured',j+1,len(todo),counter)
def analyze(groups,todo):
 results={}
 for t in todo:results[t['i'],t['k2']]=(read(jobpath(t))['status'],t['replacements'])
 out={k:dict(before=Counter(),after=Counter(),delta=Counter(),paired=Counter()) for k in labels}
 for row in groups:
  i=row['i'];b=row['defect'];root=X/'pools'/models[i]
  for k in row['old']:
   r=read(root/'evidence'/(k+'.json'));c=read(root/'spool'/(k+'.json'))
   assert r['id']==k
   results[i,k]=r['status'],c['replacements']
  data=out[labels[i]];sides=[]
  def facts(k):
   status,v=results[i,k]
   eq=False
   if status=='passed':
    ref=read(B/'new/references'/(b+'.json'))['replacements']
    eq=list(map(normalize,v))==list(map(normalize,ref))
   return dict(compiled=status in ('passed','tests_failed','test_harness_error','test_timeout'),passing=status=='passed',reference_match=eq)
  for name,side in [('before','old'),('after','after')]:
   s=Counter()
   for k in row[side]:
    s.update(facts(k));s['n']+=1;s['status_'+results[i,k][0]]+=1
   for stat in ['compiled','passing','reference_match']:s['bugs_'+stat]=int(s[stat]>0)
   sides.append(s);data[name].update(s)
  for key in ['compiled','passing','reference_match']:
   v=sides[1]['bugs_'+key]-sides[0]['bugs_'+key]
   data['delta'][key+('_gained' if v>0 else '_lost' if v<0 else '_same')]+=1
  for pair in row['pairs']:
   left,right=[facts(pair[k]) for k in ['before','after']]
   for key in left:
    data['paired'][key+('_gained' if right[key]>left[key] else '_lost' if right[key]<left[key] else '_same')]+=1
 for k in labels:
  orig=read(D/'audit.json')['development'][k]['total']
  for a,b in [('n','unique'),('compiled','compiled'),('passing','passed'),('reference_match','reference_patches')]:assert out[k]['before'][a]==orig[b]
 save(D/'paired.json',out);save(D/'end.json',dict(seal=sha(D/'manifest.json'),paired=sha(D/'paired.json'),jobs=len(todo)))
 print('done',sha(D/'paired.json'))
def tests():
 reg=dict(start=1,stop=2,context='if (someLongConditional) {\n old\n    return theCurrentResult;\n}',original=' old')
 assert changed(reg,'new\n    return theCurrentResult;')[0]=='new'
 assert changed(reg,r'print("\n");')[0]==r'print("\n");'
 assert changed(reg,r'new;\nmore;')[0]=='new;\nmore;'
 assert changed(reg,'new;\n}')[0]=='new;\n}'
 assert changed(reg,'    return theCurrentResult;')[0]=='    return theCurrentResult;'
if __name__=='__main__':
 enforce();tests()
 lock=(D/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert (D/'audit.json').is_file() and not (D/'end.json').exists()
 guard();groups,todo=prep();run(todo);analyze(groups,todo)
