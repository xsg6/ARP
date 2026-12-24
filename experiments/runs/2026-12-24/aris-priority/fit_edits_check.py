"""Rejoin the fitting rows by a direct comparison instead of grouping on digests."""
from postcheck import enforce,guard,save
from boundary_review import gate
from fit_edits import D,A,B,load,sha,scope
from external import edit_text
from collections import Counter
import os,fcntl,hashlib,json,re,difflib,csv
def encode(a,b):
 words=lambda s:re.findall(r'[0-9a-zA-Z_$]+|\S',s)
 x=words(a);y=words(b)
 diff=[]
 for tag,i,j,u,v in difflib.SequenceMatcher(a=x,b=y,autojunk=False).get_opcodes():
  if tag!='equal':diff.append([x[i:j],y[u:v]])
 short=hashlib.sha256(json.dumps(diff).encode('utf8')).hexdigest() if diff else None
 bodies=['\n'.join(map(str.strip,t.splitlines())) for t in (a,b)]
 return [short,hashlib.sha256(json.dumps(bodies,separators=(',',':')).encode('utf8')).hexdigest()]
def check():
 enforce();guard();gate();assert os.nice(0)>=19
 p=D/'private-review';locks=[(p/'fit-edits.lock').open(),(p/'fit-edits-check.lock').open('a')]
 for l in locks:fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
 source=load(D/'fit-edits-pin.json')
 assert sha(D/'fit-edits-pin.json')=='4dc6399edb3de89617e27bbff0fd0ea6600fa125001f216e6b6880b397058a66'
 assert all(sha(D/k)==v for k,v in source.items())
 summary=load(D/'fit-edits.json')
 assert summary['pin']==sha(D/'fit-edits-pin.json')
 detail=load(p/'fit-edits-observations.json')
 public=load(D/'fit-edits.local')
 fix=scope()
 assert len(fix)==158 and all(x[2] in fix for x in public)
 frozen=load(B/'frozen.json')['files']
 assert all(sha(B/f)==frozen[f] for f in ['historical.jsonl','semantic.jsonl'])
 prev=load(D/'fit-scope.json')
 assert sha(B/'2274_ori.jsonl')==prev['compass']
 ref={}
 with (B/'2274_ori.jsonl').open() as stream:
  for i,s in enumerate(stream):
   x=json.loads(s);v=x['patch_info'];b='%s-%d'%(v['project'],int(v['bug_id']))
   if b in fix:ref[i]=[b,int(x['label']),*encode(x['buggy_code'],x['fixed_code'])]
 assert ref=={i:tail for name,i,*tail in public if name=='ComPass'}
 gate()
 # Cross-check the Shibboleth files on this host. The Poracle file has only local public fingerprints.
 root=(D.parent/'public-patches/Data Set').resolve()
 lookup={(name,i):tail for name,i,*tail in public}
 count=0;i=458
 for filename,h in sorted(prev['tables'].items(),key=lambda pair:pair[0]!='info.csv'):
  assert sha(root/filename)==h
  with (root/filename).open(encoding='utf8') as f:
   for v in csv.reader(f):
    defect=v[1]+'-'+str(int(v[2]))
    if defect in fix:
     fp=(root/v[4]).resolve()
     assert root in fp.parents and fp.is_file()
     row=[defect,int(v[3]=='CORRECT'),*encode(*edit_text(fp.read_bytes()))]
     assert lookup['Shibboleth',i]==row
     count+=1
    i+=1
 assert count==342
 fitting={};passing={};retained={};direct=set()
 with (B/'historical.jsonl').open() as f:
  for line in f:
   x=json.loads(line)
   if x['defect'] not in fix:continue
   if x['correct'] is None:continue
   assert x['part']=='fit'
   row=[x['defect'],int(x['correct']),*encode(x['original'],x['patch'])]
   fitting[x['id']]=row
   if x['status']=='passed':passing[x['id']]=row
 with (B/'semantic.jsonl').open() as f:
  for line in f:
   x=json.loads(line)
   if x['defect'] not in fix:continue
   k=x['id']
   if k.startswith('public-'):
    j=int(k.split('-')[-1]);direct.add(j);retained[k]=ref[j]
   else:retained[k]=passing[k]
   assert retained[k][:2]==[x['defect'],x['correct']]
 assert len(direct)==384
 total=0;rows=Counter()
 for name,train in [('ranking_full',fitting),('ranking_passing',passing),('budget',retained)]:
  gate()
  assert len(train)==summary['pools'][name]
  for dataset in ('ComPass','Shibboleth','Poracle'):
   observed={t['i']:t for t in detail[name][dataset]}
   hits=[];coarse=set();different=set();literal=0;opposite=0;missing=0;used=0
   for key,i,b,y,sig,text in public:
    if key!=dataset:continue
    contenders=[z for z in train.values() if z[0]==b and z[2] is not None and z[2]==sig]
    same=any(z[-1]==text for z in contenders)
    clash=any(z[1]!=y for z in contenders)
    shared=name=='budget' and key=='ComPass' and i in direct
    expected=dict(i=i,defect=b,sig=sig,match=bool(contenders),text=same,opposite=clash,direct=shared)
    assert observed[i]==expected
    total+=1;missing+=int(sig is None);used+=int(shared);literal+=same;opposite+=clash
    if contenders:hits.append(b);coarse.add((b,sig))
    if clash:different.add((b,sig))
   assert summary['summary'][name][dataset]==dict(rows=len(observed),no_signature=missing,matched_rows=len(hits),
     matched_defects=len(set(hits)),matched_groups=len(coarse),matching_text=literal,opposite_rows=opposite,
     opposite_groups=len(different),same_public_id=used)
   rows[name]+=len(observed)
 assert total==2349 and set(rows.values())=={783}
 facts=dict(checker=sha(D/'fit_edits_check.py'),summary=sha(D/'fit-edits.json'),panels=9,
  compared=total,rows=rows,shibboleth_file_rechecks=count,compass_rechecks=len(ref),
  poracle_local_keys=27,unresolved_differences=0,assigned_labels=0)
 save(D/'fit-edits-check.json',facts)
 print('verified',sha(D/'fit-edits-check.json'))
if __name__=='__main__':check()
