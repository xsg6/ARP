"""Independent check. Requires the frozen sibling directories e1, d10, e2."""
from pathlib import Path
import json, math, hashlib, itertools, statistics
D=Path(__file__).resolve().parent
def obj(name):return json.loads((D/(name+'.json')).read_bytes())
def check(p,h):assert hashlib.sha256((D/p).read_bytes()).hexdigest()==h,p
def close(x,y):assert math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-8),(x,y)
def proj(b):return b.split('-')[0]
def x(b,i,m):
    row=src[b]
    a=row['light']['score'][i]
    result=[gen[b]['generation'][i],a,a/row['light_cost']['score'][i]]
    if m=='multi':result.append(row[m]['score'][i]/a-.5)
    return result
def standardized(f,q):return [1]+[(u-a)/s for u,a,s in zip(q,f['mu'],f['sd'])]
def prob(f,q):return 1/(1+math.exp(-sum(u*v for u,v in zip(standardized(f,q),f['coef']))))
def order(b):return src[b]['light']['order']
def eligible(b):
    q=order(b)
    return len(q)>1 and events[b][q[0]][1]=='compile_failed'
def vectors(b,m):
    q=order(b)
    if not q:return []
    first=x(b,q[0],m)
    return [r+[abs(u-v) for u,v in zip(r,first)] for r in [x(b,i,m) for i in q[1:]]]
def samples(projects,m):
    return [(v,int(events[b][j][1]!='compile_failed')) for b in events if proj(b) in projects and eligible(b)
            for v,j in zip(vectors(b,m),order(b)[1:])]
def stationary(f,projects,m):
    data=samples(projects,m)
    assert f['rows']==len(data) and f['steps']<=60
    for j,col in enumerate(zip(*(v for v,y in data))):
        close(statistics.mean(col),f['mu'][j])
        close(statistics.pstdev(col) or 1,f['sd'][j])
    grad=[0]+f['coef'][1:]
    for v,y in data:
        d=prob(f,v)-y
        for j,t in enumerate(standardized(f,v)):grad[j]+=d*t
    assert max(map(abs,grad))<1.01e-7
def verify_class(rows,c):
    auc=[]
    pairs=[]
    for b in rows:
        scores=[(p,int(status!='compile_failed')) for p,(_,status,_) in zip(rows[b]['p'],[events[b][j] for j in order(b)[1:]])]
        pairs.extend(scores)
        positives=sum(y for _,y in scores)
        if positives in (0,len(scores)):
            assert c['per_bug'][b] is None
            continue
        offset=0
        total=0
        for p,gp in itertools.groupby(sorted(scores),key=lambda r:r[0]):
            labels=[lab for _,lab in gp]
            total+=sum(labels)*(offset+(len(labels)+1)/2)
            offset+=len(labels)
        a=(total-positives*(positives+1)/2)/(positives*(len(scores)-positives))
        close(a,c['per_bug'][b])
        auc.append(a)
    assert len(auc)==c['eligible'] and len(pairs)==c['n']
    if auc:close(statistics.mean(auc),c['auc'])
    close(statistics.mean((u-v)**2 for u,v in pairs),c['brier'])
    close(statistics.mean(u for u,v in pairs),c['pred'])
    close(statistics.mean(v for u,v in pairs),c['true'])
    diffs=[0.]*10
    for u,v in pairs:diffs[min(9,int(10*u))]+=u-v
    close(sum(map(abs,diffs))/len(pairs),c['ece'])

