"""Descriptive contrasts on already archived rankings. No labels from the new review."""
from prepare import *
from statistics import median,mean
from transformers import AutoTokenizer
import csv
frozen,blocks=check()
assert read(D/'coverage.json')['rows']==219
root=D.parent.parent/'models'/'Qwen2.5-Coder-1.5B-Instruct'
tok=AutoTokenizer.from_pretrained(root,local_files_only=True)
out={'tokenizer':sha((root/'tokenizer.json').read_bytes()),'groups':[]}
def dims(r):
 tokens=tok.encode(r['window'][1],add_special_tokens=False)
 n=len(tokens[:512]) or 1
 k=len({max(1,n*j//10) for j in range(1,11)})
 def count(text):return sum(bool(l.strip()) and not l.startswith('// region ') for l in text.splitlines())
 return n,int(k<10),int(max(count(r['original']),count(r['patch']))>1),int(len(tokens)>512)
def summary(rows):
 v=[u['delta'] for u in rows if u['delta'] is not None]
 return dict(nonempty=len(rows),eligible=len(v),win=sum(t>0 for t in v),tie=v.count(0),loss=sum(t<0 for t in v),delta=round(mean(v),8) if v else None)
for i,name in enumerate(models):
 d=X/'pools'/name
 order={};pools=collections.defaultdict(list);obs=[];allrows=[]
 for j in blocks:
  for r in readblock(frozen,d,i,j,'validate'):
   assert r['defect'] in blocks[j]
   pools[r['defect']].append(r)
  for r in readblock(frozen,d,i,j,'predict'):
   if r['arm'] in ('single','multi'):order[r['defect'],r['arm']]=r['order']
 for b,rows in pools.items():
  dx=list(map(dims,rows));allrows.extend(dx)
  good={r['id'] for r in rows if r['correct']==1 and r['status']=='passed'}
  rank=[]
  for a in ('multi','single'):
   q=order[b,a]
   assert len(rows)==len(q)==len(set(q)) and set(q)=={r['id'] for r in rows}
   rank.append(min((j+1 for j,cid in enumerate(q) if cid in good),default=None))
  v=1/rank[0]-1/rank[1] if good else None
  obs.append(dict(defect=b,n=len(rows),short=median([r[0] for r in dx])<=32,multiline=2*sum(t[2] for t in dx)>=len(rows),duplicate=any(t[1] for t in dx),ranks=rank,delta=v))
 assert len(allrows)==[7014,5158][i]
 s=summary(obs);assert s['eligible']==[15,7][i] and abs(s['delta']-[.027956488,.041269841][i])<1e-7
 ans=dict(candidates=len(allrows),position_repeats=sum(z[1] for z in allrows),multiline_candidates=sum(z[2] for z in allrows),min_tokens=min(z[0] for z in allrows),truncated=sum(z[3] for z in allrows),total=s)
 for key in ['short','multiline','duplicate']:
  ans[key]=[summary([r for r in obs if r[key]==k]) for k in [False,True]]
 save(P/('diagnosis-'+str(i)+'.json'),obs)
 out['groups'].append(ans)
 print(i,ans)
save(D/'diagnostic.json',out)
