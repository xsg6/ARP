"""Post hoc cross-tabulation only. No adjudication or change to previous classifications."""
from postcheck import D,read,save,sha,enforce,guard
from collections import Counter
import fcntl
P=D/'private-review'
def main():
 enforce();guard()
 locks=[(P/p).open() for p in ('jd58-isolated.lock','jd58-check.lock')]
 for f in locks:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 pin=sha(D/'jd58-isolated-check.json')
 assert pin=='973f76632af16e507a2e09c4720ed7aad455a8581ffcc1ab996cb66894223bd0'
 prior=read(D/'jd58-isolated-check.json');result=read(D/'jd58-isolated-result.json')
 assert sha(D/'jd58-isolated-result.json')==prior['parents']['jd58-isolated-result.json']
 dig=read(P/'jd58-isolated-digests.json');assert len(dig['jobs'])==294
 assert all(sha(P/'jd58-isolated'/f)==d for f,d in dig['jobs'].items())
 blocks=[]
 for k in 'AB':
  q=P/('jd58-isolated-observations-'+k+'.json')
  assert sha(q)==dig['packets'][k]
  full=read(q);assert len(full)==209
  rows={}
  for group in full:
   series=group['observations']
   if not series:continue
   assert [v['input_index'] for v in series]==list(range(1,15))
   classification=set();deltas=[]
   for v in series:
    i=v['input_index'];x=v['observed']
    assert x[0]==x[1]
    if i in result['mechanism']:
     assert v['original'][2]!=v['reference'][2]
     hit,=[name for name in ('reference','original') if x[2]==v[name][2]]
     classification.add(hit)
    if i in result['public'] and x[0]!=v['reference'][0]:deltas.append(i)
   flag,=classification
   assert deltas in ([],[11,12])
   rows[group['case']]=(flag,bool(deltas))
  blocks.append(rows)
 assert blocks[0]==blocks[1] and len(rows)==18
 assert sum(t for f,t in rows.values())==prior['overlap']==4
 tab={f:{'regression' if b else 'no_observed_difference':sum(v==(f,b) for v in rows.values())
         for b in (True,False)} for f in ('reference','original')}
 assert all(sum(v.values())==result['counts'][f] for f,v in tab.items())
 out=dict(verified=pin,program=sha(D/'jd58_overlap.py'),defects=1,changes=18,
          table=tab,new_labels=0,analysis='post hoc descriptive cross-tabulation')
 save(D/'jd58-overlap.json',out)
 print(tab)
if __name__=='__main__':main()