assert __debug__
run=obj('run')
check('feedback.py',run['script'])
check('PLAN.md',run['plan'])
for k,h in obj('lock')['inputs'].items():check('../'+k,h)
for k,h in run['artifacts'].items():check(k,h)
assert run['started']<=obj('lock')['locked']<=obj('sealed')['sealed']<=run['evaluation']<=run['finished']
answers=[]
for model,n in [('qwen',1509),('deepseek',1264)]:
    src=obj('../e1/'+model+'_frozen')
    events=obj('../e1/'+model+'_events')
    gen=obj('../d10/'+model+'_scores')
    folds=obj(model+'_plans')
    check(model+'_plans.json',obj('sealed')['plans'][model])
    replay=obj(model+'_replay')
    summary=obj('summary')[model]
    assert len(src)==len(events)==70 and sum(map(len,events.values()))==n
    projects=set(folds)
    assert projects=={'Codec','Csv','Gson','JacksonCore'}
    for held,f in folds.items():
        assert set(f['choices'])=={b for b in src if proj(b)==held}
        for m,t in f['fits'].items():
            train=projects-{held}
            stationary(t['outer'],train,m)
            assert t['inner'].keys()==train
            minima=[]
            for calib,u in t['inner'].items():
                stationary(u['model'],train-{calib},m)
                selected=[prob(u['model'],v) for v,y in samples({calib},m) if y]
                assert len(selected)==u['success']
                close(min(selected,default=1),u['minimum'])
                if selected:minima.append(min(selected))
            close(min(minima,default=0),t['cut'])
    previous=obj('../e2/'+model+'_plans')
    assert set(replay)=={'180','600'}
    for b,z in src.items():
        f=folds[proj(b)]
        rows=f['choices'][b]
        assert rows['light']==dict(keep=order(b),prep=z['light']['prep'],ns=0)
        prior=previous[proj(b)]['choices'][b]['cheap']
        assert rows['cheap']==dict(keep=prior['keep'],prep=prior['prep'],ns=prior['extra_ns'])
        for m in ('multi','feedback'):
            r=rows[m]
            params=f['fits'][m]
            p=[prob(params['outer'],v) for v in vectors(b,m)]
            assert len(p)==len(r['p']) and r['ns']>=0
            for i,q in enumerate(p):close(q,r['p'][i])
            assert [i for i,q in zip(order(b)[1:],p) if q>=params['cut']]==r['keep']
            fee=z['light_cost']['prep']+(z['multi']['prep'] if m=='multi' else 0.)
            close(r['prep'],fee if p else 0.)
    for m,stats in summary['classification'].items():
        for pr,c in stats.items():
            verify_class({b:folds[proj(b)]['choices'][b][m] for b in src if eligible(b) and
                          (pr=='all' or pr==proj(b))},c)
    main,control=[summary['classification'][m]['all'] for m in ('multi','feedback')]
    for m in ('feedback','multi'):
        dropped=[(b,i) for b in src if eligible(b) for i in order(b)[1:]
                 if i not in folds[proj(b)]['choices'][b][m]['keep']]
        a=summary['all_removed'][m]
        assert len(dropped)==a['count']
        for field,cond in [('compiled',lambda s,z:s!='compile_failed'),('passed',lambda s,z:s=='passed'),('known',lambda s,z:z==1)]:
            assert sorted(a[field])==sorted([b,i] for b,i in dropped if cond(*events[b][i][1:]))
    vote=not summary['all_removed']['multi']['known'] and main['auc']>control['auc'] and main['brier']<=control['brier']
    for cap,rr in replay.items():
        limit=int(cap)
        assert set(rr)=={'light','cheap','multi','feedback'}
        for m,records in rr.items():
            assert records.keys()==src.keys()
            report=summary['results'][cap][m]
            removed={a:[] for a in ('failed','compiled','passed','known')}
            for b,t in records.items():
                adaptive=m in ('feedback','multi')
                options=folds[proj(b)]['choices'][b]
                init=options['light' if adaptive else m]
                seq=init['keep']
                prep=init['prep']+init['ns']*1e-9
                close(t['initial'],min(limit,prep))
                finish_head=prep+(events[b][seq[0]][0] if seq else 0.)
                can_gate=adaptive and len(seq)>1 and finish_head<limit
                assert t['gate_ns']>=0 and (can_gate or not t['gate_ns'])
                active=can_gate and events[b][seq[0]][1]=='compile_failed'
                assert t['fired']==active
                branch=options[m]
                gate=t['gate_ns']*1e-9
                fee=branch['prep']+branch['ns']*1e-9 if active else 0.
                close(t['after'],min(fee,max(0,limit-finish_head-gate)))
                applied=active and finish_head+gate+fee<limit
                if applied:seq=seq[:1]+branch['keep']
                dropped=sorted(set(order(b))-set(seq))
                assert sorted(t['removed'])==(dropped if adaptive else [])
                for j in dropped:
                    _,s,k=events[b][j]
                    removed['failed' if s=='compile_failed' else 'compiled'].append([b,j])
                    if s=='passed':removed['passed'].append([b,j])
                    if k==1:removed['known'].append([b,j])
                ends=list(itertools.accumulate([prep]+[events[b][i][0] for i in seq]))
                ends=[val if pos<=1 else val+gate+fee for pos,val in enumerate(ends)]
                close(t['spent'],min(limit,ends[-1]+(gate+fee if len(seq)==1 else 0)))
                close(t['head'],min(limit,finish_head)-min(limit,prep))
                close(t['tail'],max(0,min(limit,ends[-1])-finish_head-gate-fee))
                done=[events[b][i] for i,end in zip(seq,ends[1:]) if end<=limit]
                assert t['done']==len(done)
                first=lambda k,y:next((j for j,r in enumerate(done,1) if r[k]==y),0)
                assert first(1,'passed')==t['plausible'] and first(2,1)==t['known']
                close(t['capped'],ends[t['known']] if t['known'] else limit)
            for a,ids in removed.items():assert sorted(ids)==sorted(report['removed'][a])
            for k in ('known','plausible'):assert sorted(b for b,t in records.items() if t[k])==report[k]
            for k in ('done','spent','capped','fired','gate_ns','initial','after','head','tail'):
                close(report[k],math.fsum(t[k] for t in records.values()))
            assert set(report['trigger_pools'])=={b for b,t in records.items() if t['fired']}
            assert report['trigger_items']==sum(len(events[b]) for b in report['trigger_pools'])
            for pr in projects:close(report['projects'][pr],sum(t['spent'] for b,t in records.items() if proj(b)==pr))
            if m=='multi':vote=vote and not removed['known']
    for cap,rr in replay.items():
        for ref in ('light','cheap','feedback'):
            p=summary['paired'][cap][ref]
            missing={attr:sorted(b for b in src if rr[ref][b][attr] and not rr['multi'][b][attr])
                     for attr in ('known','plausible')}
            assert p['missed']==missing
            delta={b:rr[ref][b]['spent']-rr['multi'][b]['spent'] for b in src}
            close(sum(delta.values()),p['saved'])
            for b in src:
                close(delta[b],p['paired_seconds'][b])
                close(sum(t for k,t in delta.items() if k!=b),p['delete_one'][b])
            worst=min(p['delete_one'].values())
            close(worst,p['min_delete_one'])
            assert p['advance']==(worst>0 and p['saved']>0 and not any(missing.values()))
            vote=vote and p['advance']
    assert vote==summary['advance']
    answers.append(vote)
    print(model,n,'candidates 32 stationary fits 560 replay rows OK')
assert run['decision']==('advance' if all(answers) else 'stop')
print('M3 OK',run['decision'])
