"""E31. Frozen E1 composition versus E28 measured wall-clock differences."""
import os
os.environ['CUDA_VISIBLE_DEVICES']=''
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
 os.environ[k]='1'
from pathlib import Path
import random,sys,hashlib,json,platform
from collections import Counter,defaultdict
import numpy as np
if not __debug__:raise ValueError('assertions required')
D=Path(__file__).resolve().parent;E=D.parent/'e28'
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
M=['compile','parsed','duplicate','tests','passed']
def valid():
 lock=read(D/'lock.json');seal=read(D/'seal.json')
 assert lock['run']==seal['run'] and set(seal['files'])=={'lock.json','PLAN.md','analyze.py'}
 for k,v in seal['files'].items():assert sha(D/k)==v
 for k,v in lock['inputs'].items():assert sha(D.parent/k)==v
 assert lock['seed']==20261223 and lock['replicates']==5000
 assert len(set(lock['targets']))==len(lock['targets'])==70
 assert lock['generators']==['qwen','deepseek'] and lock['levels']==[10,20,50]
 assert sorted({b.split('-')[0] for b in lock['targets']})==lock['projects']
 return lock
def features(n,draws,parsed,dup,counts):
 assert 0<=n<=parsed<=draws and dup==parsed-n and n==sum(counts.values())
 return dict(compile=counts['compile_failed']/n if n else None,tests=counts['tests_failed']/n if n else None,
             passed=counts['passed']/n if n else None,parsed=parsed/draws if draws else None,duplicate=dup/draws if draws else None)
def extract(lock):
 w=read(E/'sealed.json');raw=read(E/'summary.json')['rows']
 e1={g:read(D.parent/'e1'/(g+'_events.json')) for g in lock['generators']}
 data=[]
 for c in w['cases']:
  b=c['bug'];g=c['gen'];events=e1[g][b]
  assert b in lock['targets'] and len(events)==len(c['levels']['50']['ids'])
  for k in lock['levels']:
   t=c['levels'][str(k)];ids=t['ids'];n=len(ids)
   v=raw[g][b][str(k)]
   assert v['origin']==t['origin'] and n==len(set(ids))==v['n']
   assert all(0<=j<len(events) for j in ids)
   count=Counter(events[j][1] for j in ids)
   assert set(count)<={'compile_failed','tests_failed','passed','test_timeout'}
   f=features(n,t['draws'],t['parsed'],t['duplicates'],count)
   r=dict(bug=b,project=b.split('-')[0],gen=g,k=k,origin=v['origin'],n=n,draws=t['draws'],valid=t['parsed'],duplicates=t['duplicates'],
          e1=dict(count),metrics=f,issues=v['issues'],fee=0,b0_ns=0,b3_ns=0,saved=0,known=0,wrong=0,unknown=0,
          timeout=0,config_fallback=0,current_pass=0,retained=True)
   if not n:
    assert r['origin']=='empty' and 'B0' not in v and 'B3' not in v
   else:
    a,z=v['B0'],v['B3'];assert a['fee']==z['fee']
    x,y=round(a['wall']*1e9),round(z['wall']*1e9)
    assert x>0 and y>0 and abs((a['total']-z['total'])-(x-y)/1e9)<1e-8
    r.update(b0_ns=x,b3_ns=y,saved=(x-y)/1e9,fee=a['fee'],known=len(a['known']),wrong=len(a['wrong']),unknown=len(a['unknown']),
      current_pass=len(a['passed']),retained=(a['known']==z['known'] and a['passed']==z['passed']),
      timeout=sum(n for arm in [a,z] for status,n in arm['terminal'].items() if status.endswith('timeout')),
      config_fallback=sum(t=='configuration' for t in z['parse'].values()))
    assert r['current_pass']==r['known']+r['unknown']+r['wrong']
   data.append(r)
 assert len(data)==420 and len(set((r['bug'],r['gen'],r['k']) for r in data))==420
 return sorted(data,key=lambda r:(r['bug'],r['gen'],r['k']))
def design(rows,allbugs,equal):
 ids={b:i for i,b in enumerate(allbugs)}
 freq=Counter(r['bug'] for r in rows)
 pi=np.array([ids[r['bug']] for r in rows],dtype=int)
 n=np.array([r['n']/10 for r in rows])
 controls=[np.ones(len(rows)),n,n*n]
 for cat in [[r['project'] for r in rows],[(r['gen'],r['k']) for r in rows]]:
  for label in sorted(set(cat))[1:]:controls.append([int(x==label) for x in cat])
 c=np.array(controls,float).T
 data=np.array([[r['saved']]+[10*r['metrics'][k] for k in M] for r in rows],float).reshape(len(rows),1+len(M))
 assert np.isfinite(data).all()
 wt=np.array([1/freq[r['bug']] if equal else 1 for r in rows])
 return c,data,pi,wt
