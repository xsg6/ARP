"""E13 read-only proof checks. Unknown labels shared via reachable Boolean state pairs."""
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
    assert sha(D/'PLAN.md')=='31cbd51d4fd1773e524ee74488765a3e35cd48e4aac1435ff5054abb512bb868'
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    assert lock['run_id']==run['run_id'] and lock['phase']==run['phase']=='development'
    assert run['nice']>=10 and not run['gpu']
    assert lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    stems={g+'_'+c for g in ('qwen','deepseek') for c in ('180','600','full')}
    assert set(seal['files'])=={'lock.json','qwen_plans.json','deepseek_plans.json'}
    assert set(run['artifacts'])==set(seal['files'])|{'sealed.json'}|{k+'.json' for k in stems}
    assert set(lock['files'])=={'PLAN.md','prefix.py','report.py','verify.py'}
    for root,table in [(D,lock['files']),(D,seal['files']),(D,run['artifacts']),(H,lock['before']),(H,lock['after'])]:
        for k,h in table.items():assert sha(root/k)==h,k
    ns=na=nc=nd=0
    gate=read(D/'gate.json');retain={}
    projects=('Codec','Csv','Gson','JacksonCore')
    new=('matched','fixed20');refs=('s_lex','s_win','light')
    pairs=[('count','matched'),('matched','fixed20'),('count','fixed20')]+[(m,k) for m in ('count',)+new for k in refs]
    rules=read(H/'e12/rules.json')
    assert sha(H/'e12/rules.json')==read(H/'e12/calibrated.json')['rules']
    assert {p:r['max_total'] for p,r in rules.items()}==dict(Codec=19,Csv=19,Gson=14,JacksonCore=19)
    for p,r in rules.items():
        assert set(r['sources'])=={'qwen','deepseek'}
        assert all(b.split('-')[0]!=p for t in r['sources'].values() for b in t)
    for g in ('qwen','deepseek'):
        plan=read(D/(g+'_plans.json'))
        events=read(H/'e1'/(g+'_events.json'))
        ref=read(H/'e10'/(g+'_plans.json'))
        parent=read(H/'e12'/(g+'_plans.json'))['bugs']
        sums=read(D/(g+'_summary.json'))
        assert len(plan)==70 and plan.keys()==events.keys()==ref.keys()==parent.keys()
        assert sum(t['n'] for t in plan.values())==dict(qwen=1509,deepseek=1264)[g]
        for b,v in plan.items():
            assert v['n']==len(events[b]) and v['layer']==ref[b]['layer']
            assert {k:v['arms'][k] for k in refs}=={k:ref[b]['arms'][k] for k in refs}==parent[b]['arms']
            assert set(v['arms'])==set(new+refs)
            lex=ref[b]['arms']['s_lex']
            for m in new:
                a=v['arms'][m]
                expected=15 if m=='matched' and b.startswith('Gson-') else 20
                assert a['limit']==expected and a['order']==lex['order'][:expected]
                assert a['prefix_ns']>=0 and a['prep']==lex['prep']+a['prefix_ns']/1e9
        for c in ('180','600','full'):
            limit=math.inf if c=='full' else int(c)
            stem=g+'_'+c
            cur=read(D/(stem+'.json'));prev=read(H/'e10'/(stem+'.json'))
            dynamic=read(H/'e12'/(stem+'.json'))['count']
            results=read(D/(stem+'_rows.json'));comp=read(D/(stem+'_pairs.json'))
            assert set(results['rows'])==set(new+refs+('count',))
            rows={}
            for m,by in results['rows'].items():
                rows[m]={}
                assert by.keys()==plan.keys()
                for b,v in by.items():
                    x=dict(zip(results['fields'],v));rows[m][b]=x
                    p=plan[b];ev=events[b]
                    base=p['arms'][m if m in refs else 's_lex']
                    arm=p['arms'][m] if m in new else base
                    order=arm['order'];prep=arm['prep']
                    r=dynamic[b] if m=='count' else (cur if m in new else prev)[m][b]
                    max_fail=rules[b.split('-')[0]]['max_total']
                    paid=min(prep,limit);nsum=0;started=[];hist=[];reason=None
                    for j,record in enumerate(r['completed']):
                        i,at,fee=record[:3]
                        assert i==order[j] and paid<limit and not reason
                        assert paid+ev[i][0]==at<=limit and fee>=0
                        started.append(i);state=ev[i][1];hist.append(state)
                        action='end'
                        if j+1<len(order) and at<limit:
                            action='pass' if state=='passed' else 'next'
                            if state in ('compile_failed','tests_failed') and m=='count':
                                if sum(y in ('compile_failed','tests_failed') for y in hist)>max_fail:action='failure'
                            if action in ('failure','pass'):reason=action
                        else:assert fee==0
                        if m=='count':assert record[3:]==[state,action]
                        nsum+=fee;paid=min(limit,at+fee/1e9)
                        if paid>=limit and j+1<len(order):reason='budget'
                    tail=order[len(started):]
                    partial_seconds=0
                    if r['interrupted']!=None:
                        partial_seconds=limit-paid
                        assert tail and not reason and tail[0]==r['interrupted'] and paid<limit<paid+ev[tail[0]][0]
                        paid=limit;reason='budget'
                    if not tail:reason='exhausted'
                    elif paid>=limit:reason='budget'
                    else:assert reason in ('failure','pass')
                    assert r['reason']==x['reason']==reason and r['spent']==x['spent']==paid
                    assert x['decision_ns']==nsum and x['partial']==r['interrupted']
                    assert x['done']==len(started) and x['prep']==base['prep']
                    assert x['prefix_ns']==arm.get('prefix_ns',0)
                    assert x['ids']==started and x['timeouts']==[i for i in started if ev[i][1]=='test_timeout']
                    raw=sum(ev[i][0] for i in started)
                    eq(x['raw_time'],raw);eq(x['partial_time'],partial_seconds)
                    net=min(limit,base['prep'])+raw+partial_seconds
                    eq(x['net'],net);eq(x['charged_control'],r['spent']-net)
                    eq(x['trace'],limit if r['interrupted']!=None else min(limit,base['prep']+raw))
                    mask=['F']*len(ev)
                    for i in set(base['order'])-set(order):mask[i]='L'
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
                    eq(v[6],y['trace']-x['trace']);eq(v[7],y['net']-x['net'])
                    assert v[8:11]==[int(x[k]!=y[k]) for k in ['ids','partial','timeouts']]
                    assert v[11:]==[sorted(t for t in a[k] if t not in q[k]) for k in ('passed','known') for a,q in [(x,y),(y,x)]]
                    nc+=1
                for typ,keys in [('bug',plan),('project',projects)]:
                    for label in keys:
                        rest=[v for b,v in table.items() if (b if typ=='bug' else b.split('-')[0])!=label]
                        for t in range(11):eq(comp['leave'][key][typ][label][t],sum(v[t] or 0 for v in rest))
                        nd+=1
                if c!='full':
                    cell=gate['cells'][key][g+'_'+c]
                    savings=sum(v[0] for v in table.values())
                    mb=min(sum(v[0] for i,v in table.items() if i!=b) for b in plan)
                    mp=min(sum(v[0] for b,v in table.items() if b.split('-')[0]!=p) for p in projects)
                    eq(cell['min_bug'],mb);eq(cell['min_project'],mp)
                    tb=min(math.fsum(a[6] for i,a in table.items() if i!=b) for b in plan)
                    tp=min(math.fsum(a[6] for i,a in table.items() if i.split('-')[0]!=z) for z in projects)
                    eq(cell['min_trace_bug'],tb);eq(cell['min_trace_project'],tp)
                    expect=dict(trace_better=math.fsum(a[6] for a in table.values())>0,trace_bug=tb>0,trace_project=tp>0,preserve_pass=all(v[2]>=0 for v in table.values()),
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
                    assert z['timeouts']==sum(len(t['timeouts']) for t in w)
                    for k in ['spent','prep','prefix_ns','decision_ns','done','raw_time','partial_time','charged_control','net','trace']:eq(z[k],sum(t[k] for t in w))
                    eq(z['capped'],average([t['capped'] for t in w if t['capped']!=None]))
                    eq(z['pass_capped'],average([t['pass_capped'] for t in w if t['pass_capped']!=None]))
                    for t in ['pass','known']:
                        hits=[v for v in w if v[t+'_rank']]
                        assert len(hits)==z[t+'_bugs']
                        for k in ['rank','time']:eq(z[t+'_'+k],average([v[t+'_'+k] for v in hits]))
                    assert z['causes']=={k:sum(v['reason']==k for v in w) for k in ['pass','failure','budget','exhausted']}
                    for code,name in zip('DFLABS',['completed','filtered','outside','abort','budget','stopped']):
                        selected=[e for b in bugs for e,y in zip(events[b],data[b]['mask']) if y==code]
                        assert z[name]==[len(selected),sum(e[1]=='passed' for e in selected),sum(e[2]==1 for e in selected)]
                    na+=1
                for key,by in comp['rows'].items():
                    agg=h['contrasts'][key]
                    for t,k in enumerate(['saved','capped_saved','d_pass','d_known','low','high','trace_saved','net_saved','different_ids','different_partial','different_timeout']):
                        eq(agg[k],sum(by[b][t] or 0 for b in bugs))
                    for t,k in [(2,'pass_loss'),(3,'known_loss'),(4,'possible_loss')]:
                        assert agg[k]==sum(by[b][t]<0 for b in bugs)
                    assert agg['possible_gain']==sum(by[b][5]>0 for b in bugs)
                    assert agg['n_capped']==sum(by[b][1]!=None for b in bugs)
    assert (ns,na,nc,nd)==(2520,288,5040,5328)
    assert gate['retained']==retain and gate['count_ok']==all(retain['count--'+k] for k in new+refs)
    assert gate['matched_ok']==all(retain['matched--'+k] for k in ('fixed20',)+refs)
    print('OK arm rows, strata rows, paired bounds and deletion rows',ns,na,nc,nd)
if __name__=='__main__':main()
