"""E10 read-only proof checks. Unknown labels shared via reachable Boolean state pairs."""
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
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    assert lock['run_id']==run['run_id'] and lock['phase']==run['phase']=='development'
    assert run['nice']>=10 and not run['gpu']
    assert lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    assert set(seal['files'])=={'lock.json','qwen_plans.json','deepseek_plans.json'}
    for root,table in [(D,lock['files']),(D,seal['files']),(D,run['artifacts']),(H,lock['before']),(H,lock['after'])]:
        for k,h in table.items():assert sha(root/k)==h,k
    ns=na=nc=nd=0
    gate=read(D/'gate.json')
    retain={}
    projects=('Codec','Csv','Gson','JacksonCore')
    six=['light','cheap','all','s_light32','s_lex','s_win']
    pairs=[('stop_'+k,k) for k in six]+[('stop_s_win','stop_'+k) for k in six[:-1]]+[
        ('stop_s_lex','stop_all'),('stop_all','stop_cheap'),('stop_cheap','stop_light')]
    for g in ['qwen','deepseek']:
        plan=read(D/(g+'_plans.json'))
        events=read(H/'e1'/(g+'_events.json'))
        old={k:read(H/k/(g+'_plans.json')) for k in ['e5','e8','e9']}
        sums=read(D/(g+'_summary.json'))
        assert len(plan)==70 and plan.keys()==events.keys()
        assert sum(t['n'] for t in plan.values())==dict(qwen=1509,deepseek=1264)[g]
        for b,p in plan.items():
            a=p['arms'];e=old['e5'][b];f=old['e8'][b];s=old['e9'][b]
            assert a['light']['order']==e['order'] and a['cheap']['order']==e['keep']
            assert p['layer']==f['layer']
            assert p['n']==len(events[b]) and sorted(e['order'])==list(range(p['n']))
            for k in ['light','cheap']:assert a[k]['prep']==e['arms'][k]['prep']
            assert a['all']==dict(order=f['order'],prep=f['all_prep'])
            for k in six[3:]:
                groups=f['arms'][k[2:]]['groups']
                order=[i for j,i in enumerate(f['order']) if groups[i] not in [groups[t] for t in f['order'][:j]]]
                assert a[k]['order']==order==s[k[2:]]['keep']
                assert a[k]['prep']==s[k[2:]]['prep']
        for c in ('180','600','full'):
            limit=math.inf if c=='full' else int(c)
            stem=g+'_'+c
            cont={k:read(H/k/(stem+'.json')) for k in ('e5','e7','e8','e9')}
            new=read(D/(stem+'.json'))
            results=read(D/(stem+'_rows.json'))
            comp=read(D/(stem+'_pairs.json'))
            assert set(results['rows'])==set(six+['stop_'+k for k in six]+['dyn_'+k for k in ['lex','win','light32','multi']])
            rows={}
            for m,by in results['rows'].items():
                rows[m]={}
                assert by.keys()==plan.keys()
                stop=m.startswith('stop_');dyn=m.startswith('dyn_')
                k=m[5:] if stop else m[4:] if dyn else m
                for b,v in by.items():
                    x=dict(zip(results['fields'],v));rows[m][b]=x
                    p=plan[b];ev=events[b]
                    arm=p['arms']['all' if dyn else k]
                    order=arm['order'];prep=old['e8'][b]['arms'][k]['prep'] if dyn else arm['prep']
                    if stop:r=new[k][b]
                    elif dyn:r=cont['e8'][k][b]
                    elif k in six[:2]:r=cont['e5'][k][b]
                    elif k=='all':r=cont['e7']['all'][b]
                    else:r=cont['e9'][k[2:]][b]
                    skips={i for i,j in r.get('skips',[])}
                    available=[i for i in order if i not in skips]
                    done=available[:len(r['completed']) if stop else r['done']]
                    tail=available[len(done):]
                    assert x['done']==len(done) and x['prep']==prep
                    assert x['partial']==r['interrupted'] and x['spent']==r['spent']
                    if stop:
                        clock=min(prep,limit);times=[]
                        assert done==[i for i,t,n in r['completed']]
                        for j,(i,t,n) in enumerate(r['completed']):
                            assert clock<limit and clock+ev[i][0]==t<=limit
                            assert n>=0 and (n==0 or (t<limit and j+1<len(order)))
                            times.append(t);clock=min(limit,t+n/1e9)
                        assert all(ev[i][1]!='passed' for i in done[:-1])
                        if r['interrupted'] is not None:
                            assert tail and r['interrupted']==tail[0] and clock<limit<clock+ev[tail[0]][0]
                            assert not done or ev[done[-1]][1]!='passed'
                            clock=limit
                        if tail and clock<limit:assert done and ev[done[-1]][1]=='passed'
                        reason='exhausted' if not tail else 'budget' if clock==limit else 'pass'
                        assert r['reason']==reason and r['spent']==clock
                        assert x['decision_ns']==sum(t[2] for t in r['completed'])
                    else:
                        reason='budget'
                        assert x['decision_ns']==r.get('decision_ns',r.get('ns',0))
                        times=[];clock=prep
                        if dyn or k in six[3:]:
                            assert [i for i,t in r['completed']]==done
                            times=[t for i,t in r['completed']]
                        else:
                            for i in done:clock+=ev[i][0];times.append(clock)
                        assert r['known']==x['known_rank'] and r['plausible']==x['pass_rank']
                        eq(r['capped'],x['capped'])
                        if tail:eq(r['spent'],limit)
                        else:eq(r['spent'],min(limit,prep+sum(ev[i][0] for i in done)+x['decision_ns']/1e9))
                    mask=['F']*len(ev)
                    for i in done:mask[i]='D'
                    for i in skips:mask[i]='J'
                    for i in tail:mask[i]='S' if reason=='pass' else 'B'
                    assert x['mask']==''.join(mask)
                    assert x['passed']==[i for i in done if ev[i][1]=='passed']
                    assert x['known']==[i for i in done if ev[i][2]==1]
                    assert x['unknown']==[i for i in x['passed'] if ev[i][2] is None]
                    for t,ids in [('pass',x['passed']),('known',x['known'])]:
                        rank=done.index(ids[0])+1 if ids else 0
                        assert rank==x[t+'_rank']
                        eq(x[t+'_time'],times[rank-1] if rank else None)
                    eq(x['capped'],x['known_time'] if x['known'] else None if c=='full' else limit)
                    eq(x['pass_capped'],x['pass_time'] if x['passed'] else None if c=='full' else limit)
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
                assert h['empty']==sum(not plan[b]['arms']['all']['order'] for b in bugs)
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
                    for code,name in zip('DFJBS',['completed','filtered','skipped','budget','stopped']):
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
    assert (ns,na,nc,nd)==(6720,768,5880,6216)
    assert gate['retained']==retain and gate['win_vs_all_stops']==all(retain['stop_s_win--stop_'+k] for k in six[:-1])
    print('OK arm rows, strata rows, paired bounds and deletion rows',ns,na,nc,nd)
if __name__=='__main__':main()
