"""E17 fixed summaries. Positive differences favor multi."""
from pool import *

def metrics(vals):
    n=len(vals);pos=sum(y for p,y in vals);neg=n-pos
    if not n:return dict(n=0,pos=0)
    rank=sorted(vals,reverse=True);seen=tp=auc=ap=0
    for p in sorted({x[0] for x in rank},reverse=True):
        group=[y for q,y in rank if q==p];h=sum(group)
        auc+=(len(group)-h)*(tp+0.5*h)
        seen+=len(group);tp+=h;ap+=h*tp/seen
    return dict(n=n,pos=pos,rate=pos/n,avg=mean(p for p,y in vals),
       brier=mean((p-y)**2 for p,y in vals),
       logloss=mean(-math.log(max(1e-15,p if y else 1-p)) for p,y in vals),
       roc=auc/(pos*neg) if pos and neg else None,ap=ap/pos if pos and neg else None)
def deletion(d,avg=False):
    reduce=mean if avg else math.fsum
    def drop(b):return reduce(x for k,x in d.items() if k!=b)
    groups={p:reduce(x for k,x in d.items() if project(k)!=p) for p in BLOCKS}
    vals=[drop(b) for b in d]
    return dict(delta=reduce(d.values()),min_bug=min(vals),max_bug=max(vals),projects=groups,
                stable=min(reduce(d.values()),min(vals),min(groups.values()))>0)
def known(r):return bool(r['hit'] and r['hit'][-1]==1)
def analyze(g):
    lock=read(D/'lock.json')
    ev=take('e1/'+g+'_events.json',lock['after'])
    pr=read(D/(g+'_predictions.json'))
    labs={};cases={};yes=set();correct=set()
    for b,v in ev.items():
        passed=[i for i,a in enumerate(v) if a[1]=='passed']
        good=[i for i in passed if v[i][2]==1]
        if passed:yes.add(b)
        if good:correct.add(b)
        labs[b]=dict(n=len(v),passed=passed,known=good,unknown=[i for i in passed if v[i][2] is None],
                     timeout=sum(a[1]=='test_timeout' for a in v))
    ids=sorted(ev);nz=[b for b in ids if ev[b]]
    groups={'nonempty':nz,'all':ids}
    for k in BLOCKS:
        groups[k]=[b for b in nz if project(b)==k]
        groups[k+'_all']=[b for b in ids if project(b)==k]
    tab={k:{m:metrics([(pr[m][b]['p'],int(b in yes)) for b in bugs]) for m in METHODS} for k,bugs in groups.items()}
    losses={b:{m:(pr[m][b]['p']-int(b in yes))**2 for m in METHODS} for b in nz}
    pair={m:deletion({b:v[m]-v['multi'] for b,v in losses.items()},True) for m in METHODS[:-1]}
    skip={'no_gate':set()}
    for m in METHODS:skip[m]={b for b in ids if pr[m][b]['skip']}
    ab={m:dict(n=len(s),lost=sorted(s&yes),known_lost=sorted(s&correct),
               kept=len(yes-s),retention=len(yes-s)/len(yes) if yes else None) for m,s in skip.items()}
    cells={}
    for k in FLOWS:
        for c in CAPS:
            rows=read(D/(g+'_'+k+'_'+str(c)+'.json'))
            mt={};a=rows['no_gate'];target=rows['multi']
            for m,db in rows.items():
                v=list(db.values())
                gap=[bounds(db[b]['hit'],a[b]['hit']) for b in ids]
                lower,upper=map(sum,zip(*gap))
                lost=[b for b in ids if a[b]['hit'] and not db[b]['hit']]
                klost=[b for b in ids if known(a[b]) and not known(db[b])]
                rt=dict(hit=sum(bool(r['hit']) for r in v),known=sum(known(r) for r in v),
                    unknown=sum(bool(r['hit'] and r['hit'][-1] is None) for r in v),lost=lost,known_lost=klost,
                    bound=[lower,upper],spent=math.fsum(r['spent'] for r in v),gate=math.fsum(r['gate'] for r in v),
                    pass_censored=mean(r['hit'][2] if r['hit'] else c for r in v),
                    known_censored=mean(r['hit'][2] if known(r) else c for r in v),
                    cut=sum(r['cut'] is not None for r in v),completed=sum(len(r['done']) for r in v),
                    safe=not ab[m]['lost'] and not lost and not klost and lower>=0)
                mt[m]=rt
            refs=['no_gate']+[m for m in BASE if mt[m]['safe']]
            comp={}
            for m,db in rows.items():
                if m=='multi':continue
                v=deletion({b:db[b]['spent']-target[b]['spent'] for b in ids})
                v['bound']=list(map(sum,zip(*(bounds(target[b]['hit'],db[b]['hit']) for b in ids))))
                comp[m]=v
            ok=mt['multi']['safe'] and all(comp[m]['stable'] and comp[m]['bound'][0]>=0 for m in refs)
            cells[k+'_'+str(c)]=dict(metrics=mt,paired=comp,required=refs,success=ok)
    save(g+'_cases',dict(labels=labs,loss=losses))
    return dict(pools=len(ids),nonempty=len(nz),passed=len(yes),known=len(correct),
                unknown=sum(len(v['unknown']) for v in labs.values()),timeouts=sum(v['timeout'] for v in labs.values()),
                prediction=tab,paired=pair,skip=ab,service=cells)
def main():
    results={g:analyze(g) for g in G}
    sem=all(r['paired'][m]['stable'] for r in results.values() for m in BASE)
    multi=sem and all(r['paired'][m]['stable'] for r in results.values() for m in ('single','mean'))
    service=all(x['success'] for r in results.values() for x in r['service'].values())
    decision=dict(semantic=sem,weighted=multi,screening=service)
    save('summary',dict(results=results,decision=decision,run_sha=sha(D/'run.json')))
    print(stamp(),decision)
if __name__=='__main__':main()
