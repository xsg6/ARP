"""Recompute decisions and costs from frozen group indices, without importing execution code."""
from pathlib import Path
from collections import Counter,defaultdict
from math import fsum,isclose,inf
from itertools import combinations
import sys,json,hashlib
D=Path(__file__).resolve().parent
E=D.parent/'e5'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eq(x,y):assert isclose(x,y,abs_tol=1e-8,rel_tol=1e-10),(x,y)
def project(b):return b.split('-')[0]
def member(z,p,g,m):
    a=z['data'][g]['arms'][m]
    assert a['compute_ns']>=a['render_ns']+a['read_ns']+a['parse_ns']
    groups=a['groups']
    assert len(groups)==len(a['reason'])==len(p['order'])
    win=p['arms']['win']['groups']
    used=Counter(win[i] for i in p['keep'])
    needs=(len(p['keep'])>1 if m=='direct' else max(used.values(),default=0)>1)
    assert needs==a['needs_source']
    for i,j in enumerate(groups):
        assert groups.index(j)==j
        if i!=j:
            assert i in p['keep'] and j in p['keep']
            assert a['reason'][i]==a['reason'][j]=='ok' and z['source_ok']
            if m=='guard':assert win[i]==win[j]
        assert (i in p['keep'])==(a['reason'][i]!='static')
    return groups
def check_case(p,ev,r,arm,cap,cost,group):
    seq=p['order'] if arm=='light' else p['keep']
    skipped=[];history={};done=[];times=[];partial=None
    overhead=r['ns']*1e-9
    for i in seq:
        if cost>=cap:break
        assert cost+overhead<cap
        if group[i] in history:
            skipped.append([i,history[group[i]]])
            continue
        cost+=ev[i][0]
        if cost>cap:
            partial=i
            break
        assert cost+overhead<=cap
        done.append(i)
        times.append(cost)
        if ev[i][1] in ('compile_failed','tests_failed'):history[group[i]]=i
    assert skipped==r['skips'] and len(done)==r['done'] and partial==r['interrupted']
    eq(min(cap,cost+overhead),r['spent'])
    known=next((n for n,i in enumerate(done,1) if ev[i][2]==1),0)
    plausible=next((n for n,i in enumerate(done,1) if ev[i][1]=='passed'),0)
    assert known==r['known'] and plausible==r['plausible']
    if known:assert times[known-1]-1e-8<=r['capped']<=times[known-1]+overhead+1e-8
    else:assert (r['capped'] is None if cap==inf else r['capped']==cap)
    return done
def cost(z,p,g,m):
    if m in BASE:
        a=p['arms'][m]
        return a['prep']+a['ns']*1e-9,a.get('groups',list(range(len(p['order']))))
    name=m.split('_')[0];a=z['data'][g]['arms'][name]
    time=a['compute_ns']
    if name=='guard':time+=p['arms']['win']['ns']
    if a['needs_source'] and not m.endswith('_ready'):time+=z['checkout_ns']+z['cleanup_ns']
    return p['arms']['cheap']['prep']+time*1e-9,a['groups']
def provenance():
    run=read(D/'run.json')
    for k,h in run['artifacts'].items():assert sha(D/k)==h
    lock=read(D/'lock.json')
    sealed=read(D/'sealed.json')
    assert lock['start']<=sealed['sealed']<=run['started']<=run['finished']
    assert run['run_id']==lock['run_id'] and run['script']==sha(D/'replay.py')
    assert run['script']==lock['replay']
    assert sha(D/'PLAN.md')==lock['plan'] and sha(D/'prepare.py')==lock['script']
    for k,h in lock['inputs'].items():assert sha(D.parent/k)==h
    assert sealed['lock']==sha(D/'lock.json') and sealed['membership']==sha(D/'membership.json')
    for k,h in read(E/'run.json')['artifacts'].items():assert sha(E/k)==h
    return run
