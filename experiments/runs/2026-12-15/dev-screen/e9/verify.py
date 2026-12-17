"""Read-only independent audit of the sealed orders, charges, outcomes and tables."""
from pathlib import Path
import math,hashlib,json,statistics
if not __debug__:raise RuntimeError('E9 requires assertions enabled')
D=Path(__file__).resolve().parent
H=D.parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eq(a,b):
    if a is None or b is None:assert a==b
    else:assert abs(a-b)<1e-7,(a,b)
def avg(v):return statistics.mean(v) if v else None
def main():
    assert __debug__
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    assert lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    assert run['nice']>=10 and not run['gpu'] and run['run_id']==lock['run_id']
    assert set(seal['files'])=={'lock.json','qwen_plans.json','deepseek_plans.json'}
    for root,items in [(D,seal['files']),(D,run['artifacts']),(D,lock['files']),(H,lock['before']),(H,lock['after'])]:
        for k,v in items.items():assert sha(root/k)==v,k
    summary=read(D/'summary.json')
    projects=['Codec','Csv','Gson','JacksonCore']
    names=['lex','win','light32']
    methods=['all',*names,'multi',*['s_'+m for m in names]]
    n=checked=paired=groups=0
    for g in ('qwen','deepseek'):
        base=read(H/'e8'/(g+'_plans.json'))
        plans=read(D/(g+'_plans.json'))
        events=read(H/'e1'/(g+'_events.json'))
        detail=read(D/(g+'_groups.json'))
        assert base.keys()==plans.keys()==events.keys()==detail.keys() and len(base)==70
        assert sum(x['n'] for x in base.values())==dict(qwen=1509,deepseek=1264)[g]
        assert sum(len(x['order']) for x in base.values())==dict(qwen=840,deepseek=545)[g]
        for b,x in base.items():
            o=x['order'];ev=events[b];info=detail[b]
            assert (info['layer'],info['eligible'],info['n'])==(x['layer'],len(o),len(ev))
            assert sorted(o+x['static']+x['syntax'])==list(range(len(ev)))
            assert all(ev[i][1]=='compile_failed' for i in x['static']+x['syntax'])
            for m in names:
                a=plans[b][m];ids=[x['arms'][m]['groups'][i] for i in o]
                first=[o[ids.index(k)] for k in ids]
                assert a['keep']==[i for i,j in zip(o,first) if i==j]
                assert a['omit']==[[i,j] for i,j in zip(o,first) if i!=j]
                assert a['extra_ns']>=0 and a['prep']==x['arms'][m]['prep']+a['extra_ns']/1e9
                expected=[]
                for k in dict.fromkeys(ids):
                    members=[[i,*ev[i][1:]] for i,j in zip(o,ids) if j==k]
                    if len(members)>1 and any(v[1]=='passed' for v in members):
                        expected.append(dict(group=k,items=members))
                assert info['passing_groups'][m]==expected
                groups+=1
        for c in ('180','600','full'):
            cap=float(c) if c!='full' else math.inf
            block=read(D/(g+'_'+c+'_pairs.json'))
            stat=read(D/(g+'_'+c+'.json'))
            dyn=read(H/'e8'/(g+'_'+c+'.json'))
            ref=read(H/'e7'/(g+'_'+c+'.json'))['all']
            out={}
            for m in methods:
                static=m.startswith('s_');key=m[2:] if static else m
                out[m]={}
                for b,p in base.items():
                    ev=events[b];o=p['order']
                    r=(stat[key] if static else ref if m=='all' else dyn[key])[b]
                    arm=p['arms'].get(key)
                    st=plans[b][key] if static else None
                    prep=st['prep'] if static else arm['prep'] if arm else p['all_prep']
                    extra=st['extra_ns'] if static else 0 if not arm else r['decision_ns']
                    fee=arm['conversion_ns']+arm['group_ns'] if arm else 0
                    omitted=[i for i,j in st['omit']] if static else [i for i,j in r.get('skips',[])]
                    order=st['keep'] if static else [i for i in o if i not in omitted]
                    done=order[:r['done']]
                    wait=order[r['done']:]
                    assert len(done)==r['done'] and sorted(done+wait+omitted)==sorted(o)
                    if static:assert r['decision_ns']==0 and not r['skips']
                    if m!='all':
                        assert [i for i,t in r['completed']]==done
                        times=[t for i,t in r['completed']]
                        for i,j in r['skips']:
                            assert j in done and o.index(j)<o.index(i) and arm['groups'][i]==arm['groups'][j]
                            assert ev[j][1] in ('compile_failed','tests_failed')
                        if not static:
                            for i in done:
                                assert not any(arm['groups'][j]==arm['groups'][i] and ev[j][1] in ('compile_failed','tests_failed')
                                               for j in done[:done.index(i)])
                    else:times=[]
                    acc=prep
                    for ix,i in enumerate(done):
                        acc+=ev[i][0]
                        if m=='all':times.append(acc)
                        assert times[ix]<=cap
                        if static:eq(times[ix],acc)
                        else:assert acc-1e-8<=times[ix]<=acc+extra/1e9+1e-8
                    interrupted=r['interrupted']
                    if arm and not static:acc+=extra/1e9
                    if interrupted is not None:
                        assert wait and wait[0]==interrupted and acc+ev[interrupted][0]>cap-1e-8
                    if wait and interrupted is None:assert acc>=cap-1e-8
                    spent=cap if wait else min(cap,acc)
                    eq(spent,r['spent'])
                    d=dict(zip(block['fields'],block['rows'][m][b]))
                    out[m][b]=d
                    assert d['interrupt']==interrupted and d['done']==len(done)
                    assert [d[k] for k in ('prep','group_ns','extra_ns')]==[prep,fee,extra]
                    eq(d['spent'],spent)
                    for kind,hit in [('known',lambda i:ev[i][2]==1),('pass',lambda i:ev[i][1]=='passed')]:
                        for reason,indices in [('hit',done),('omitted',omitted),('budget',wait)]:
                            assert d[reason+'_'+kind]==list(filter(hit,indices))
                        rank=next((j for j,i in enumerate(done,1) if hit(i)),0)
                        assert rank==d[kind+'_rank']==r['known' if kind=='known' else 'plausible']
                        t=times[rank-1] if rank else None
                        eq(t,d[kind+'_time'])
                        if kind=='known':
                            capped=t if rank else cap if math.isfinite(cap) else None
                            eq(capped,r['capped']);eq(capped,d['capped'])
                    n+=1
                for layer in ['pooled',*projects,'ok','configuration','none']:
                    bugs=[b for b in base if layer in ('pooled',b.split('-')[0],base[b]['layer'])]
                    h=summary[g][c][layer];a=h['methods'][m];v=[out[m][b] for b in bugs]
                    assert h['empty']==sum(not base[b]['order'] for b in bugs)
                    assert a['n']==len(v) and a['interrupted']==sum(y['interrupt'] is not None for y in v)
                    for k in ('spent','prep','done','extra_ns','group_ns'):eq(a[k],sum(y[k] for y in v))
                    eq(a['mean_capped'],avg([y['capped'] for y in v if y['capped'] is not None]))
                    for t in ['known','pass']:
                        for reason in ['hit','omitted','budget']:
                            k=reason+'_'+t
                            assert a[k]==sum(len(y[k]) for y in v)
                        hits=[y for y in v if y['hit_'+t]]
                        assert a[t+'_bugs']==len(hits)
                        for metric in ['time','rank']:
                            k=t+'_'+metric
                            eq(a[k],avg([y[k] for y in hits]))
                    checked+=1
            for m in names:
                x=out[m];y=out['s_'+m];v=block['contrasts'][m]
                for t in ('known','pass'):
                    for a,b,f in [(x,y,'dynamic'),(y,x,'static')]:
                        k='hit_'+t
                        assert v[t][f+'_only']==[j for j in base if a[j][k] and not b[j][k]]
                        delta={j:sorted(i for i in a[j][k] if i not in b[j][k]) for j in base}
                        assert v[t]['extra_'+f]=={j:u for j,u in delta.items() if u}
                for k in ('spent','capped'):
                    z=v[k]
                    delta={b:x[b][k]-y[b][k] for b in base if None not in (x[b][k],y[b][k])}
                    assert z['n']==len(delta)
                    eq(z['delta'],sum(delta.values()))
                    assert z['positive']==sum(i>0 for i in delta.values()) and z['negative']==sum(i<0 for i in delta.values())
                    for b in base:eq(z['del_bug'][b],sum(t for j,t in delta.items() if j!=b))
                    for p in projects:eq(z['del_project'][p],sum(t for j,t in delta.items() if j.split('-')[0]!=p))
                    paired+=len(base)
    assert (groups,n,checked,paired)==(420,3360,384,2520)
    print('OK. Frozen orders, arm rows, strata rows, paired metric rows',groups,n,checked,paired)
if __name__=='__main__':main()
