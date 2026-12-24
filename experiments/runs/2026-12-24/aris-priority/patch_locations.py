"""Secondary overlap audit of public patches. No raw inputs or per-item judgments exported."""
from external import D,archive,key,edit_text,hash256,source
from collections import Counter,defaultdict
import csv,re,json,base64
def path(header):
 m=re.search(rb'/(?:com|org)/[A-Za-z0-9_.$/-]+\.java(?=[\t ]|$)',header)
 if not m or b'/../' in m[0]:raise ValueError('path')
 return m[0]
def locate(blob):
 """Parse unified diffs into (package path, first old coordinate, old block, new block)."""
 lines=blob.replace(b'\r\n',b'\n').split(b'\n')
 runs=[];i=0;fn=None;last=0
 while i<len(lines):
  h=lines[i];i+=1
  if h.startswith(b'--- '):
   fn=path(h);last=0
   if i==len(lines) or not lines[i].startswith(b'+++ ') or path(lines[i])!=fn:raise ValueError('rename_or_header')
   i+=1;continue
  if not h.startswith(b'@@ '):
   if h and not h.startswith((b'diff ',b'index ')):raise ValueError('unexpected_line')
   continue
  spec=re.match(rb'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',h)
  if fn is None or not spec:raise ValueError('hunk_header')
  x,n,y,m=map(int,spec.groups(b'1'))
  if not n:x+=1
  if x<last:raise ValueError('overlap')
  last=x+n;start=x;old=[];new=[]
  while n or m:
   if i>=len(lines) or lines[i][:1] not in (b'+',b'-',b' '):raise ValueError('short_body')
   op=lines[i][:1];v=lines[i][1:];i+=1
   if op!=b'+':n-=1;x+=1
   if op!=b'-':m-=1
   if n<0 or m<0:raise ValueError('counts')
   if op==b'+':new.append(v)
   elif op==b'-':old.append(v)
   else:
    if old!=new:runs.append((fn,start,tuple(old),tuple(new)))
    old=[];new=[];start=x
  if old!=new:runs.append((fn,start,tuple(old),tuple(new)))
 if not runs or len(set((k,x) for k,x,_,_ in runs))!=len(runs):raise ValueError('empty_or_ambiguous')
 return tuple(sorted(runs))
def rows():
 p,pr=archive('poracle.local','Poracle')
 s,sr=archive('shib.local','Shibboleth')
 for f in sorted(p.namelist()):
  if not re.fullmatch(re.escape(pr)+r'configs/[^/]+\.json',f):continue
  u=json.loads(p.read(f))
  if u['tool'].casefold()=='developer':continue
  pid=u['ID'];b=u['project']+'-'+str(int(u['bug_id']))
  yield 'p',pid,b,u['correctness'],p.read(pr+'patches/'+pid)
 for f in ('info.csv','info-ext.csv'):
  for i,t in enumerate(csv.reader(s.read(sr+'Data Set/'+f).decode().splitlines())):
   b=t[1]+'-'+str(int(t[2]))
   yield 's',f+'-'+str(i),b,t[3].title(),s.read(sr+'Data Set/'+t[4].removeprefix('./'))
def collect(parse):
 seen=set();flags={};p=defaultdict(set);s=defaultdict(set);labels=defaultdict(set)
 missing=Counter();counts=Counter();pt=defaultdict(set);st=defaultdict(set);unlocated=set()
 known=set()
 cc=base64.b64decode(json.loads((D/'ccblob.local').read_bytes())['content'])
 assert hash256(cc)==source['ComPass'][2] and len(cc.splitlines())==2274
 for ln in cc.splitlines():
  row=json.loads(ln);v=row['patch_info']
  known.add(key(v['project']+'-'+str(int(v['bug_id'])),(row['buggy_code'],row['fixed_code'])))
 for src,name,b,y,raw in rows():
  assert (src,name) not in seen and y in ('Correct','Incorrect')
  seen.add((src,name));counts[src]+=1
  t=key(b,edit_text(raw))
  if src=='p':
   assert t
   labels[t].add(y)
   if name in ('Patch7','Patch26','Patch54','Patch192'):flags[t]='disputed'
  else:known.add(t)
  try:h=(b,parse(raw))
  except ValueError as err:
   missing[src+'_'+str(err)]+=1
   if src=='p':unlocated.add(t)
   continue
  (p if src=='p' else s)[h].add(y)
  (pt if src=='p' else st)[t].add(h)
 assert counts=={'p':458,'s':1871}
 assert len(labels)==342 and len(flags)==4
 for t,ys in labels.items():
  if len(ys)>1:flags[t]='conflict'
 clean=set(labels)-set(flags)
 assert len(clean)==337
 clean_paths=set().union(*(pt[t] for t in clean))
 quarantine=set().union(*(pt[t] for t in flags))
 conflict={h for h in clean_paths if len(p[h]|s.get(h,set()))>1}
 eligible=clean_paths-quarantine-conflict
 exact=eligible&set(s)
 residual=eligible-set(s)
 def stats(keys):
  d=defaultdict(set);c=Counter()
  for h in keys:
   assert len(p[h])==1
   d[h[0]].update(p[h]);c.update(p[h])
  return dict(groups=len(keys),defects=len(d),mixed=sum(len(v)>1 for v in d.values()),labels=c)
 assert len(eligible)==len(exact)+len(residual)
 m=clean&set(st)
 assert len(clean-known)==177
 protected=set().union(*(pt[t] for t in known&clean))
 unseen=residual-protected
 return dict(program=hash256((D/'patch_locations.py').read_bytes()),
   source=hash256((D/'source-audit.json').read_bytes()),rows=counts,unparsed=missing,
   all_keys=dict(p=len(p),s=len(s),matched=len(set(p)&set(s)),inconsistent_p=sum(len(v)>1 for v in p.values()),
       inconsistent_s=sum(len(v)>1 for v in s.values())),
   prior_clean=len(clean),incomplete_prior=len(unlocated&clean),multi_location_prior=sum(len(pt[t])>1 for t in clean),
   clean_paths=len(clean_paths),intersect_quarantine=len(clean_paths&quarantine),
   conflicts_on_clean=len(conflict),conflict_also_quarantined=len(conflict&quarantine),
   prior_token_matches_with_paths=len(m),prior_token_matches_sharing_location=sum(bool(pt[t]&st[t]) for t in m),
   consistent=stats(eligible),matched=stats(exact),not_matched=stats(residual),
   neither_screen_matches=stats(unseen),
   new_independent_defects=0,new_labels=0)
def emit(name,out):
 f=D/name;data=(json.dumps(out,sort_keys=True,indent=2)+'\n').encode()
 if not f.exists():
  with f.open('xb') as w:w.write(data)
 assert f.read_bytes()==data
 print(data.decode())
if __name__=='__main__':emit('patch-locations.json',collect(locate))