BASE=('light','cheap','light32','win','lex','multi')
NEW=('guard','direct','guard_ready','direct_ready')
def one(g,count):
    plans=read(E/(g+'_plans.json'));ev=read(D.parent/'e1'/(g+'_events.json'))
    summary=read(D/'summary.json')[g]
    assert plans.keys()==ev.keys()==sets.keys() and len(sets)==70
    assert sum(len(z) for z in ev.values())==count
    res={};allpairs={};proof={};raw=Counter()
    for b,z in sets.items():
        p=plans[b];s=z['data'][g];v=s['audit']
        assert sorted(p['order'])==list(range(len(ev[b]))) and z['bug']==b
        w=p['arms']['win']['groups']
        a=member(z,p,g,'guard');d=member(z,p,g,'direct')
        pc={tuple(sorted((i,j))):why for i,j,why in v['pairs']}
        if z['source_ok'] and not v.get('read_error'):
            assert set(pc)=={tuple(sorted((i,j))) for i,j in combinations(p['keep'],2) if w[i]==w[j]}
        for i,j in combinations(p['keep'],2):
            assert (a[i]==a[j])==(w[i]==w[j] and d[i]==d[j])
            if a[i]==a[j]:assert pc[tuple(sorted((i,j)))] in ('identical','horizontal_bucket')
        allpairs[b]=pc
        raw.update(pc.values())
    res.update(checked=sum(z['data'][g]['audit']['checked'] for z in sets.values()),
               pairs=raw,restored=sum(z['source_ok'] and bool(plans[b]['order']) for b,z in sets.items()),
               nonempty=sum(bool(p['order']) for p in plans.values()))
    for arm in NEW[:2]:
        rows=[z['data'][g]['arms'][arm] for z in sets.values()]
        reasons=Counter(x for r in rows for x in r['reason'])
        sums={k:sum(r[k] for r in rows)/1e9 for k in ('compute_ns','render_ns','read_ns','parse_ns')}
        ns=[z['checkout_ns']+z['cleanup_ns'] for z in sets.values() if z['data'][g]['arms'][arm]['needs_source']]
        res[arm]=dict(needs=len(ns),checkout=sum(ns)/1e9,reasons=reasons,**sums)
    for cap in ('full','180','600'):
        s=summary['budgets'][cap]
        limit=inf if cap=='full' else int(cap)
        new=read(D/(g+'_'+cap+'.json'))
        prior=read(E/(g+'_'+cap+'.json'))
        rr={**new,**{m:prior[m] for m in BASE}}
        assert set(new)==set(NEW)
        tab={};byproj=defaultdict(dict)
        for m,cases in rr.items():
            assert cases.keys()==ev.keys()
            stats=s['stats'][m]
            eq(stats['spent'],fsum(r['spent'] for r in cases.values()))
            eq(stats['capped_total'],fsum(r['capped'] or 0 for r in cases.values()))
            begin=0;skips=[];saved=[];static=[]
            for b,r in cases.items():
                z=sets[b];p=plans[b]
                start,keys=cost(z,p,g,m)
                begin+=start
                done=check_case(p,ev[b],r,m,limit,start,keys)
                skips.extend((b,i) for i,k in r['skips'])
                saved.extend(ev[b][i][0] for i,k in r['skips'])
                if m!='light':static.extend((b,i) for i in p['order'] if i not in p['keep'])
            eq(begin,stats['prep']+stats['group_ns']/1e9)
            assert len(skips)==stats['skipped']
            for label,removed in (('dynamic',skips),('static',static)):
                assert stats[label]['status']==Counter(ev[b][i][1] for b,i in removed)
                for name,idx,target in [('passed',1,'passed'),('known',2,1)]:
                    assert sorted(stats[label][name])==sorted([b,i] for b,i in removed if ev[b][i][idx]==target)
            for k in ('known','plausible'):
                assert stats[k]==sorted(b for b,x in cases.items() if x[k])
            tab[m]=dict(initial=begin,decision=sum(r['ns'] for r in cases.values())/1e9,
                spent=stats['spent'],gross=fsum(saved),known=len(stats['known']),plausible=len(stats['plausible']),
                skipped=len(skips),first=stats['capped_total']/max(1,stats['capped_values']),
                rank_diff=[b for b,r in cases.items() if r['known']!=rr['light'][b]['known']])
            for pr in sorted(set(map(project,ev))):
                part=[r for b,r in cases.items() if project(b)==pr]
                byproj[pr][m]=dict(spent=fsum(r['spent'] for r in part),n=len(part),
                    known=sum(bool(r['known']) for r in part),passed=sum(bool(r['plausible']) for r in part),
                    first_total=fsum(r['capped'] or 0 for r in part),skips=sum(len(r['skips']) for r in part))
                eq(byproj[pr][m]['spent'],stats['projects'][pr])
            if m in NEW:
                for k,d in s['paired'][m].items():
                    diff={b:rr[k][b]['spent']-r['spent'] for b,r in cases.items()}
                    total=fsum(diff.values())
                    eq(d['saved'],total);eq(d['min_delete_one'],total-max(diff.values()))
                    for pr in byproj:
                        eq(d['omit_project'][pr],fsum(v for b,v in diff.items() if project(b)!=pr))
                    missing={v:sorted(b for b in cases if rr[k][b][v] and not cases[b][v]) for v in ('known','plausible')}
                    assert missing==d['missed']
                    assert d['advance']==(total>0 and total>max(diff.values()) and not any(missing.values()))
        review=[];counter=Counter();pairs=Counter();charges=Counter()
        for b,r in rr['win'].items():
            a=sets[b]['data'][g]['arms']['guard']
            k=a['groups']
            for i,j in r['skips']:
                source=allpairs[b].get(tuple(sorted((i,j))),'unavailable')
                if k[i]==k[j]:reason='confirmed'
                elif a['reason'][i]=='ok' and a['reason'][j]=='ok':reason='different_key'
                else:reason='+'.join(sorted(set([a['reason'][i],a['reason'][j]])))
                counter[reason]+=1
                pairs[source]+=1
                charges[reason]+=ev[b][i][0]
                review.append([b,i,j,source,reason,ev[b][i][1],ev[b][j][1],ev[b][i][0],
                               [i,j] in rr['guard'][b]['skips']])
        res[cap]=dict(table=tab,project=byproj,win_reasons=counter,win_sources=pairs,
                      win_seconds=charges,win_review=review)
    for m in NEW:
        passed=all(not summary['budgets'][c]['stats'][m][t][j] for c in ('180','600','full')
                   for t in ('dynamic','static') for j in ('passed','known'))
        stable=all(summary['budgets'][c]['paired'][m][k]['advance'] for c in ('180','600') for k in BASE[:3])
        assert summary['screen'][m]==(passed and stable)
    print(g,count,'candidates, 2100 records including E5 controls OK')
    return res
assert __debug__
run=provenance()
sets=read(D/'membership.json')
summary=read(D/'summary.json')
data={g:one(g,n) for g,n in [('qwen',1509),('deepseek',1264)]}
assert run['screen']=={m:all(v['screen'][m] for v in summary.values()) for m in NEW}
assert run['guard_over_direct']==all(v['budgets'][c]['paired']['guard']['direct']['advance']
                                    for v in summary.values() for c in ('180','600'))
assert run['decision']==('candidate' if run['screen']['guard'] else 'stop')
if sys.argv[1:]==['save']:
    with (D/'diagnostic.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(data,separators=(',',':'),allow_nan=False)+'\n')
else:assert data==read(D/'diagnostic.json')
print('M3 OK',run['decision'],run['guard_over_direct'])
