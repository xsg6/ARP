"""E12 read-only proof checks. Unknown labels shared via reachable Boolean state pairs."""
from pathlib import Path
import hashlib,json,math,statistics
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
H=D.parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eq(a,b):
    if None in (a,b):assert a==b
    else:assert abs(a-b)<1e-7,(a,b)
def average(xs):return statistics.mean(xs) if xs else None
def possible(a,b):
    u=set(a['unknown']);v=set(b['unknown'])
    states={(bool(a['known']),bool(b['known']))}
    for i in u|v:states|={(x or i in u,y or i in v) for x,y in states}
    d=[int(x)-int(y) for x,y in states]
    return min(d),max(d)
def main():
    assert sha(D/'PLAN.md')=='05c231c64ff6ee4176a3ef0e039f216c3d3334cab2049b114424d908a9d69a72'
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    stems={g+'_'+c for g in ('qwen','deepseek') for c in ('180','600','full')}
    required={'lock.json','sealed.json','calibrated.json','rules.json','qwen_plans.json','deepseek_plans.json'}|{k+'.json' for k in stems}
    assert set(run['artifacts'])==required
    assert set(lock['files'])=={'PLAN.md','pooled.py','report.py','verify.py'}
    reports={s+k+'.json' for s in stems for k in ('_pairs','_rows')}|{'gate.json','qwen_summary.json','deepseek_summary.json'}
    assert all((D/k).is_file() for k in reports)
    cal=read(D/'calibrated.json');rules=read(D/'rules.json')
    assert lock['run_id']==run['run_id'] and lock['phase']==run['phase']=='development'
    assert run['nice']>=10 and not run['gpu']
    assert lock['start']<=seal['sealed']<=cal['fitting']<=cal['locked']<=run['evaluated']<=run['finished']
    assert cal['rules']==sha(D/'rules.json') and cal['inputs']==sha(D/'sealed.json')
    assert set(seal['files'])=={'lock.json','qwen_plans.json','deepseek_plans.json'}
    for root,table in [(D,lock['files']),(D,seal['files']),(D,run['artifacts']),(H,lock['before']),(H,lock['after'])]:
        for k,h in table.items():assert sha(root/k)==h,k
    ns=na=nc=nd=0
    gate=read(D/'gate.json')
    retain={}
    projects=('Codec','Csv','Gson','JacksonCore')
    new=('pair','count')
    refs=('s_lex','s_win','light')
    single=('single_pair','single_count')
    pairs=[('pair','count')]+[(m,k) for m in new for k in refs]+[(k,'single_'+k) for k in new]
    parent=read(H/'e11/rules.json')
    assert sha(H/'e11/rules.json')==read(H/'e11/calibrated.json')['rules']
    assert set(rules)==set(projects)
    for z,v in rules.items():
        assert v['merge_ns']>=0 and set(v['sources'])=={'qwen','deepseek'}
        assert v['sources']=={k:parent[k][z]['paths'] for k in ['qwen','deepseek']}
        ids=set();pairs_seen=[]
        for part in v['sources'].values():
            ids.update(part)
            pairs_seen.extend(part.values())
        assert v['unique_bugs']==len(ids) and all(b.split('-')[0]!=z for b in ids)
        assert v['max_total']==max((sum(t) for t in pairs_seen),default=None)
        assert v['points']==[list(t) for t in sorted(set(map(tuple,pairs_seen)))]
    for g in ['qwen','deepseek']:
        frozen=read(D/(g+'_plans.json'))
        plan=frozen['bugs']
        events=read(H/'e1'/(g+'_events.json'))
        source=read(H/'e1'/(g+'_frozen.json'))
        ref=read(H/'e10'/(g+'_plans.json'))
        sums=read(D/(g+'_summary.json'))
        assert len(plan)==70 and plan.keys()==events.keys()==source.keys()==ref.keys()
        assert sum(t['n'] for t in plan.values())==dict(qwen=1509,deepseek=1264)[g]
        for b,v in plan.items():
            assert v['n']==len(events[b]) and v['layer']==ref[b]['layer']
            assert v['arms']=={k:ref[b]['arms'][k] for k in refs}
            assert v['arms']['light']['order']==source[b]['light']['order']
        for z in projects:
            train={b for b in plan if b.split('-')[0]!=z}
            f=frozen['folds'][z]
            assert sorted(f['train'])==sorted(train) and sorted(f['test'])==sorted(set(plan)-train)
            seqs={b:[events[b][i][1] for i in source[b]['light']['order']] for b in train}
            r=parent[g][z]
            assert r['state_hash']==hashlib.sha256(json.dumps(seqs,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            expected={}
            for b,seq in seqs.items():
                c=t=0
                for status in seq:
                    if status=='passed':
                        expected[b]=[c,t]
                        break
                    c+=int(status=='compile_failed');t+=int(status=='tests_failed')
            assert r['fit_ns']>=0 and r['paths']==expected
            assert r['max_total']==max([sum(v) for v in expected.values()],default=None)
            assert r['points']==[list(q) for q in sorted(set(map(tuple,expected.values())))]
        for c in ('180','600','full'):
            limit=math.inf if c=='full' else int(c)
            stem=g+'_'+c
            cur=read(D/(stem+'.json'));prev=read(H/'e10'/(stem+'.json'))
            old=read(H/'e11'/(stem+'.json'))
            results=read(D/(stem+'_rows.json'));comp=read(D/(stem+'_pairs.json'))
            assert set(results['rows'])==set(new+refs+single)
            rows={}
            for m,by in results['rows'].items():
                rows[m]={}
                assert by.keys()==plan.keys()
                for b,v in by.items():
                    x=dict(zip(results['fields'],v));rows[m][b]=x
                    p=plan[b];ev=events[b]
                    arm=p['arms']['s_lex' if m not in refs else m]
                    order=arm['order'];prep=arm['prep']
                    r=old[m[7:]][b] if m in single else (cur if m in new else prev)[m][b]
                    z=b.split('-')[0]
                    pts=rules[z]['points'] if m in new else parent[g][z]['points']
                    paid=min(prep,limit);nsum=0;started=[];hist=[];reason=None
                    for j,record in enumerate(r['completed']):
                        i,at,fee=record[:3]
                        assert i==order[j] and paid<limit and not reason
                        assert paid+ev[i][0]==at<=limit and fee>=0
                        started.append(i);state=ev[i][1];hist.append(state)
                        action='end'
                        if j+1<len(order) and at<limit:
                            action='pass' if state=='passed' else 'next'
                            if state in ('compile_failed','tests_failed') and m not in refs and pts:
                                a=hist.count('compile_failed');q=hist.count('tests_failed')
                                if m in ('pair','single_pair'):
                                    if all(a>u or q>w for u,w in pts):action='failure'
                                elif all(a+q>sum(point) for point in pts):action='failure'
                            if action in ('failure','pass'):reason=action
                        else:assert fee==0
                        if m not in refs:assert record[3:]==[state,action]
                        nsum+=fee;paid=min(limit,at+fee/1e9)
                        if paid>=limit and j+1<len(order):reason='budget'
                    tail=order[len(started):]
                    if r['interrupted']!=None:
                        assert tail and not reason and tail[0]==r['interrupted'] and paid<limit<paid+ev[tail[0]][0]
                        paid=limit;reason='budget'
                    if not tail:reason='exhausted'
                    elif paid>=limit:reason='budget'
                    else:assert reason in ('failure','pass')
                    assert r['reason']==x['reason']==reason and r['spent']==x['spent']==paid
                    assert x['decision_ns']==nsum and x['partial']==r['interrupted']
                    assert x['done']==len(started) and x['prep']==prep
                    mask=['F']*len(ev)
                    for i in started:mask[i]='D'
                    for i in tail:mask[i]={'budget':'B','pass':'S','failure':'A'}[reason]
                    assert x['mask']==''.join(mask)
                    assert x['passed']==[i for i in started if ev[i][1]=='passed']
                    assert x['known']==[i for i in started if ev[i][2]==1]
                    assert x['unknown']==[i for i in x['passed'] if ev[i][2] is None]
                    for t,ids in [('pass',x['passed']),('known',x['known'])]:
                        rank=started.index(ids[0])+1 if ids else 0
                        assert rank==x[t+'_rank']
                        eq(x[t+'_time'],r['completed'][rank-1][1] if rank else None)
                        eq(x['capped' if t=='known' else 'pass_capped'],x[t+'_time'] if rank else None if c=='full' else limit)
                    ns+=1
            assert set(comp['rows'])=={i+'--'+j for i,j in pairs}
            for key,table in comp['rows'].items():
                i,j=key.split('--')
                assert table.keys()==plan.keys()
                for b,v in table.items():
                    x=rows[i][b];y=rows[j][b]
                    eq(v[0],y['spent']-x['spent'])
                    eq(v[1],None if None in (x['capped'],y['capped']) else y['capped']-x['capped'])
                    assert v[2:4]==[int(bool(x[k]))-int(bool(y[k])) for k in ['passed','known']]
                    assert tuple(v[4:6])==possible(x,y)
                    assert v[6:]==[sorted(t for t in a[k] if t not in q[k]) for k in ('passed','known') for a,q in [(x,y),(y,x)]]
                    nc+=1
                for typ,keys in [('bug',plan),('project',projects)]:
                    for label in keys:
                        rest=[v for b,v in table.items() if (b if typ=='bug' else b.split('-')[0])!=label]
                        for t in range(6):eq(comp['leave'][key][typ][label][t],sum(v[t] or 0 for v in rest))
                        nd+=1
                if c!='full':
                    cell=gate['cells'][key][g+'_'+c]
                    savings=sum(v[0] for v in table.values())
                    mb=savings-max(v[0] for v in table.values())
                    mp=savings-max(sum(v[0] for b,v in table.items() if b.split('-')[0]==p) for p in projects)
                    eq(cell['min_bug'],mb);eq(cell['min_project'],mp)
                    expect=dict(preserve_pass=all(v[2]>=0 for v in table.values()),
                                preserve_known=all(v[3]>=0 for v in table.values()),
                                shared_truth=sum(v[4] for v in table.values())>=0,faster=savings>0,del_bug=mb>0,del_project=mp>0)
                    assert cell['tests']==expect and cell['passed']==all(expect.values())
                    retain[key]=retain.get(key,True) and all(expect.values())
            for layer in ['pooled',*projects,'ok','configuration','none']:
                bugs=[b for b,p in plan.items() if layer in ['pooled',b.split('-')[0],p['layer']]]
                h=sums[c][layer]
                assert h['empty']==sum(not plan[b]['arms']['s_lex']['order'] for b in bugs)
                for m,data in rows.items():
                    z=h['methods'][m];w=[data[b] for b in bugs]
                    assert z['n']==len(w) and z['partial']==sum(t['partial'] is not None for t in w)
                    for k in ['spent','prep','decision_ns','done']:eq(z[k],sum(t[k] for t in w))
                    eq(z['capped'],average([t['capped'] for t in w if t['capped']!=None]))
                    eq(z['pass_capped'],average([t['pass_capped'] for t in w if t['pass_capped']!=None]))
                    for t in ['pass','known']:
                        hits=[v for v in w if v[t+'_rank']]
                        assert len(hits)==z[t+'_bugs']
                        for k in ['rank','time']:eq(z[t+'_'+k],average([v[t+'_'+k] for v in hits]))
                    assert z['causes']=={k:sum(v['reason']==k for v in w) for k in ['pass','failure','budget','exhausted']}
                    for code,name in zip('DFABS',['completed','filtered','abort','budget','stopped']):
                        selected=[e for b in bugs for e,y in zip(events[b],data[b]['mask']) if y==code]
                        assert z[name]==[len(selected),sum(e[1]=='passed' for e in selected),sum(e[2]==1 for e in selected)]
                    na+=1
                for key,by in comp['rows'].items():
                    agg=h['contrasts'][key]
                    for t,k in enumerate(['saved','capped_saved','d_pass','d_known','low','high']):
                        eq(agg[k],sum(by[b][t] or 0 for b in bugs))
                    for t,k in [(2,'pass_loss'),(3,'known_loss'),(4,'possible_loss')]:
                        assert agg[k]==sum(by[b][t]<0 for b in bugs)
                    assert agg['possible_gain']==sum(by[b][5]>0 for b in bugs)
                    assert agg['n_capped']==sum(by[b][1]!=None for b in bugs)
    assert (ns,na,nc,nd)==(2940,336,3780,3996)
    assert gate['retained']==retain and gate['pair_ok']==all(retain['pair--'+k] for k in ('count',)+refs)
    assert gate['count_ok']==all(retain['count--'+k] for k in refs)
    print('OK arm rows, strata rows, paired bounds and deletion rows',ns,na,nc,nd)
if __name__=='__main__':main()
