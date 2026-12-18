"""No imputation. Evaluate widths of remaining differences, not correctness outcomes."""
from audit import *
from collections import Counter
from statistics import mean
from random import Random
def avg(xs):return mean(xs) if xs else 0
def evaluate(links,order,k):
    s=set(order[:k]);z=[len(v-s) for v in links.values()]
    return dict(n=len(s),worst=max(z,default=0),avg=avg(z),widths=z)
def random_control(links,plan):
    rng=Random(plan['seed'])
    hist={k:Counter() for k in BUDGETS};sums=dict.fromkeys(BUDGETS,0)
    for _ in range(REPS):
        order=plan['available'][:];rng.shuffle(order)
        for k in BUDGETS:
            ss=set(order[:k]);w=[len(v-ss) for v in links.values()]
            hist[k][max(w,default=0)]+=1;sums[k]+=sum(w)
    ret={}
    for k,f in hist.items():
        mu=sum(n*i for i,n in f.items())/REPS
        se=math.sqrt(sum(n*(i-mu)**2 for i,n in f.items())/((REPS-1)*REPS))
        ret[k]=dict(n=min(k,len(plan['available'])),worst=mu,avg=sums[k]/(REPS*max(1,len(links))),
                    histogram=dict(sorted(f.items())),se=se)
    return ret
def oracle(links,names,feasible):
    k=min(5,len(names));count=math.comb(len(names),k)
    floor=max([0]+[len(v)-k for v in links.values()])
    if count>1000000:return dict(count=count,lower=floor,upper=feasible,exact=False)
    hist=Counter();best=math.inf;witness=None
    for sub in combinations(names,k):
        s=set(sub);m=max((len(v-s) for v in links.values()),default=0);hist[m]+=1
        if m<best:best=m;witness=list(sub)
    assert sum(hist.values())==count and floor<=best<=feasible
    return dict(count=count,exact=True,lower=best,upper=best,witness=witness,histogram=dict(sorted(hist.items())))
def priority(data,allpairs,plan):
    rows=data['vectors'];links={k:diff(v) for k,v in allpairs.items()}
    widths={k:len(v) for k,v in links.items()};items=[]
    for i,x in enumerate(plan['policies']['balance']['order'],1):
        affected=[k for k,v in links.items() if x in v]
        old=max(widths.values(),default=0)
        gain=sum(2*widths[k]-1 for k in affected)
        for k in affected:widths[k]-=1
        items.append(dict(rank=i,id=x,affected=affected,frequency=sum(x in r['missing'] for r in rows.values()),
                         squared_drop=gain,prior_max=old,remaining_max=max(widths.values(),default=0)))
    def row(m):return next(v for v in rows.values() if m in v['aliases'])
    focus={}
    for cap in ('180','600'):
        c=contrast(row('light_'+cap),row('q_only_'+cap))
        focus[cap]=dict(**c,review=sorted(diff(c),key=tie))
    return dict(unit='bug|source|zero-based candidate',status='unadjudicated',all_balance=items,focus=focus,
                not_first=sorted(set(data['scores'])-set(plan['available'])))
def main():
    t=tick();data=read(D/'identities.json');plans=read(D/'selections.json')
    rows=data['vectors'];ap=pairs(rows);links={k:diff(v) for k,v in ap.items()}
    save('comparisons',ap);save('priority',priority(data,ap,plans['all']))
    out={}
    for tag,plan in plans.items():
        test={k:v for k,v in links.items() if tag=='all' or tag in k.split(' vs ')}
        policies={m:{k:evaluate(test,p['order'],k) for k in BUDGETS} for m,p in plan['policies'].items()}
        policies['random']=random_control(test,plan)
        out[tag]=dict(test=list(test),policies=policies,
            unseen=sorted(set().union(*test.values())-set(plan['available'])))
    save('evaluation',out)
    summary={}
    for m in RULES+('random',):
        overall=out['all']['policies'][m];folds=[out[k]['policies'][m] for k in rows]
        summary[m]={k:dict(worst=overall[k]['worst'],avg=overall[k]['avg'],
            held_worst=avg([v[k]['worst'] for v in folds]),held_avg=avg([v[k]['avg'] for v in folds])) for k in BUDGETS}
    exact=oracle(links,plans['all']['available'],min(summary[m][5]['worst'] for m in RULES))
    def win(m,refs):
        return all(summary[m][5]['worst']<summary[r][5]['worst'] and
                   summary[m][5]['held_worst']<=summary[r][5]['held_worst'] for r in refs)
    decision=dict(balance=win('balance',DIRECT+('random',)),semantic=win('b_multi',('balance','b_light','b_single','b_mean')))
    save('summary',dict(run_id=RUN,vectors=len(rows),pairs=len(ap),through=len(data['scores']),
        available=len(plans['all']['available']),influential=len(set().union(*links.values())),
        metrics=summary,exact=exact,decision=decision,elapsed_ns=tick()-t,finished=stamp(),
        files={p.name:sha(p) for p in sorted(D.glob('*.json'))}))
    print(stamp(),decision)
if __name__=='__main__':main()
