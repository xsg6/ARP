"""E30. Paired secondary analysis of the frozen E28 development measurements."""
import math,hashlib,json,random,sys
from pathlib import Path
from collections import Counter,defaultdict
if not __debug__:raise ValueError('enable assertions')
D=Path(__file__).resolve().parent
E=D.parent/'e28'
rd=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
G=('qwen','deepseek')
K=('10','20','50')
AB=('B0','B3')
def valid():
 lock=rd(D/'lock.json');seal=rd(D/'seal.json')
 assert lock['run']==seal['run'] and set(seal['files'])=={'lock.json','PLAN.md','paired.py'}
 assert all(sha(D/k)==v for k,v in seal['files'].items())
 assert all(sha(D.parent/k)==v for k,v in lock['inputs'].items())
 assert lock['seed']==20261223 and lock['draws']==5000
 assert all(sorted(rd(D.parent/'e1'/(g+'_frozen.json')))==lock['targets'] for g in G)
 return lock
def rate(x,y):
 return None if not x else 100*(x-y)/x
def sub(a,b):
 return None if a is None or b is None else a-b
def collect(lock):
 inp=rd(E/'summary.json')
 assert inp['missing']==[100] and set(inp['rows'])==set(G)
 bugs=lock['targets'];assert len(bugs)==len(set(bugs))==70
 assert {b.split('-')[0] for b in bugs}=={'Codec','Csv','Gson','JacksonCore'}
 data={b:{} for b in bugs}
 for g in G:
  assert sorted(inp['rows'][g])==bugs
  for b in bugs:
   for k in K:
    v=inp['rows'][g][b][k];n=v['n']
    r=data[b][g+k]=dict(n=n,origin=v['origin'],issues=v['issues'],ns=[0,0],fee=0,session=None,
     known=0,passed=0,unknown=0,wrong=0,fallback=0,timeouts=0,timeout_flags=0,retained=True,slower=0)
    if n==0:
     assert v['origin']=='empty' and not v['issues'] and not set(v)&set(AB)
     continue
    a,c=v['B0'],v['B3']
    assert a['fee']==c['fee']
    if a['session']!=c['session'] and 'cross_session' not in r['issues']:
     r['issues']=[*r['issues'],'cross_session']
    r['timeout_flags']=sum('_timeout_' in t for t in r['issues'])
    ns=[round(v[m]['wall']*1e9) for m in AB]
    assert all(t>0 for t in ns)
    assert all(sum(v[m]['terminal'].values())==n for m in AB)
    same=all(a[t]==c[t] and all(not a['caps'][cap][t] or c['caps'][cap][t] for cap in ('180','600')) for t in ('passed','known'))
    r.update(ns=ns,fee=a['fee'],session=a['session'] if a['session']==c['session'] else None,retained=same,slower=int(ns[1]>ns[0]),
     fallback=c['counts'].get('syntax_configuration',0),timeouts=sum(z for m in AB for y,z in v[m]['terminal'].items() if y.endswith('timeout')))
    for field in ('passed','known','wrong','unknown'):r[field]=len(a[field])
    assert r['known']+r['unknown']+r['wrong']==r['passed']
    assert r['fallback']==sum(v=='configuration' for v in c['parse'].values())
 return data
def pools(data,k):
 return [b for b,z in data.items() if all(z[g+k]['n'] for g in G)]
def fresh(z):
 a=[z[g+k] for g in G for k in K[:2]]
 return all(r['origin']=='E28' and r['n'] and r['session'] for r in a) and len({r['session'] for r in a})==1
def pairmask(data):
 common=[b for b in data if all(b in pools(data,k) for k in K[:2])]
 return dict(all=list(data),common=common,fresh=[b for b in common if fresh(data[b])],**{'both'+k:pools(data,k) for k in K})
def scalar(arr,names,levels):
 v={}
 for k in levels:
  for g in G:
   a,c=arr[g+k];x=sum(a[i] for i in names);y=sum(c[i] for i in names)
   v[g+k+'_pct']=rate(x,y);v[g+k+'_s']=(x-y)/1e9/len(names)
  for unit in ['_pct','_s']:v['gap'+k+unit]=sub(v['qwen'+k+unit],v['deepseek'+k+unit])
 if '10' in levels and '20' in levels:
  for field in (*G,'gap'):
   for unit in ['_pct','_s']:v[field+'_change'+unit]=sub(v[field+'20'+unit],v[field+'10'+unit])
 return v
def quant(x):
 if None in x:return None
 assert len(x)==5000
 a=sorted(x);return [a[124],a[4874]]
