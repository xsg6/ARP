"""E15 read-only proof checks. Unknown labels shared via reachable Boolean state pairs."""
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
    assert sha(D/'PLAN.md')=='be4145d54fa916ff9fa56a118236e45b59202c92371f3b0c56ad7b02d7705bac'
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    assert lock['run_id']==run['run_id']=='run_20261218_f221bace'
    assert run['nice']>=10 and run['gpu']==False
    assert lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    for k,v in {**lock['before'],**lock['after']}.items():assert sha(H/k)==v
    for tab in (lock['files'],seal['files'],run['artifacts']):
        for k,v in tab.items():assert sha(D/k)==v
    new=('late_win','late_lex','now_win','cheap')
    names=new+('light','generation','fixed20')
    pairs=[('late_win',x) for x in names[1:]]+[('late_lex',x) for x in names[3:]]+[('now_win','fixed20')]
    projects=['Gson','Codec','Csv','JacksonCore']
    ns=na=nc=nd=0
    retain={};gate=read(D/'gate.json')
    for g in ('qwen','deepseek'):
        plan=read(D/(g+'_plans.json'));events=read(H/'e1'/(g+'_events.json'))
        old=read(H/'e10'/(g+'_plans.json'));ref=read(H/'e14'/(g+'_plans.json'))
        sums=read(D/(g+'_summary.json'))
        assert len(plan)==70 and plan.keys()==old.keys()==ref.keys()==events.keys()
        assert sum(t['n'] for t in plan.values())==dict(qwen=1509,deepseek=1264)[g]
        for b,v in plan.items():
            a=old[b]['arms'];n=v['n']
            assert n==len(events[b]) and set(v['arms'])==set(names)
            for k in ['s_win','s_lex']:
                assert v['screen'][k]==a[k]
                assert a[k]['order']==sorted(set(a[k]['order']),key=a['light']['order'].index)
            for m,f in v['arms'].items():
                if m not in new:assert f==ref[b]['arms'][m]
                else:
                    src=a['s_win' if m=='now_win' else 'cheap' if m=='cheap' else 'light']
                    assert f['full']==src['order'] and f['base']==src['prep'] and f['sort_ns']==0
                assert f['order']==f['full'][:20] and f['prefix_ns']>=0
                assert f['prep']==f['base']+(f['sort_ns']+f['prefix_ns'])/1e9
        for c in ('180','600'):
            limit=int(c);stem=g+'_'+c
            cur=read(D/(stem+'.json'));prev=read(H/'e14'/(stem+'.json'))
            assert set(cur)==set(new)
            cur['fixed20']=read(H/'e13'/(stem+'.json'))['fixed20']
            for m in ['generation','light']:cur[m]=prev[m]
            results=read(D/(stem+'_rows.json'));comp=read(D/(stem+'_pairs.json'))
            assert set(results['rows'])==set(names)
            rows={}
            for m,by in results['rows'].items():
                rows[m]={}
                assert by.keys()==plan.keys()
                for b,v in by.items():
                    x=dict(zip(results['fields'],v));rows[m][b]=x
                    f=plan[b]['arms'][m];ev=events[b];r=cur[m][b]
                    assert x['sort_ns']==f['sort_ns'] and x['prefix_ns']==f['prefix_ns']
                    assert x['prep']==f['base'] and x['calls']==0
                    pool=f['full'];order=f['order'];paid=f['prep']
                    pivot=None;suffix=None;extra=0.;switch=0
                    nsum=0;started=[];reason=None
                    for j,(i,at,fee) in enumerate(r['completed']):
                        assert not reason and j<20 and paid<limit and order[j]==i and i not in started
                        assert paid+ev[i][0]==at<=limit and fee>=0
                        started.append(i);nsum+=fee
                        if j+1==len(order) or at==limit:assert fee==0
                        paid=min(limit,at+fee/1e9)
                        if j+1==len(order):reason='exhausted'
                        elif paid>=limit:reason='budget'
                        elif ev[i][1]=='passed':reason='pass'
                        elif m.startswith('late_') and pivot is None and ev[i][1]=='compile_failed':
                            pivot=[i,j+1,at,paid]
                            screen=old[b]['arms']['s_'+m[5:]]
                            extra=min(limit-paid,screen['prep'])
                            if extra>=limit-paid or paid+extra>=limit:
                                paid=limit;reason='budget';continue
                            paid+=extra
                            pool=screen['order']
                            # Frozen lists are subsequences. Use original positions, not the runner's set difference.
                            suffix=[k for k in pool if f['full'].index(k)>j][:19-j]
                            order=started.copy()+suffix
                            switch=r['switch_ns'];assert switch>=0
                            paid=min(limit,paid+switch/1e9)
                            if not suffix:reason='exhausted'
                            elif paid>=limit:reason='budget'
                    assert r.get('trigger')==x['trigger']==pivot and r.get('tail')==x['tail']==suffix
                    assert r.get('screen_paid',0)==x['screen_paid']==extra
                    assert r.get('switch_ns',0)==x['switch_ns']==switch
                    tail=order[len(started):];partial_seconds=0.
                    if r['interrupted'] is not None:
                        assert tail and not reason and tail[0]==r['interrupted'] and paid<limit<paid+ev[tail[0]][0]
                        partial_seconds=limit-paid;paid=limit;reason='budget'
                    if not order:reason='exhausted'
                    assert reason==x['reason']==r['reason'] and paid==x['spent']==r['spent']
                    assert x['decision_ns']==nsum and x['partial']==r['interrupted']
                    assert x['ids']==started and x['done']==len(started)
                    assert x['timeouts']==[i for i in started if ev[i][1]=='test_timeout']
                    raw=sum(ev[i][0] for i in started)
                    eq(x['raw_time'],raw);eq(x['partial_time'],partial_seconds)
                    net=f['base']+extra+raw+partial_seconds
                    eq(x['net'],net);eq(x['charged_control'],r['spent']-net)
                    eq(x['trace'],limit if r['interrupted'] is not None else min(limit,f['base']+raw+extra))
                    base=dict(order=pool)
                    mask=['F']*len(ev)
                    for i in set(base['order'])-set(order):mask[i]='L'
                    for i in started:mask[i]='D'
                    for i in tail:mask[i]={'budget':'B','pass':'S'}[reason]
                    assert x['mask']==''.join(mask)
                    assert x['passed']==[i for i in started if ev[i][1]=='passed']
                    assert x['known']==[i for i in started if ev[i][2]==1]
                    assert x['unknown']==[i for i in x['passed'] if ev[i][2] is None]
                    for t,ids in [('pass',x['passed']),('known',x['known'])]:
                        rank=started.index(ids[0])+1 if ids else 0
                        assert rank==x[t+'_rank']
                        eq(x[t+'_time'],r['completed'][rank-1][1] if rank else None)
                        eq(x['capped' if t=='known' else 'pass_capped'],x[t+'_time'] if rank else limit)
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
                    eq(v[6],y['trace']-x['trace']);eq(v[7],y['pass_capped']-x['pass_capped'])
                    assert v[8:11]==[int(x[k]!=y[k]) for k in ['ids','partial','timeouts']]
                    assert v[11]==int(len(set(x['passed']+y['passed']))==2)
                    eq(v[12],x['charged_control']+y['charged_control'])
                    assert v[13:]==[sorted(t for t in a[k] if t not in q[k]) for k in ('passed','known') for a,q in [(x,y),(y,x)]]
                    nc+=1
                for typ,keys in [('bug',plan),('project',projects)]:
                    for label in keys:
                        rest=[v for b,v in table.items() if (b if typ=='bug' else b.split('-')[0])!=label]
                        for t in range(13):eq(comp['leave'][key][typ][label][t],sum(v[t] or 0 for v in rest))
                        nd+=1
                cell=gate['cells'][key][g+'_'+c]
                good=all(v[2]>=0 and v[3]>=0 for v in table.values())
                for col,field in [(0,'saved'),(1,'capped_saved'),(4,'low'),(7,'pass_saved')]:
                    checks=[math.fsum(v[col] for v in table.values())]
                    for mode in ('bug','project'):
                        value=min(v[col] for v in comp['leave'][key][mode].values())
                        eq(value,cell['minima'][mode][field]);checks.append(value)
                    if min(checks)<0:good=False
                def margin(v):return max(v[0],v[1],v[7])-v[12]
                a=margin([math.fsum(v[t] for v in table.values()) for t in range(13)])
                eq(cell['margin'],a)
                good=good and a>0
                for mode in ['bug','project']:
                    z=min(map(margin,comp['leave'][key][mode].values()))
                    eq(z,cell['minima'][mode]['margin'])
                    good=good and z>0
                assert cell['passed']==good
                retain[key]=retain.get(key,True) and good
            for layer in ['pooled',*projects]:
                bugs=[b for b in plan if layer in ['pooled',b.split('-')[0]]]
                h=sums[c][layer]
                for m,data in rows.items():
                    z=h['methods'][m];w=[data[b] for b in bugs]
                    assert z['n']==len(w) and z['partial']==sum(t['partial'] is not None for t in w)
                    assert z['triggers']==sum(t['trigger'] is not None for t in w)
                    assert z['empty_switch']==sum(t['tail']==[] for t in w)
                    assert z['timeouts']==sum(len(t['timeouts']) for t in w)
                    for k in ['spent','prep','sort_ns','calls','prefix_ns','decision_ns','done','raw_time','partial_time','charged_control','net','trace','switch_ns','screen_paid']:eq(z[k],sum(t[k] for t in w))
                    eq(z['capped'],average([t['capped'] for t in w if t['capped']!=None]))
                    eq(z['pass_capped'],average([t['pass_capped'] for t in w if t['pass_capped']!=None]))
                    for t in ['pass','known']:
                        hits=[v for v in w if v[t+'_rank']]
                        assert len(hits)==z[t+'_bugs']
                        for k in ['rank','time']:eq(z[t+'_'+k],average([v[t+'_'+k] for v in hits]))
                    assert z['causes']=={k:sum(v['reason']==k for v in w) for k in ['pass','budget','exhausted']}
                    for code,name in zip('DFLBS',['completed','filtered','outside','budget','stopped']):
                        selected=[e for b in bugs for e,y in zip(events[b],data[b]['mask']) if y==code]
                        assert z[name]==[len(selected),sum(e[1]=='passed' for e in selected),sum(e[2]==1 for e in selected)]
                    na+=1
                for key,by in comp['rows'].items():
                    agg=h['contrasts'][key]
                    for t,k in enumerate(['saved','capped_saved','d_pass','d_known','low','high','trace_saved','pass_saved','different_ids','different_partial','different_timeout','replaced','both_controls']):
                        eq(agg[k],sum(by[b][t] or 0 for b in bugs))
                    for t,k in [(2,'pass_loss'),(3,'known_loss'),(4,'possible_loss')]:
                        assert agg[k]==sum(by[b][t]<0 for b in bugs)
                    assert agg['possible_gain']==sum(by[b][5]>0 for b in bugs)
    assert (ns,na,nc,nd)==(1960,140,3080,3256)
    assert gate['retained']==retain and gate['late_win_ok']==all(retain['late_win--'+k] for k in names[1:])
    print('OK arm rows, strata rows, paired bounds and deletion rows',ns,na,nc,nd)
if __name__=='__main__':main()
