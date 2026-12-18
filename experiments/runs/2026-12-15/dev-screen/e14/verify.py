"""E14 read-only proof checks. Unknown labels shared via reachable Boolean state pairs."""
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
    assert sha(D/'PLAN.md')=='ee9c0508481ffaeaa5f834e5445f5513e6bb180fca67956d974f96abeb6063e8'
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    assert lock['run_id']==run['run_id']=='run_20261218_670b2307'
    assert run['nice']>=10 and run['gpu']==False
    assert lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    for k,v in {**lock['before'],**lock['after']}.items():assert sha(H/k)==v
    for tab in (lock['files'],seal['files'],run['artifacts']):
        for k,v in tab.items():assert sha(D/k)==v
    new=('light','multi','single','mean','generation')
    pairs=[('multi',m) for m in new if m!='multi']+[('light','generation'),('fixed20','light')]
    projects=['Gson','Codec','Csv','JacksonCore']
    ns=na=nc=nd=0
    retain={};gate=read(D/'gate.json')
    for g in ('qwen','deepseek'):
        plan=read(D/(g+'_plans.json'));events=read(H/'e1'/(g+'_events.json'))
        f=read(H/'e1'/(g+'_frozen.json'));s=read(H/'d10'/(g+'_scores.json'))
        ref=read(H/'e13'/(g+'_plans.json'))
        sums=read(D/(g+'_summary.json'))
        assert len(plan)==70 and plan.keys()==f.keys()==s.keys()==ref.keys()==events.keys()
        assert sum(t['n'] for t in plan.values())==dict(qwen=1509,deepseek=1264)[g]
        for b,v in plan.items():
            n=v['n']
            assert n==len(events[b]) and s[b]['light']==f[b]['light']['score']
            assert set(v['arms'])==set(new)|{'fixed20'}
            for m,a in v['arms'].items():
                if m=='fixed20':
                    u=ref[b]['arms'];lex=u['s_lex']
                    assert a['full']==[i for i in f[b]['light']['order'] if i in lex['order']]==lex['order']
                    assert a['base']==lex['prep'] and a['order']==u[m]['order']
                    assert a['prefix_ns']==u[m]['prefix_ns'] and a['prep']==u[m]['prep']
                else:
                    scores=s[b]['generation'] if m=='generation' else f[b][m]['score']
                    assert n==len(scores) and a['full']==sorted(range(n),key=scores.__getitem__,reverse=True)
                    if m=='generation':assert a['base']==0
                    else:assert a['base']==f[b][m]['prep'] and a['full']==f[b][m]['order']
                assert a['order']==a['full'][:20] and a['sort_ns']>=0 and a['prefix_ns']>=0
                assert m=='generation' or a['sort_ns']==0
                assert a['calls']==(n if m in ('single','mean','multi') else 0)
                assert a['prep']==a['base']+(a['sort_ns']+a['prefix_ns'])/1e9
        for c in ('180','600'):
            limit=int(c)
            stem=g+'_'+c
            cur=read(D/(stem+'.json'));prev=read(H/'e13'/(stem+'.json'))
            assert set(cur)==set(new)
            results=read(D/(stem+'_rows.json'));comp=read(D/(stem+'_pairs.json'))
            assert set(results['rows'])==set(new)|{'fixed20'}
            rows={}
            for m,by in results['rows'].items():
                rows[m]={}
                assert by.keys()==plan.keys()
                for b,v in by.items():
                    x=dict(zip(results['fields'],v));rows[m][b]=x
                    p=plan[b];ev=events[b]
                    arm=p['arms'][m]
                    base=dict(order=arm['full'],prep=arm['base'])
                    order=arm['order'];prep=arm['prep']
                    r=(cur if m in new else prev)[m][b]
                    assert x['calls']==arm['calls'] and x['sort_ns']==arm['sort_ns']
                    paid=min(prep,limit);nsum=0;started=[];hist=[];reason=None
                    for j,record in enumerate(r['completed']):
                        i,at,fee=record[:3]
                        assert i==order[j] and paid<limit and not reason
                        assert paid+ev[i][0]==at<=limit and fee>=0
                        started.append(i);state=ev[i][1];hist.append(state)
                        action='end'
                        if j+1<len(order) and at<limit:
                            action='pass' if state=='passed' else 'next'
                            if action=='pass':reason=action
                        else:assert fee==0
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
                    else:assert reason=='pass'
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
                    assert v[12:]==[sorted(t for t in a[k] if t not in q[k]) for k in ('passed','known') for a,q in [(x,y),(y,x)]]
                    nc+=1
                for typ,keys in [('bug',plan),('project',projects)]:
                    for label in keys:
                        rest=[v for b,v in table.items() if (b if typ=='bug' else b.split('-')[0])!=label]
                        for t in range(12):eq(comp['leave'][key][typ][label][t],sum(v[t] or 0 for v in rest))
                        nd+=1
                cell=gate['cells'][key][g+'_'+c]
                good=all(v[2]>=0 and v[3]>=0 for v in table.values())
                for col,field in [(0,'saved'),(1,'capped_saved'),(4,'low'),(7,'pass_saved')]:
                    checks=[math.fsum(v[col] for v in table.values())]
                    for mode in ('bug','project'):
                        value=min(v[col] for v in comp['leave'][key][mode].values())
                        eq(value,cell['minima'][mode][field]);checks.append(value)
                    if min(checks)<0 or (col==1 and min(checks)==0):good=False
                assert cell['passed']==good
                retain[key]=retain.get(key,True) and good
            for layer in ['pooled',*projects]:
                bugs=[b for b in plan if layer in ['pooled',b.split('-')[0]]]
                h=sums[c][layer]
                for m,data in rows.items():
                    z=h['methods'][m];w=[data[b] for b in bugs]
                    assert z['n']==len(w) and z['partial']==sum(t['partial'] is not None for t in w)
                    assert z['timeouts']==sum(len(t['timeouts']) for t in w)
                    for k in ['spent','prep','sort_ns','calls','prefix_ns','decision_ns','done','raw_time','partial_time','charged_control','net','trace']:eq(z[k],sum(t[k] for t in w))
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
                    for t,k in enumerate(['saved','capped_saved','d_pass','d_known','low','high','trace_saved','pass_saved','different_ids','different_partial','different_timeout','replaced']):
                        eq(agg[k],sum(by[b][t] or 0 for b in bugs))
                    for t,k in [(2,'pass_loss'),(3,'known_loss'),(4,'possible_loss')]:
                        assert agg[k]==sum(by[b][t]<0 for b in bugs)
                    assert agg['possible_gain']==sum(by[b][5]>0 for b in bugs)
    assert (ns,na,nc,nd)==(1680,120,1680,1776)
    assert gate['retained']==retain and gate['multi_ok']==(retain['multi--light'] and retain['multi--generation'])
    print('OK arm rows, strata rows, paired bounds and deletion rows',ns,na,nc,nd)
if __name__=='__main__':main()
