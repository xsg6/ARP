"""Independent paired MRR calculations, old-data checks and prospective planning."""
import math,random,csv,collections,itertools,hashlib,json,sys
from statistics import NormalDist,fmean
from pathlib import Path
from fractions import Fraction as F
D=Path(__file__).resolve().parent
SEED=20261224
def flip(values):
 vals=[abs(v) for v in values if v]
 total=abs(sum(values))
 units=math.lcm(*(v.denominator for v in vals))
 nums=[int(x*units) for x in vals];target=int(total*units)
 if len(nums)<=20:
  n=2**len(nums)
  hit=sum(abs(sum(s*x for s,x in zip(mask,nums)))>=target
          for mask in itertools.product((-1,1),repeat=len(nums)))
  return dict(mode='exact',n=n,p=hit/n)
 rng=random.Random(SEED)
 n=100000;hit=0
 for _ in range(n):
  mask=rng.getrandbits(len(nums))
  hit+=abs(sum(x if mask>>i&1 else -x for i,x in enumerate(nums)))>=target
 return dict(mode='simulation',n=n,p=(hit+1)/(n+1))
def holm(ps):
 out={};v=0
 for i,k in enumerate(sorted(ps,key=ps.get)):
  v=max(v,min(1,(len(ps)-i)*ps[k]));out[k]=v
 return out
def percentile(a,p):
 lo=math.floor((len(a)-1)*p);r=(len(a)-1)*p-lo
 return (1-r)*a[lo]+r*a[lo+1]
def interval(blocks):
 rand=random.Random(SEED);n=sum(map(len,blocks))
 x=sorted(sum(sum(rand.choices(b,k=len(b))) for b in blocks)/n for _ in range(10000))
 return [percentile(x,p) for p in [.025,.975]]
def summarize(rows):
 by=collections.defaultdict(list);ids=set();ds=[]
 for u in sorted(rows,key=lambda r:r['defect']):
  assert u['defect'] not in ids
  ids.add(u['defect'])
  a,b=map(int,(u['multi'],u['single']))
  assert 1<=min(a,b)<=max(a,b)<=int(u['pool'])
  v=F(1,a)-F(1,b);ds.append(v)
  by[u.get('project') or u['defect'].rsplit('-',1)[0]].append(v)
 if not ds:return {'eligible':0,'paired':{'p':1},'cluster':{'p':1},'status':'undefined'}
 groups=[[float(v) for v in b] for b in by.values()]
 return dict(eligible=len(ds),delta=float(sum(ds)/len(ds)),win=sum(t>0 for t in ds),tie=ds.count(0),
  loss=sum(t<0 for t in ds),nonzero=len(ds)-ds.count(0),paired=flip(ds),ci95=interval(groups),
  by_project={g:dict(n=len(b),delta=float(sum(b)/len(b))) for g,b in by.items()},
  leave_one_out={g:float((sum(ds)-sum(b))/(len(ds)-len(b))) for g,b in by.items() if len(ds)>len(b)},
  cluster=flip([sum(b) for b in by.values()]))
def analyze(rows):
 sources=['Qwen','DeepSeek']
 assert set(r['generator'] for r in rows)<=set(sources)
 out={s:summarize([r for r in rows if r['generator']==s]) for s in sources}
 for mode in ['paired','cluster']:
  h=holm({k:v[mode]['p'] for k,v in out.items()})
  for k,v in out.items():v[mode]['holm']=h[k]
 return out
def power():
 # Approximate design only, equal cluster sizes. Not an observed or post-hoc power claim.
 z=NormalDist().inv_cdf;rows=[]
 for target,sd,delta in itertools.product([.8,.9],[.15,.25],[.03,.05,.1]):
  size=((z(1-.025/2)+z(target))*sd/delta)**2
  rows.append(dict(power=target,assumed_sd=sd,delta=delta,independent=math.ceil(size),
      average5_icc10=math.ceil(size*1.4)))
 return dict(alpha_first_holm=.025,two_sided=True,unit='eligible defects per generator',
   method='normal approximation with hypothetical SD, design effect 1+(5-1)*0.1 for sensitivity',
   scenarios=rows,best_case_exact_two_sided={k:min(1,2**(1-k)) for k in range(1,11)})
def check(f):
 assert flip([F(0)])['p']==1 and flip([F(1)]*7)['p']==.015625
 assert holm({'a':.04,'b':.01})=={'a':.04,'b':.02}
 digest=hashlib.sha256(f.read_bytes()).hexdigest()
 assert digest=='96751efd249e127865eb140f24adf8e2901cc6abeb5df73971ec22f6305abeb4'
 inp=list(csv.DictReader(f.open(encoding='utf-8-sig')))
 rows=[r for r in inp if r['cohort']=='holdout' and r['labels']=='validated']
 assert all(int(r['assigned'])==323 and int(r['eligible'])==sum(s['generator']==r['generator'] for s in rows) for r in rows)
 result=analyze(rows)
 refs=list(csv.DictReader((f.parent/'mrr.csv').open(encoding='utf-8-sig')))
 for k,row in result.items():
  ref,=[t for t in refs if t['generator']==k and t['cohort']=='holdout' and t['labels']=='validated' and t['primary']=='1']
  for key in ('eligible','win','loss','tie','nonzero','delta'):
   assert abs(float(ref[key])-row[key])<1e-10
  assert row['paired']['p']==float(ref['p']) and row['paired']['holm']==float(ref['holm_primary'])
 return dict(historical_only=True,input_sha256=digest,seed=SEED,holdout=result,planning=power())
if __name__=='__main__':
 result=check(Path(sys.argv[1]))
 data=(json.dumps(result,sort_keys=True,indent=2)+'\n').encode()
 f=D/'scenarios.json'
 if not f.exists():f.write_bytes(data)
 assert f.read_bytes()==data
 print([(k,v['paired'],v['delta'],v['ci95']) for k,v in result['holdout'].items()])
 print(result['planning']['scenarios'][1])
