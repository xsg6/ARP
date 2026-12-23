"""Chapter 3 paired inference from the frozen sufficient statistics. No training."""
from fractions import Fraction as F
from collections import Counter,defaultdict
from pathlib import Path
import sys,os,json,math,itertools,time,csv,io,platform,hashlib
import numpy as np
import scipy
from scipy.stats import t as student
from datetime import datetime,timezone
if not __debug__:raise SystemExit('assertions required')
D=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def emit(k,b):
    p=D/k
    if p.exists():assert p.read_bytes()==b
    else:
        with p.open('xb') as fp:fp.write(b)
def stamp():return datetime.now(timezone.utc).isoformat()
def exact(delta):
    v=[x for x in delta if x]
    if not sum(v):return 1.
    den=math.lcm(*(d.denominator for d in v))
    w=[int(x*den) for x in v]
    # Meet in the middle, counting both tails of abs(sum).
    from bisect import bisect_left,bisect_right
    def signs(vals):
        sums=[0]
        for i in vals:sums=[t+j for t in sums for j in (i,-i)]
        return sums
    lim=abs(sum(w));h=len(w)//2
    r=sorted(signs(w[h:]))
    count=sum(bisect_right(r,-lim-t)+len(r)-bisect_left(r,lim-t) for t in signs(w[:h]))
    return count/(1<<len(w))
def mc(d):
    n=sum(i!=0 for i in d)
    k=min(sum(i>0 for i in d),sum(i<0 for i in d))
    return min(1.,2*sum(math.comb(n,i) for i in range(k+1))/(1<<n))
def ci(v):return list(map(float,np.quantile(v,[.025,.975])))
def boot(x,seed):
    return ci(np.random.default_rng(seed).choice(np.asarray(x,dtype=float),size=(3000,len(x))).mean(axis=1))
def holm(rows,key):
    a=sorted(rows,key=lambda r:r['p'] if r['p'] is not None else 1.)
    prev=0.
    for i,r in enumerate(a):
        if r['p'] is None:r[key]=None;continue
        prev=min(1.,max(prev,r['p']*(len(rows)-i)))
        r[key]=prev
def wins(d):
    return [sum(bool(i>0) for i in d),sum(bool(i==0) for i in d),sum(bool(i<0) for i in d)]
def make(family,name,n,diff,p,interval=None,**more):
    return dict(family=family,contrast=name,n=n,delta=float(diff),p=p,ci=interval,**more)
def holdout(inp):
    result={}
    for g in ('Qwen','DeepSeek'):
        rows=[v for v in inp if v['generator']==g]
        dif=[F(1,v['multi'])-F(1,v['single']) for v in rows]
        projects=['Cli','Collections','Compress','JacksonDatabind','JacksonXml','Jsoup','JxPath']
        d={}
        for p in projects:
            rest=[t for t,v in zip(dif,rows) if v['defect'].split('-')[0]!=p]
            d[p]=float(sum(rest)/len(rest)) if rest else None
        k=sum(t!=0 for t in dif)
        result[g]=dict(n=len(rows),nonzero=k,wtl=wins(dif),p=exact(dif),minimum_p=min(1.,2/(1<<k)),
                       delta=float(sum(dif)/len(rows)),without_project=d)
    assert [v['n'] for v in result.values()]==[15,7]
    return result
