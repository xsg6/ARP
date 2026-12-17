"""Independent check. Requires the frozen sibling directories e1, e2 and d10."""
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
    if m!='cheap':result.append(row[m]['score'][i]/a-.5)
    return result
def z(f,q):return [1]+[(u-a)/s for u,a,s in zip(q,f['mu'],f['sd'])]
def prob(f,q):return 1/(1+math.exp(-sum(u*v for u,v in zip(z(f,q),f['coef']))))
def samples(projects,m):
    return [(x(b,i,m),int(s!='compile_failed')) for b in events if proj(b) in projects
            for i,(_,s,_) in enumerate(events[b])]
def stationary(f,projects,m):
    if m in ('self','kd'):
        mode='multi' if m=='kd' else 'cheap'
        assert set(f['teachers'])==projects and len(f['coef'])==4
        data=[]
        for hold in sorted(projects):
            teacher=f['teachers'][hold]
            assert len(teacher['coef'])==4+int(mode=='multi')
            stationary(teacher,projects-{hold},mode)
            for row,label in samples({hold},mode):
                data.append((row[:3],(label+prob(teacher,row))/2))
    else:
        data=samples(projects,m)
    assert len(f['coef'])==len(data[0][0])+1
    assert f['rows']==len(data) and f['steps']<=60
    for j,col in enumerate(zip(*(v for v,y in data))):
        close(statistics.mean(col),f['mu'][j])
        close(statistics.pstdev(col) or 1,f['sd'][j])
    grad=[0]+f['coef'][1:]
    for v,y in data:
        d=prob(f,v)-y
        for j,t in enumerate(z(f,v)):grad[j]+=d*t
    assert max(map(abs,grad))<1.01e-7
def verify_class(rows,c):
    auc=[]
    pairs=[]
    for b in rows:
        scores=[(p,int(status!='compile_failed')) for p,(_,status,_) in zip(rows[b]['p'],events[b])]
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
check('distill.py',run['script'])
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
    old=obj('../e2/'+model+'_plans')
    projects=set(folds)
    assert projects=={'Codec','Csv','Gson','JacksonCore'}
    for held,f in folds.items():
        assert set(f['choices'])=={b for b in src if proj(b)==held}
        assert f['fits']['cheap']==old[held]['fits']['cheap']
        for mode in ('light_cost','multi'):
            close(f['training_cache_seconds'][mode],sum(row[mode]['prep'] for b,row in src.items() if proj(b)!=held))
        for m,t in f['fits'].items():
            train=projects-{held}
            stationary(t['outer'],train,m)
            assert t['inner'].keys()==train
            minima=[]
            for calib,u in t['inner'].items():
                stationary(u['model'],train-{calib},m)
                selected=[prob(u['model'],v) for v,y in samples({calib},'cheap') if y]
                assert len(selected)==u['success']
                close(min(selected,default=1),u['minimum'])
                if selected:minima.append(min(selected))
            close(min(minima,default=0),t['cut'])
    assert set(summary['arms'])=={'light','cheap','kd','self'}
    for m,r in summary['arms'].items():
        rows={b:folds[proj(b)]['choices'][b][m] for b in src}
        if m!='light':
            for pr,c in r['classification'].items():
                verify_class({b:v for b,v in rows.items() if pr=='all' or proj(b)==pr},c)
        rem=dict(failed=0,compilable=0,passed=0,known=0)
        for b,row in rows.items():
            v=src[b]
            order=v['light']['order']
            if m=='light':
                kept=order
                prep=v['light']['prep']
            else:
                f=folds[proj(b)]['fits'][m]
                probs=[prob(f['outer'],x(b,i,'cheap')) for i in range(len(events[b]))]
                assert len(probs)==len(row['p'])
                for actual,expected in zip(row['p'],probs):close(actual,expected)
                kept=[j for j in order if probs[j]>=f['cut']]
                prep=v['light_cost']['prep']
                if m=='cheap':
                    for key in ('p','keep'):assert row[key]==old[proj(b)]['choices'][b][m][key]
            close(prep,row['prep'])
            assert kept==row['keep'] and row['extra_ns']>=0
            for i in set(order)-set(kept):
                _,state,k=events[b][i]
                rem['failed' if state=='compile_failed' else 'compilable']+=1
                rem['passed']+=int(state=='passed')
                rem['known']+=int(k==1)
            times=list(itertools.accumulate([prep+row['extra_ns']*1e-9]+[events[b][j][0] for j in kept]))
            for cap in replay:
                lim=int(cap)
                trial=replay[cap][m][b]
                fee=min(lim,times[-1])
                close(fee,trial['spent'])
                count=sum(t<=lim for t in times[1:])
                assert count==trial['done']
                first=lambda field,value:next((j for j,c in enumerate(kept[:count],1) if events[b][c][field]==value),0)
                assert first(1,'passed')==trial['plausible'] and first(2,1)==trial['known']
                close(times[trial['known']] if trial['known'] else lim,trial['capped'])
        close(sum(t['prep'] for t in rows.values()),r['prep'])
        assert sum(t['extra_ns'] for t in rows.values())==r['online_ns']
        assert rem==r['removed'] and n-rem['failed']-rem['compilable']==r['selected']
        for cap,rr in replay.items():
            for pr in projects:
                close(r[cap]['projects'][pr],sum(q['spent'] for b,q in rr[m].items() if proj(b)==pr))
            for metric in ('spent','done','capped'):
                close(sum(z[metric] for z in rr[m].values()),r[cap][metric])
            for metric in ('known','plausible'):
                assert sorted(b for b,t in rr[m].items() if t[metric])==r[cap][metric]
    main=summary['arms']['kd']['classification']['all']
    vote=summary['arms']['kd']['removed']['known']==0
    for control in ['cheap','self']:
        base=summary['arms'][control]['classification']['all']
        vote=vote and main['auc']>base['auc'] and main['brier']<=base['brier']
    for cap,rr in replay.items():
        for ref in ('light','cheap','self'):
            p=summary['paired'][cap][ref]
            missing={attr:sorted(b for b in src if rr[ref][b][attr] and not rr['kd'][b][attr])
                     for attr in ('known','plausible')}
            assert p['missed']==missing
            delta={b:rr[ref][b]['spent']-rr['kd'][b]['spent'] for b in src}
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
    print(model,n,'candidates 120 stationary fits (16 reused) 560 replay rows OK')
assert run['decision']==('advance' if all(answers) else 'stop')
print('M3 OK',run['decision'])
