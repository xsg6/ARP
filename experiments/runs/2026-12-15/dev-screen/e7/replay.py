"""One immutable E7 evaluation on prior development events after M1."""
from syntax import *
from math import fsum
BASE=('light','cheap','light32','lex','win','multi','guard')
NEW=ARMS+tuple(m+'_ready' for m in ARMS)
def plan(g,b,p,z,m):
    name=m.split('_')[0]
    arm=z['data'][g]['arms'][name]
    ns=arm['ns']
    if name!='all':ns+=p['arms']['win' if name=='window' else 'lex']['ns']
    if arm['check'] and m==name:ns+=z['checkout_ns']+z['cleanup_ns']
    return dict(keep=arm['order'],order=p['order'],arms={m:dict(ns=ns,prep=p['arms']['cheap']['prep'])})
def evaluate(g,sets):
    ev=old.outcomes(g)
    p=read(E/(g+'_plans.json'))
    assert set(ev)==set(p)==set(sets)
    info={};budgets={}
    for name in ARMS:
        picked=[];static=[];count=Counter();kinds=Counter();totals=Counter();mistakes=[]
        for b,z in sets.items():
            a=z['data'][g]['arms'][name]
            static.extend((b,i) for i in p[b]['order'] if i not in p[b]['keep'])
            count.update(a['states'].values())
            totals['submitted']+=len(a['submitted'])
            if a['check']:
                totals['restores']+=1
                totals['restore_ns']+=z['checkout_ns']+z['cleanup_ns']
            totals['total_ns']+=a['ns'];totals['jvm_ns']+=a['jvm_ns']
            if name!='all':totals['group_ns']+=p[b]['arms']['win' if name=='window' else 'lex']['ns']
            for i in p[b]['keep']:
                if i not in a['order']:
                    assert a['states'][str(i)]=='reject'
                    picked.append((b,i))
                    kinds.update(a['codes'][str(i)])
                    if ev[b][i][1]!='compile_failed' or ev[b][i][2]==1:mistakes.append([b,i])
        info[name]=dict(conditions=count,codes=kinds,cost=totals,selected=sum(count.values()),
                        submitted=totals['submitted'],valid=count['retain']+count['reject'],new=len(picked),
                        status=Counter(ev[b][i][1] for b,i in picked),static=len(static),mistakes=mistakes,
                        gross=fsum(ev[b][i][0] for b,i in picked))
    for c in old.B:
        prior=read(E/(g+'_'+c+'.json'))
        rr={k:prior[k] for k in BASE[:-1]}
        rr['guard']=read(SIX/(g+'_'+c+'.json'))['guard']
        fresh={m:{b:old.trial(plan(g,b,p[b],z,m),m,ev[b],c) for b,z in sets.items()} for m in NEW}
        save(g+'_'+c,fresh)
        rr.update(fresh)
        stats={};paired={};projects={}
        for m,rows in rr.items():
            stats[m]=dict(spent=fsum(r['spent'] for r in rows.values()),
                          known=sum(bool(r['known']) for r in rows.values()),
                          plausible=sum(bool(r['plausible']) for r in rows.values()),
                          done=sum(r['done'] for r in rows.values()),
                          capped=fsum(r['capped'] or 0 for r in rows.values()),
                          n=sum(r['capped']!=None for r in rows.values()),
                          rank_changes=[b for b,r in rows.items() if r['known']!=rr['light'][b]['known']])
            projects[m]={}
            for pr in old.P:
                part=[r for b,r in rows.items() if b.split('-')[0]==pr]
                projects[m][pr]=dict(spent=fsum(r['spent'] for r in part),known=sum(bool(r['known']) for r in part),
                    plausible=sum(bool(r['plausible']) for r in part),capped=fsum(r['capped'] or 0 for r in part),
                    n=sum(r['capped']!=None for r in part),done=sum(r['done'] for r in part))
        details={}
        for m in NEW:
            paired[m]={}
            details[m]={}
            for k in BASE+ARMS:
                if k==m:continue
                v=old.compare(rr[m],rr[k])
                diff=v.pop('paired_seconds')
                leave=v.pop('delete_one')
                details[m][k]=[[diff[b] for b in sets],[leave[b] for b in sets]]
                v['omit_project']={pr:fsum(s for b,s in diff.items() if b.split('-')[0]!=pr) for pr in old.P}
                paired[m][k]=v
        save(g+'_'+c+'_paired',dict(keys=list(sets),data=details))
        budgets[c]=dict(stats=stats,projects=projects,paired=paired)
    verified=all(z['data'][g]['checked']==len(ev[b]) for b,z in sets.items() if p[b]['keep'])
    passed={m:verified and not info[m]['mistakes'] and not any(z['data'][g]['discrepancies'] for z in sets.values())
            and all(budgets[c]['paired'][m][k]['advance']
            for k in BASE+ARMS if k!=m for c in ('180','600')) for m in ARMS}
    return dict(screen=passed,info=info,budgets=budgets)
def run():
    assert __debug__ and os.nice(0)>=10 and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert not (D/'run.json').exists() and not any(D.glob('qwen_*.json'))
    proof=read(D/'sealed.json')
    for k in ('lock','plans'):assert sha(D/(k+'.json'))==proof[k]
    lock=read(D/'lock.json')
    assert lock['script']==sha(D/'syntax.py') and lock['tool']==JAVA==sha(D/'ParseOnly.java')
    assert lock['replay']==sha(D/'replay.py') and lock['plan']==REG==sha(D/'PLAN.md')
    assert lock['inputs']==INPUT and lock['run_id']==RID
    for k,h in INPUT.items():assert sha(D.parent/k)==h
    for root in [SIX,E]:
        for k,h in read(root/'run.json')['artifacts'].items():assert sha(root/k)==h
    start=stamp()
    sets=read(D/'plans.json')
    assert len(sets)==70
    results={g:evaluate(g,sets) for g in G}
    save('summary',results)
    screen={m:all(v['screen'][m] for v in results.values()) for m in ARMS}
    artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))}
    save('run',dict(run_id=RID,phase='development',started=start,finished=stamp(),nice=os.nice(0),
                    artifacts=artifacts,screen=screen,gpu=False,decision='candidate' if screen['window'] else 'stop'))
    print('M2 OK',stamp(),screen)
if __name__=='__main__':run()