def auc(observations,kind):
    by={'passed':0,'tests_failed':1}
    sub=[v for v in observations if by.get(v[1],2)<=kind]
    keys=sorted({v[0] for v in sub});n=len(keys)
    x=np.array([[keys.index(v[0]),*v[2:]] for v in sub],dtype=np.int64)
    pos=x[x[:,1]==1];neg=x[x[:,1]==0]
    assert len(sub)==[73,961,4370][kind] and len(pos)==58
    plus=np.bincount(pos[:,0],minlength=n)
    minus=np.bincount(neg[:,0],minlength=n)
    def matrix(j):
        a,b=pos[:,j,None],neg[None,:,j]
        s=2*(a>b)+(a==b)
        z=np.zeros((n,n),dtype=np.int64)
        np.add.at(z,(pos[:,0,None],neg[None,:,0]),s)
        return z/2
    left=matrix(2);right=matrix(3)
    def val(w):
        den=(w@plus)*(w@minus)
        score=np.einsum('ij,ij->i',w@(left-right),w)
        return score[den>0]/den[den>0]
    delta=float((left-right).sum()/(len(pos)*len(neg)))
    selection=np.random.default_rng(20261208).choice(n,(1000,n))
    w=np.zeros((1000,n),dtype=float)
    np.add.at(w,(np.arange(1000)[:,None],selection),1.)
    est=val(w)
    j=val(1.-np.eye(n))
    p=None;se=None
    if len(j)==n and min(np.count_nonzero(plus),np.count_nonzero(minus))>=2:
        se=float(math.sqrt((n-1)/n*sum((j-j.mean())**2)))
        if se>0:p=float(2*student.sf(abs(delta)/se,n-1))
    return make('auc',['passing','compilable','all_known'][kind],n,delta,p,ci(est),
        full=float(left.sum()/(len(pos)*len(neg))),passing=float(right.sum()/(len(pos)*len(neg))),
        candidates=len(sub),positive_defects=int((plus>0).sum()),negative_defects=int((minus>0).sum()),valid=len(est),se=se)
abbr={'A':'full-fusion-10-attention-rank','S':'full-fusion-1-mean-rank','M':'full-fusion-10-mean-rank',
      'P':'passing-fusion-10-attention-rank','Q':'passing-fusion-1-mean-rank',
      'F':'full-fusion-5-attention-rank','G':'full-fusion-5-mean-rank',
      'B':'full-fusion-2-attention-rank','C':'full-fusion-2-mean-rank',
      'E':'full-edit_large-10-attention-rank','N':'full-fusion-10-attention-no_rank'}
def paired(fold,a,b):
    return [(v['ranks'][abbr[a]],v['ranks'][abbr[b]]) for n,v in sorted(fold.items()) if v['correct']]
def ranking(folds):
    out=[]
    for k in ['SQ','AP','AS','MS','AM','AF','MG','FB','GC','AE','AN']:
        name='-'.join(k)
        rs=paired(folds['primary'],*k)
        assert len(rs)==23 and min(min(r) for r in rs)>0
        d=[F(1,x)-F(1,y) for x,y in rs]
        out.append(make('mrr',name,len(d),sum(d)/len(d),exact(d),boot(d,20261208),
             wtl=wins(d),left=float(sum(F(1,x) for x,y in rs)/len(d)),right=float(sum(F(1,y) for x,y in rs)/len(d))))
        for cutoff in (1,5):
            diff=[int(x<=cutoff)-int(y<=cutoff) for x,y in rs]
            out.append(make('topk',name+'@'+str(cutoff),len(rs),sum(diff)/len(rs),mc(diff),wtl=wins(diff),
                            left=sum(x<=cutoff for x,y in rs),right=sum(y<=cutoff for x,y in rs)))
    for k in ['AS','MS','AM']:
        acc={};ds=[]
        for fold,v in sorted(folds.items()):
            if fold=='primary':continue
            a=[F(1,x)-F(1,y) for x,y in paired(v,*k)]
            assert a
            acc[fold[5:]]=a;ds.extend(a)
        means=[sum(a)/len(a) for a in acc.values()]
        assert len(means)==6
        out.append(make('lopo','-'.join(k),6,sum(means)/6,exact(means),wtl=wins(means),
              n_defects=len(ds),weighted=float(sum(ds)/len(ds)),
              folds={j:[len(a),float(sum(a)/len(a))] for j,a in acc.items()}))
    return out
