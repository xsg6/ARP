"""Match the fitting rows, without exposing individual edits, labels or record identifiers."""
from pathlib import Path
from collections import Counter,defaultdict
import json,sys,os,base64,re,hashlib,csv
from fit_scope import D,A,B,load,sha,scope
from external import key,edit_text,archive,source
from patch_locations import rows
def signature(b,raw):
 a=key(b,raw)
 norm=['\n'.join(z.strip() for z in x.splitlines()) for x in raw]
 return (a[1] if a else None,hashlib.sha256(json.dumps(norm,separators=(',',':')).encode()).hexdigest())
def public_code(x):
 v=x['patch_info']
 return v['project']+'-'+str(int(v['bug_id']))
def public_index():
 fit=scope()
 raw=base64.b64decode(load(D/'ccblob.local')['content'])
 assert hashlib.sha256(raw).hexdigest()==source['ComPass'][2]
 out=[]
 for i,line in enumerate(raw.splitlines()):
  x=json.loads(line);b=public_code(x)
  if b in fit:
   out.append(['ComPass',i,b,int(x['label']),*signature(b,(x['buggy_code'],x['fixed_code']))])
 for i,(src,name,b,label,patch) in enumerate(rows()):
  if b in fit:
   out.append(['Poracle' if src=='p' else 'Shibboleth',i,b,int(label=='Correct'),*signature(b,edit_text(patch))])
 assert Counter(t[0] for t in out)=={'Poracle':27,'Shibboleth':342,'ComPass':414}
 return out
def prepare():
 rows0=public_index();data=(json.dumps(rows0,separators=(',',':'))+'\n').encode()
 p=D/'fit-edits.local'
 if not p.exists():
  with p.open('xb') as f:f.write(data)
 assert p.read_bytes()==data
 print(len(rows0),sha(p))
def fitted():
 fit=scope()
 prior=load(D/'fit-scope.json')
 assert sha(D/'fit-scope.json')=='24fb4f5db8c1c80f7c8ace6e70ed00f3256b082027cc1c49b0067ba1cd8ec24b'
 mf=load(B/'frozen.json')['files']
 for k in ['historical.jsonl','semantic.jsonl','prepare.py','train.py']:assert sha(B/k)==mf[k]
 assert sha(B/'2274_ori.jsonl')==source['ComPass'][2]
 old={};pas={};retained={};refs={}
 with (B/'historical.jsonl').open() as f:
  for s in f:
   x=json.loads(s)
   if x['part']!='fit':continue
   assert x['defect'] in fit
   if x['correct'] not in (0,1):continue
   b=x['defect']
   row=[b,int(x['correct']),*signature(b,(x['original'],x['patch']))]
   old[x['id']]=row
   if x['status']=='passed':pas[x['id']]=row
 assert len(old)==prior['ranking_eligible']['full']==3810
 assert len(pas)==prior['ranking_eligible']['passing']==28
 with (B/'2274_ori.jsonl').open() as f:
  for i,line in enumerate(f):
   x=json.loads(line);b=public_code(x)
   if b not in fit:continue
   refs['public-'+str(i)]=[b,int(x['label']),*signature(b,(x['buggy_code'],x['fixed_code']))]
 with (B/'semantic.jsonl').open() as f:
  for line in f:
   v=json.loads(line)
   if v['part']!='fit':continue
   k=v['id']
   z=pas[k] if v['source']=='existing' else refs[k]
   assert z[:2]==[v['defect'],int(v['correct'])] and k not in retained
   retained[k]=z
 assert len(retained)==406 and len(set(retained)&set(refs))==384
 return {'ranking_full':old,'ranking_passing':pas,'budget':retained},refs
def summary(obs):
 group=lambda v:(v['defect'],v['sig'])
 hits=[v for v in obs if v['match']]
 return dict(rows=len(obs),no_signature=sum(not v['sig'] for v in obs),matched_rows=len(hits),
     matched_defects=len({v['defect'] for v in hits}),matched_groups=len({group(v) for v in hits}),
     matching_text=sum(v['text'] for v in hits),opposite_rows=sum(v['opposite'] for v in hits),
     opposite_groups=len({group(v) for v in hits if v['opposite']}),same_public_id=sum(v['direct'] for v in obs))
def run():
 from postcheck import enforce,guard,save
 from boundary_review import gate
 import fcntl
 enforce();guard();gate();assert os.nice(0)>=19
 p=D/'private-review'
 lock=(p/'fit-edits.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 frozen=load(D/'fit-edits-pin.json')
 for k,h in frozen.items():assert sha(D/k)==h
 public=load(D/'fit-edits.local')
 assert len(public)==783 and len({(t[0],t[1]) for t in public})==783
 sets,ref=fitted();by=defaultdict(list)
 for src,i,b,y,t,w in public:
  if src=='ComPass':assert ref['public-'+str(i)]==[b,y,t,w]
  by[src].append((i,b,y,t,w))
 assert {k:len(v) for k,v in by.items()}=={'Shibboleth':342,'ComPass':414,'Poracle':27}
 report={};all_rows={}
 for pool,train in sets.items():
  gate()
  idx=defaultdict(list)
  for k,(b,y,t,w) in train.items():
   if t:idx[(b,t)].append((y,w))
  all_rows[pool]={};report[pool]={}
  for source0,panel in by.items():
   obs=[]
   for i,b,y,t,w in panel:
    near=idx.get((b,t),[])
    obs.append(dict(i=i,defect=b,sig=t,match=bool(near),text=any(z==w for a,z in near),
       opposite=any(a!=y for a,z in near),direct=source0=='ComPass' and 'public-'+str(i) in train))
   report[pool][source0]=summary(obs);all_rows[pool][source0]=obs
 assert report['budget']['ComPass']['same_public_id']==384
 save(p/'fit-edits-observations.json',all_rows)
 save(D/'fit-edits.json',dict(pin=sha(D/'fit-edits-pin.json'),pools={k:len(v) for k,v in sets.items()},summary=report,
       new_labels=0,independent_defects=0))
 print('done',sha(D/'fit-edits.json'))
if __name__=='__main__':
 if sys.argv[1:]==['prepare']:prepare()
 else:run()
