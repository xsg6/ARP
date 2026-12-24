"""Pinned public GitBug-Java mirrors. Metadata only. Never execute code from the replies."""
from pathlib import Path
from datetime import datetime,timedelta,timezone
import csv,json,re,subprocess,hashlib,time,tempfile,sys
from collections import Counter
from eligibility import save
D=Path(__file__).resolve().parent
C=D/'mirror-cache'
sha=lambda f:hashlib.sha256((D/f).read_bytes()).hexdigest()
read=lambda f:json.loads((D/f).read_bytes())
table=lambda f:list(csv.DictReader((D/f).read_text(encoding='utf8').splitlines()))
digest=lambda b:hashlib.sha256(b).hexdigest()
def valid(s):return bool(re.fullmatch('[0-9a-f]{40}',s))
def inputs():
 assert sha('mirror-ids.csv')=='d63882016bb3f2e83ee0db67dd34d63dba1fc58d3e0113eaf5eb5c24841274c3'
 assert sha('gitbug.csv')=='7a4f61c9b336e208818590fb4ca0b8c8c92e378a4036698583878a45b333e794'
 roster={i:x for i,x in enumerate(table('gitbug.csv'),1)}
 heads={x['id']:x for x in table('mirror-heads.csv')}
 refs={x['original']:x for x in table('mirror-ids.csv')}
 assert len(refs)==len(heads)==len(set(x['id'] for x in refs.values()))==55
 assert len(roster)==len(set(x['fix_id'] for x in roster.values()))==199
 for m in refs.values():
  h=heads[m['id']]
  assert h['repo']==m['repo'] and re.fullmatch(r'gitbugactions/[\w.-]+',h['repo']) and h['id'].isdecimal()
  assert valid(h['tip']) and h['branch']
 for x in roster.values():
  x['id']=refs[x['repository']]['id']
  assert valid(x['fix_id'])
 a=read('ari-revisions.json')
 assert heads[a['mirror']['id']]['tip']==a['reach']['head']
 return roster,heads
def query(h,until,targets):
 url='https://api.github.com/repos/'+h['repo']+'/commits?sha='+h['tip']+'&per_page=100&until='+until
 with tempfile.TemporaryDirectory(dir=C) as tmp:
  dest=Path(tmp)/'body';hdr=Path(tmp)/'headers'
  proc=subprocess.run(['curl.exe','--silent','--show-error','--fail','--connect-timeout','12','--max-time','30',
      '--dump-header',str(hdr),'-o',str(dest),url],capture_output=True,timeout=40)
  headers=hdr.read_bytes() if hdr.exists() else b''
  status=re.findall(rb'(?m)^HTTP/[^ ]+ ([0-9]{3})',headers)
  left=re.findall(rb'(?im)^x-ratelimit-remaining: *([0-9]+)',headers)
  reset=re.findall(rb'(?im)^x-ratelimit-reset: *([0-9]+)',headers)
  note=dict(http=int(status[-1]) if status else 0,transport=proc.returncode,remaining=int(left[-1]) if left else None,
   reset=int(reset[-1]) if reset else None)
  if proc.returncode or note['http']!=200:return None,note
  page=json.loads(dest.read_bytes())
  assert isinstance(page,list) and len(page)<=100
  rows={x['sha']:[p['sha'] for p in x['parents']] for x in page}
  assert len(rows)==len(page) and all(valid(k) and all(map(valid,par)) for k,par in rows.items())
  return dict(repo_id=h['id'],tip=h['tip'],until=until,count=len(page),page_digest=digest(json.dumps(rows,sort_keys=True).encode()),
    matches={k:v for k,v in rows.items() if k in targets}),note
def cached(roster,heads):
 seen={};used=set()
 for path in sorted(C.glob('*.local')):
  p=json.loads(path.read_bytes());k=p['repo_id'];assert heads[k]['tip']==p['tip']
  assert (k,p['until']) not in used;used.add((k,p['until']))
  allowed={x['fix_id'] for x in roster.values() if x['id']==k}
  assert set(p['matches'])<=allowed
  for fix,parents in p['matches'].items():
   assert seen.setdefault(fix,parents)==parents and all(map(valid,parents))
 return seen,used
def work(limit):
 roster,heads=inputs()
 C.mkdir(exist_ok=True)
 seen,used=cached(roster,heads);n=0
 for k,h in heads.items():
  targets={x['fix_id']:x['date'] for x in roster.values() if x['id']==k}
  dates=sorted({day for fix,day in targets.items() if fix not in seen},reverse=True)
  if not dates:continue
  for day in dates:
   until=(datetime.fromisoformat(day)+timedelta(days=2)).strftime('%Y-%m-%dT00:00:00Z')
   if (k,until) not in used:break
  else:continue
  if n>=limit:break
  p,note=query(h,until,targets);n+=1
  note.update(id=k,until=until,at=datetime.now(timezone.utc).isoformat())
  with (C/'attempts.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(note)+'\n')
  if p is None:
   print('stopped',note);break
  save(C/(k+'_'+day+'.local'),json.dumps(p,sort_keys=True).encode())
  seen.update(p['matches'])
  if n%10==0:print(n,'pages this round',len(seen),'hits',note['remaining'],'remaining',flush=True)
  if note['remaining'] is not None and note['remaining']<=2:
   print('quota pause',note);break
  if n<limit:time.sleep(1)
 seen,used=cached(roster,heads)
 pending=Counter(x['id'] for x in roster.values() if x['fix_id'] not in seen)
 print('pages',len(used),'found',len(seen),'parents',dict(Counter(map(len,seen.values()))),
       'pending',sum(pending.values()),'projects pending',len(pending),'largest',pending.most_common(4))
if __name__=='__main__':work(int(sys.argv[1]) if len(sys.argv)>1 else 0)
