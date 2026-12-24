"""Verify default-branch route coverage by query, including pages with no matches."""
from mirror_commits import inputs,sha,read,C,D,save,table,valid
from collections import Counter
from datetime import datetime
import csv,io,json,re,sys
def capture():
 r,h=inputs();ids={x['fix_id']:str(i) for i,x in r.items()}
 ledger=[json.loads(line) for line in (C/'attempts.jsonl').read_text().splitlines()]
 time={(q['id'],q['until']):q['at'] for q in ledger if q['http']==200 and q['transport']==0}
 b=io.StringIO(newline='');w=csv.writer(b,lineterminator='\n')
 w.writerow(['repo_id','until_utc','accessed_utc','count','page_sha256','rows'])
 for p in sorted(C.glob('*.local')):
  t=json.loads(p.read_bytes());k=t['repo_id'];u=t['until'];stamp=time[k,u]
  assert t['tip']==h[k]['tip']
  w.writerow([k,u,stamp,t['count'],t['page_digest'],' '.join(sorted((ids[f] for f in t['matches']),key=int))])
 save(D/'mirror-pages.csv',b.getvalue().encode())
def verify():
 r,h=inputs();pages=table('mirror-pages.csv');hits=set();ids=set()
 for t in pages:
  key=t['repo_id'];until=t['until_utc']
  assert datetime.fromisoformat(t['accessed_utc']).tzinfo and 0<=int(t['count'])<=100
  assert key in h and re.fullmatch('[0-9a-f]{64}',t['page_sha256'])
  assert (key,until) not in ids;ids.add((key,until))
  rows=t['rows'].split();assert len(set(rows))==len(rows)<=int(t['count'])
  for i in rows:
   assert r[int(i)]['id']==key;hits.add((i,key,until))
 approved={(t['index'],t['repo_id'],t['until_utc']) for t in table('mirror-lineage.csv') if t['route']=='default'}
 assert approved<=hits and {i for i,k,u in approved}=={i for i,k,u in hits}
 assert len(pages)==64 and len(approved)==197 and {k for k,u in ids}==set(h)
 print('queries',len(pages),'default hits',len(approved),'empty',sum(not x['rows'] for x in pages))
if __name__=='__main__':
 if sys.argv[1:]==['export']:capture()
 verify()
