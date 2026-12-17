"""E6 serial development replay. Original outcomes are opened only after M1."""
from prepare import D,E,F,G,read,sha,old,save,stamp,os,sys,RID,REG,INPUT
from pathlib import Path
from math import fsum
MODES=('guard','direct','guard_ready','direct_ready')
BASE=('light','cheap','light32','lex','win','multi')
def newplan(g,b,z,p):
    new=dict(order=p['order'],keep=p['keep'],arms={})
    base=p['arms']['cheap']['prep']
    for m in MODES:
        name=m.split('_')[0]
        a=z['data'][g]['arms'][name]
        ns=a['compute_ns']
        if name=='guard':ns+=p['arms']['win']['ns']
        if a['needs_source'] and not m.endswith('_ready'):ns+=z['checkout_ns']+z['cleanup_ns']
        new['arms'][m]=dict(groups=a['groups'],ns=ns,prep=base)
    return new
def assess(g,sets):
    original=read(E/(g+'_plans.json'))
    plans={b:newplan(g,b,z,original[b]) for b,z in sets.items()}
    events=old.outcomes(g)
    totals={}
    for cap in old.B:
        rr={m:{b:old.trial(p,m,events[b],cap) for b,p in plans.items()} for m in MODES}
        save(g+'_'+cap,rr)
        previous=read(E/(g+'_'+cap+'.json'))
        stats={m:old.summarize(rr[m],events,plans,m) for m in MODES}
        for m in BASE:
            stats[m]=old.summarize(previous[m],events,original,m)
        paired={}
        for m in MODES:
            paired[m]={}
            for k in BASE+MODES:
                if k==m:continue
                out=old.compare(rr[m],previous[k] if k in BASE else rr[k])
                diff=out.pop('paired_seconds')
                out.pop('delete_one')
                out['omit_project']={pr:fsum(v for b,v in diff.items() if b.split('-')[0]!=pr) for pr in old.P}
                paired[m][k]=out
        totals[cap]=dict(stats=stats,paired=paired)
    passed={}
    for m in MODES:
        safe=all(not totals[c]['stats'][m][d][s] for c in old.B for d in ('static','dynamic') for s in ('passed','known'))
        stable=all(totals[c]['paired'][m][k]['advance'] for c in ('180','600') for k in BASE[:3])
        passed[m]=safe and stable
    return dict(budgets=totals,screen=passed)
def run():
    assert __debug__ and not os.environ['CUDA_VISIBLE_DEVICES'] and os.nice(0)>=10
    proof=read(D/'sealed.json')
    for k in ('membership','lock'):assert sha(D/(k+'.json'))==proof[k]
    lock=read(D/'lock.json')
    assert lock['plan']==REG==sha(D/'PLAN.md') and lock['script']==sha(D/'prepare.py')
    assert lock['inputs']==INPUT and lock['run_id']==RID
    assert lock['replay']==sha(D/'replay.py') and lock['evaluator']==sha(Path(F.__file__))
    assert not (D/'run.json').exists() and not any(D.glob('qwen_*.json'))
    for k,h in INPUT.items():assert sha(D.parent/k)==h
    for k,h in read(E/'run.json')['artifacts'].items():assert sha(E/k)==h
    sets=read(D/'membership.json')
    assert len(sets)==70 and all(set(read(E/(g+'_plans.json')))==set(sets) for g in G)
    start=stamp()
    result={g:assess(g,sets) for g in G}
    screen={m:all(result[g]['screen'][m] for g in G) for m in MODES}
    ahead=all(result[g]['budgets'][c]['paired']['guard']['direct']['advance'] for g in G for c in ('180','600'))
    save('summary',result)
    artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}
    save('run',dict(run_id=RID,phase='development',script=sha(D/'replay.py'),artifacts=artifacts,
                    started=start,finished=stamp(),nice=os.nice(0),gpu=False,screen=screen,
                    guard_over_direct=ahead,decision='candidate' if screen['guard'] else 'stop'))
    print('M2 OK',stamp(),screen,ahead)
if __name__=='__main__':run()