def timings(cold):
    v=cold['data'];eligible=cold['eligible'];out=[]
    assert len(v)==197 and len(eligible)==23
    avg=np.asarray([[(s+t)/2 for s,t,h in v[b]] for b in sorted(v)])
    delta=avg[:,1:]-avg[:,0,None]
    rng=np.random.default_rng(20261223)
    total=199999;cnt=np.zeros(4,dtype=int)
    observed=np.abs(delta.sum(axis=0))
    for start in range(0,total,1000):
        shape=(min(1000,total-start),len(v))
        flips=(rng.integers(0,2,size=shape,dtype=np.int8)*2-1).astype(float)
        cnt+=(np.abs(flips@delta)>=observed-1e-9).sum(axis=0)
    base={(b,i) for b in v for i in v[b][0][2]}
    assert len(base)==56
    for idx,s in enumerate(['A','P','S','ComPass']):
        current={(b,i) for b in v for i in v[b][idx+1][2]}
        assert all(b in eligible for b,_ in current|base)
        dd=[int(bool(v[b][idx+1][2]))-int(bool(v[b][0][2])) for b in eligible]
        p=float((cnt[idx]+1)/(total+1));dt=delta[:,idx]
        out.append(make('seconds',s+'-gen',len(v),np.mean(dt),p,boot(dt,20261209),
                 tail=int(cnt[idx]),mcse=math.sqrt(p*(1.-p)/total),wtl=wins(dt.tolist()),total=float(sum(dt))))
        out.append(make('coverage',s+'-gen',len(dd),sum(dd)/len(dd),mc(dd),wtl=wins(dd),kept=len(current),
                      hit=sum(bool(v[b][idx+1][2]) for b in eligible),added=len(current-base),lost=len(base-current)))
    return out
def main():
    assert os.sched_getaffinity(0)=={35} and os.environ['CUDA_VISIBLE_DEVICES']=='' and os.nice(0)>=15
    assert sha(D/'paired.json')=='ad28c5dc260a9f6fec9b446c266f2a74fe2ccc387577d2d4b0fef5197877fdc9'
    assert sha(D/'PLAN.md')=='578cd96f7a80f96ce5db4c4fc84334c1c50c03ad98ee6248c742f87ef9abdaf1'
    print('START',stamp(),platform.python_version(),np.__version__,scipy.__version__,'single CPU 35, GPU off')
    assert exact([F(0),F(1,3),F(-1,3)])==1 and exact([F(1,2)]*6)==.03125 and mc([1]*6)==.03125
    sample=[dict(p=x) for x in (.01,.013,.06,None)]
    holm(sample,'q')
    assert [x['q'] for x in sample]==[.04,.04,.12,None]
    v=read(D/'paired.json')
    h=holdout(v['held'])
    r=[auc(v['auc'],k) for k in range(3)]+ranking(v['folds'])+timings(v['cold'])
    sizes=Counter(v['family'] for v in r)
    assert sizes==dict(auc=3,mrr=11,topk=22,lopo=3,seconds=4,coverage=4)
    for f in sizes:holm([k for k in r if k['family']==f],'holm')
    holm(r,'holm47')
    assert len(r)==47 and sum(k['p'] is None for k in r)==1 and r[0]['p'] is None
    print('FAMILIES',dict(sizes),'UNESTIMABLE',sum(k['p'] is None for k in r))
    result=dict(old_main=h,codes=abbr,tests=r)
    emit('results.json',(json.dumps(result,indent=1,allow_nan=False)+'\n').encode())
    buf=io.StringIO()
    cols=['family','contrast','n','delta','lower','upper','p','holm','holm47','positive','tie','negative']
    table=csv.DictWriter(buf,cols,lineterminator='\n')
    table.writeheader()
    for v in r:
        a,b=v['ci'] or [None,None]
        w,t,l=v.get('wtl',[None]*3)
        table.writerow(dict({k:v[k] for k in ['family','contrast','n','delta','p','holm','holm47']},
                            lower=a,upper=b,positive=w,tie=t,negative=l))
    emit('tests.csv',buf.getvalue().encode('utf8'))
    print('DONE',stamp(),sha(D/'results.json'),sha(D/'tests.csv'))
if __name__=='__main__':main()