def slopes(design,multiplicity):
 c,data,idx,wt=design
 if not len(idx) or not multiplicity[idx].any():return [None]*len(M)
 w=np.sqrt(wt*multiplicity[idx])[:,None];z=c*w;y=data*w
 coef,_,rank,_=np.linalg.lstsq(z,y,rcond=None)
 if rank!=c.shape[1]:return [None]*len(M)
 residual=y-z@coef;predictors=residual[:,1:]
 ss=(predictors**2).sum(axis=0)
 prod=predictors.T@residual[:,0]
 return [float(b/a) if a>0 and np.linalg.matrix_rank(np.column_stack((z,y[:,j+1])))==z.shape[1]+1 else None
         for j,(a,b) in enumerate(zip(ss,prod))]
def interval(v):
 if len(v)!=5000 or None in v:return None
 a=sorted(v);return [a[124],a[4874]]
def models(data,lock):
 names=lock['targets'];ones=np.ones(len(names));strata=defaultdict(list)
 for i,b in enumerate(names):strata[b.split('-')[0]].append(i)
 ordered=[r for r in data if r['n']]
 main=[r for r in ordered if r['k'] in (10,20)]
 groups={'main':main,'new':[r for r in main if r['origin']=='E28'],'equal':main,'historical':[r for r in ordered if r['k']==50]}
 for g in lock['generators']:groups[g]=[r for r in main if r['gen']==g]
 for k in (10,20):groups['k'+str(k)]=[r for r in main if r['k']==k]
 for p in lock['projects']:groups['omit_'+p]=[r for r in main if r['project']!=p]
 designs={k:design(rows,names,k=='equal') for k,rows in groups.items()}
 result={}
 for tag,rows in groups.items():
  f=M if tag in ('main','historical') else M[:1]
  fits=slopes(designs[tag],ones)
  result[tag]=dict(n=len(rows),bugs=len({r['bug'] for r in rows}),point=dict(zip(f,fits)),columns=int(designs[tag][0].shape[1]))
 rng=random.Random(lock['seed']);draws={k:defaultdict(list) for k in ('main','new','equal','historical')}
 for j in range(lock['replicates']):
  ids=[rng.choice(level) for level in strata.values() for _ in level]
  weights=np.bincount(ids,minlength=len(names))
  for tag,history in draws.items():
   beta=slopes(designs[tag],weights)
   for key,val in zip(result[tag]['point'],beta):history[key].append(val)
 for tag,r in draws.items():
  result[tag].update(ci={k:interval(v) for k,v in r.items()},missing={k:v.count(None) for k,v in r.items()})
 return result
def gate(stats):
 p=stats['main']['point']['compile'];ci=stats['main']['ci']['compile']
 tests=[q['point']['compile'] for tag,q in stats.items() if tag not in ('historical','main')]
 return bool(p and ci and p*ci[0]>0 and p*ci[1]>0 and all(v is not None and p*v>0 for v in tests))
def smoke():
 z=features(0,0,0,0,Counter());assert all(t is None for t in z.values())
 z=features(0,10,0,0,Counter());assert z['parsed']==0 and z['compile'] is None
 assert features(4,10,5,1,Counter(compile_failed=1,tests_failed=1,passed=1,test_timeout=1))['compile']==.25
 rows=[];bugs=['A-1','A-2','A-3','B-1','B-2','B-3']
 for i in range(40):
  p=bugs[i%6];n=i%7+1;g=i//5%2;k=i//2%2;v=(3*i%11)/10
  rows.append(dict(project=p[0],bug=p,n=n,gen=g,k=k,metrics={a:v if a=='compile' else 1 for a in M},saved=4+3*n-.2*n*n+(p[0]=='A')+4*g*k-7.5*v))
 for weighted in (False,True):
  des=design(rows,bugs,weighted)
  val=slopes(des,np.ones(6));assert abs(val[0]+.75)<1e-9 and val[1] is None
  assert slopes(des,np.zeros(6))==[None]*len(M)
 assert interval(list(range(5000)))==[124,4874] and interval([None]*5000) is None
 assert slopes(design([],bugs,False),np.ones(6))==[None]*len(M)
 assert not gate(dict(main=dict(point={'compile':1},ci={'compile':[-1,2]})))
 print('smoke passed')
def main():
 lock=valid();rows=extract(lock);m=models(rows,lock)
 obj=dict(run=lock['run'],seal=sha(D/'seal.json'),primary_stable=gate(m),models=m,rows=rows,unavailable=[100],additional_executions=0)
 file=D/'summary.json'
 if not file.exists():
  obj['environment']=dict(python=platform.python_version(),numpy=np.__version__,gpu=False,threads=1)
  with file.open('xb') as f:f.write((json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode())
 stored=read(file);stored.pop('environment');obj.pop('environment',None)
 assert stored==obj
 print('verified',sha(file))
if __name__=='__main__':
 if sys.argv[1:]==['smoke']:smoke()
 else:assert not sys.argv[1:];main()

