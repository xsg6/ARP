"""Stand-alone E1 reproduction from frozen, anonymous inputs. No stop.py import."""
from pathlib import Path
import math, json, hashlib, itertools
D=Path(__file__).resolve().parent
def read(k): return json.loads((D/(k+'.json')).read_bytes())
def check(k,h): assert hashlib.sha256((D/k).read_bytes()).hexdigest()==h,k
def eq(x,y): assert math.isclose(x,y,rel_tol=1e-11,abs_tol=1e-8),(x,y)

assert __debug__
run=read('run')
check('stop.py',run['script'])
check('PLAN.md',run['plan'])
for group in [run['artifacts'], read('sealed')['inputs']]:
    for k,h in group.items(): check(k,h)
assert run['start']<=read('lock')['time']<=read('sealed')['time']<=run['evaluation']<=run['finished']
stats=read('summary')
votes=[]
for gen,N in [('qwen',1509),('deepseek',1264)]:
    raw,ev,folds,replay=[read(gen+'_'+file) for file in ('frozen','events','plans','replay')]
    check(gen+'_frozen.json',read('lock')['frozen'][gen])
    assert len(raw)==70 and raw.keys()==ev.keys() and sum(map(len,ev.values()))==N
    assert set(folds)=={'Codec','Gson','Csv','JacksonCore'}
    if (D.parent/'d10'/(gen+'.json')).exists():
        prev=read('../d10/'+gen)['records']
        assert all([[t,int(k==1)] for t,s,k in z]==prev[b]['events'] for b,z in ev.items())
    summary=stats[gen]
    assert summary['candidates']==N
    assert set(summary['feasible'])=={b for b,v in ev.items() if any(s=='passed' for _,s,_ in v)}
    assert set(summary['confirmed'])=={b for b,v in ev.items() if any(k==1 for _,_,k in v)}
    policies={'light','light_cost','gate_multi','gate_cost','light_rel','light_k','single_rel',
              'mean_rel','multi_rel','multi_k','gate_multi_rel'}
    assert set(summary['arm'])==policies
    decisions={}
    for held,fold in folds.items():
        test={b for b in ev if b.startswith(held+'-')}
        assert test==set(fold['plans'])
        for m,pars in fold['calibration'].items():
            points=[]
            for b in sorted(ev.keys()-test):
                s=raw[b][m]['score']
                possible=[j for j,v in enumerate(ev[b]) if v[1]=='passed']
                if possible:
                    i=min(possible,key=lambda j:(-s[j],j))
                    points.append((1+sum((-x,j)<(-s[i],i) for j,x in enumerate(s)),
                                   s[i]/max(s) if max(s) else 1))
            assert len(points)==pars['positive']
            assert pars['k']==max((j for j,q in points),default=None)
            assert pars['threshold']==min((q for j,q in points),default=0)
        for b in test:
            assert set(fold['plans'][b])==policies
            for arm,p in fold['plans'][b].items():
                m=arm.rsplit('_',1)[0] if arm.endswith(('_rel','_k')) else arm
                v=raw[b][m]
                s=v['score']
                seq=sorted(range(len(ev[b])),key=lambda j:(-s[j],j))
                assert v['order']==seq
                if arm.endswith('_k'):
                    seq=seq[:fold['calibration'][m]['k']]
                if arm.endswith('_rel') and seq and max(s)>0:
                    seq=[j for j in seq if s[j]/max(s)>=fold['calibration'][m]['threshold']]
                assert p['n']==len(seq) and p['extra_ns']>=0
                decisions[b,arm]=v,p
                prep=v['prep']+p['extra_ns']*1.e-9
                ends=list(itertools.accumulate([prep]+[ev[b][j][0] for j in seq]))
                for budget in ['180','600']:
                    r=replay[budget][arm][b]
                    eq(r['spent'],min(int(budget),ends[-1]))
                    done=[ev[b][j] for j,t in zip(seq,ends[1:]) if t<=int(budget)]
                    assert r['done']==len(done)
                    first=lambda pos,val:next((i+1 for i,t in enumerate(done) if t[pos]==val),0)
                    assert r['plausible']==first(1,'passed') and r['known']==first(2,1)
                    eq(r['capped'],ends[r['known']] if r['known'] else int(budget))
    ok=[]
    for arm,report in summary['arm'].items():
        entries=[decisions[b,arm] for b in ev]
        assert report['selected']==sum(p['n'] for v,p in entries)
        assert report['calls']==sum(v['calls'] for v,p in entries)
        assert report['decision_ns']==sum(p['extra_ns'] for v,p in entries)
        eq(report['scoring'],sum(v['prep'] for v,p in entries))
        for budget in ['180','600']:
            rows=replay[budget][arm]
            assert set(rows)==set(ev)
            for attr in ('spent','capped','done'):
                eq(report[budget][attr],math.fsum(t[attr] for t in rows.values()))
            for attr in ('known','plausible'):
                assert report[budget][attr]==sorted(b for b,t in rows.items() if t[attr])
            if arm not in ('light','light_rel','light_k'): continue
            paired=summary['paired'][budget][arm]
            match=replay[budget]['multi_rel']
            miss={k:sorted(b for b in ev if rows[b][k] and not match[b][k]) for k in ('known','plausible')}
            assert paired['missed']==miss
            diff=lambda off:math.fsum(rows[b]['spent']-match[b]['spent'] for b in ev if b!=off)
            eq(paired['saved'],diff(None))
            for b in ev:
                eq(paired['paired_seconds'][b],rows[b]['spent']-match[b]['spent'])
                eq(paired['delete_one'][b],diff(b))
            worst=min(diff(b) for b in ev)
            eq(paired['min_delete_one'],worst)
            ok.append(not any(miss.values()) and worst>0 and diff(None)>0)
            assert paired['advance']==ok[-1]
    assert len(ok)==6 and summary['advance']==all(ok)
    votes.append(all(ok))
    print(gen,N,'70 defects 4 folds 11 arms 1540 rows OK')
assert run['decision']==('advance' if all(votes) else 'stop')
print('M3 OK',run['decision'])