def estimate(data,names,levels,lock):
 if not names:return dict(n=0,missing=True)
 strata=defaultdict(list)
 for b in sorted(names):strata[b.split('-')[0]].append(b)
 arr={};desc={}
 for k in levels:
  for g in G:
   vals=[data[b][g+k] for b in names]
   arr[g+k]=tuple({b:data[b][g+k]['ns'][j] for b in names} for j in range(2))
   x,y=[sum(a.values())/1e9 for a in arr[g+k]]
   fee=math.fsum(v['fee'] for v in vals)
   w=desc[g+k]=dict(b0=x,b3=y,saved=x-y,fee=fee,fee_rate=rate(x+fee,y+fee),origins=dict(Counter(v['origin'] for v in vals)),
     issues=[b for b in names if data[b][g+k]['issues']],retained=all(v['retained'] for v in vals))
   for f in ('n','known','unknown','wrong','passed','fallback','timeouts','timeout_flags','slower'):w[f]=sum(v[f] for v in vals)
   for f in ('known','passed'):w[f+'_bugs']=sum(bool(v[f]) for v in vals)
 point=scalar(arr,names,levels)
 rng=random.Random(lock['seed']);boot=defaultdict(list)
 for _ in range(lock['draws']):
  bag=[rng.choice(group) for group in strata.values() for _ in group]
  for k,v in scalar(arr,bag,levels).items():boot[k].append(v)
 out=dict(n=len(names),by_project={p:len(v) for p,v in strata.items()},totals=desc,point=point,
          intervals={k:quant(v) for k,v in boot.items()},undefined_draws={k:v.count(None) for k,v in boot.items()})
 if len(levels)>1:
  out['mean_change']={g:{f:(desc[g+'20'][f]-desc[g+'10'][f])/len(names) for f in ('n','b0','b3')} for g in G}
  out['omit_project']={p:(scalar(arr,[b for b in names if b not in group],levels)['gap_change_pct'] if len(group)<len(names) else None) for p,group in strata.items()}
 return out
def verdict(groups):
 a=groups['all'];bounds=a['intervals']['gap_change_pct']
 point=a['point']['gap_change_pct']
 sign=(1 if point>0 else -1) if point else 0
 tests=list(a['omit_project'].values())+[groups[k].get('point',{}).get('gap_change_pct') for k in ('common','fresh')]
 return dict(excludes_zero=bool(bounds and (bounds[0]>0 or bounds[1]<0)),
  consistent=bool(sign) and all(v is not None and sign*v>0 for v in tests),
  integrity=all(not a['totals'][g+k]['issues'] and not a['totals'][g+k]['timeouts'] and a['totals'][g+k]['retained'] for g in G for k in K[:2]))
def main():
 lock=valid();data=collect(lock);sets=pairmask(data)
 coverage={k:dict(Counter(('both' if z['deepseek'+k]['n'] else 'qwen_only') if z['qwen'+k]['n'] else ('deepseek_only' if z['deepseek'+k]['n'] else 'empty') for z in data.values())) for k in K}
 groups={tag:estimate(data,ids,([tag[4:]] if tag.startswith('both') else (K if tag=='all' else K[:2])),lock) for tag,ids in sets.items()}
 gates=verdict(groups)
 obj=dict(run=lock['run'],seal=sha(D/'seal.json'),coverage=coverage,sets=sets,groups=groups,
          gates=gates,supported=all(gates.values()),missing=[100],new_validation=0,rows=data)
 t=D/'summary.json'
 if not t.exists():
  with t.open('xb') as out:out.write((json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=1,allow_nan=False)+'\n').encode())
 assert rd(t)==obj
 print('verified',sha(t),gates)
def smoke():
 assert rate(0,0) is None and quant([None]) is None
 assert quant(list(range(5000)))==[124,4874]
 x={'A':10,'B':90};u={'A':0,'B':90};z={'A':0,'B':0}
 arr={'qwen10':(x,u),'deepseek10':(x,x),'qwen20':(x,z),'deepseek20':(x,u)}
 obs=scalar(arr,['A','B'],K[:2])
 assert obs['qwen10_pct']==10 and obs['gap_change_pct']==80 and abs(obs['gap_change_s']-40e-9)<1e-15
 assert scalar(arr,['B','B'],K[:2])['gap_change_pct']==100
 a={g+k:dict(origin='E28',session='x',n=2) for g in G for k in K}
 assert fresh(a)
 a['deepseek20']['origin']='share10';assert not fresh(a)
 a['deepseek20'].update(session='y',origin='E28');assert not fresh(a)
 a['deepseek20']['n']=0;assert pairmask({'b':a})['common']==[]
 a['deepseek20'].update(n=2,session=None);assert not fresh(a)
 for value in (0,None):
  obj=dict(point=dict(gap_change_pct=value),intervals=dict(gap_change_pct=[-1,1]),omit_project={'X':None},totals={k:dict(retained=True,issues=[],timeouts=0) for k in a})
  assert not verdict(dict(all=obj,common=obj,fresh=obj))['consistent']
 print('smoke passed')
if __name__=='__main__':
 if sys.argv[1:]==['smoke']:smoke()
 else:assert not sys.argv[1:];main()

