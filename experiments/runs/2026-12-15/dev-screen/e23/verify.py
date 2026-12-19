"""Independent numerical checks. Run from a sibling layout with e1 and e21."""
from pathlib import Path
import json,hashlib,math,statistics
if not __debug__:raise SystemExit('Do not run in optimized mode')
D=Path(__file__).resolve().parent
E=D.parent/'e21'
get=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
total=math.fsum
avg=statistics.fmean
def close(x,y):
    assert math.isclose(x,y,rel_tol=1.e-12,abs_tol=1.e-9),(x,y)
def test():
    assert __debug__
    lock=get(D/'sealed.json')
    for root,key in ((D,'program'),(D.parent,'inputs')):
        for p,h in lock[key].items():assert sha(root/p)==h
    jobs=get(E/'finished.json')['jobs']
    before=get(E/'summary.json')['rows']
    src=get(E/'sealed.json')
    sch=get(D/'schedule.json')
    models=get(D/'models.json')
    r=get(D/'summary.json')
    assert r['run']==lock['run'] and src['empty']==lock['empty'] and len(src['empty'])==7
    projects={'Codec','Csv','Gson','JacksonCore'}
    arms=['B0','B3','head','L','M','LF','SF','MF']
    assert len(sch)==len(src['blocks'])==117 and len(models)==8
    data={};fitrows={};ns=1000000000
    assert set(r['rows'])==set(r['summary'])=={'qwen','deepseek'}
    for g,num in [('qwen',460),('deepseek',418)]:
        scores=get(D.parent/'e1'/(g+'_frozen.json'))
        bugs={x['bug'] for x in sch if x['gen']==g}
        assert bugs==set(r['rows'][g])==set(before[g])
        assert len(bugs)+sum(t==g for n,t in lock['empty'])==62
        assert sum(len(x['ids']) for x in sch if x['gen']==g)==num
        for j,b in enumerate(sch):
            if b['gen']!=g:continue
            n,ids=b['bug'],b['ids'];size=len(ids);q=scores[n];srcb=src['blocks'][j]
            assert (j,n,g,ids)==(b['index'],srcb['bug'],srcb['gen'],srcb['ids'])
            assert ids==q['light']['order'][:8] and size==len(set(ids)) and set(b['arms'])==set(arms)
            routes=[]
            for m in ('B0','B3'):
                p=E/'jobs'/f'{j:02}_{m}.json'
                assert sha(p)==jobs[p.name]
                v=get(p);rows=v['rows']
                assert [x['i'] for x in rows]==ids and not before[g][n][m]['wrong']
                ticks=[x['start_ns'] for x in rows]+[v['wall_ns']]
                for u,x in enumerate(rows):
                    assert ticks[u]<=x['finish_ns']<=x['end_ns']<=ticks[u+1]
                    assert x['finish_ns']-ticks[u]<=180*ns
                    assert not any(st.get('timeout') for st in x['stages'].values())
                routes.append((ticks,[x['finish_ns'] for x in rows],[x['status'] for x in rows]))
            data[j]=routes
            (a,fa,states),(b3,fb,checks)=routes
            assert states==[dict(syntax_failed='compile_failed',trigger_failed='tests_failed').get(x,x) for x in checks]
            for m in arms[3:]:
                xx=[]
                for t,i in enumerate(ids):
                    light=q['light']['score'][i]
                    v=[light,t+1,size]
                    if m in ('M','MF','SF'):v+=[q['single' if m=='SF' else 'multi']['score'][i]/light-0.5]
                    if m in ('LF','SF','MF'):
                        v+=[sum(s==k for s in states[:t])/t if t else 0 for k in ('compile_failed','passed')]
                    xx.append((v,(b3[t+1]-b3[t]-a[t+1]+a[t])/ns))
                fitrows[j,m]=xx
            u=r['rows'][g][n]
            hits=[i for i,s in zip(ids,states) if s=='passed']
            assert u['passed']==hits and before[g][n]['B0']['unknown']==u['unknown']==before[g][n]['B3']['unknown']
            assert u['known']==[i for i in hits if i not in u['unknown']]
            grid=[b3[-1]]+[a[k]+b3[0]+b3[-1]-b3[k] for k in range(1,size)]+[a[-1]]
            assert grid==u['grid']
            close(u['max_light'],(grid[0]-min(grid))/ns)
            close(u['max_multi'],u['max_light']+q['light']['prep']-q['multi']['prep'])
            for m in arms:
                z=u['methods'][m];k=z['k']
                assert b['arms'][m]['k']==k and 0<=k<=size
                if m in arms[:3]:assert k==dict(B0=size,B3=0,head=1)[m]
                fee=q[dict(M='multi',MF='multi',SF='single').get(m,'light')]['prep']
                assert fee==b['fee'][m]==z['fee']
                time=fa[:k]+[(a[k] if k else 0)+b3[0]+x-b3[k] for x in fb[k:]]
                ret=[t/ns+fee for t in time]
                assert z['at']==ret and z['wall']==grid[k]/ns and z['total']==fee+z['wall']
                for field,key in [('passed','first'),('known','correct')]:
                    t=[t for i,t in zip(ids,ret) if i in u[field]]
                    assert z[key]==(min(t) if t else None)
                for cap in (180,600):
                    e=[i for i,t in zip(ids,ret) if t<=cap]
                    assert z['caps'][str(cap)]==dict(completed=len(e),passed=[i for i in hits if i in e],known=[i for i in u['known'] if i in e])
                if m in ('B0','B3'):
                    for name in ('total','first','correct','wall'):assert z[name]==before[g][n][m][name]
        stats=r['summary'][g];bybug=r['rows'][g]
        for name in ('max_light','max_multi'):close(stats[name],total(x[name] for x in bybug.values()))
        for m in arms:
            z=stats['methods'][m];v=[x['methods'][m] for x in bybug.values()]
            for k in ('total','wall','fee'):close(z[k],total(x[k] for x in v))
            for k in ('first','correct'):close(z[k],avg(x[k] for x in v if x[k]!=None))
            assert z['direct_pools']==sum(x['k']>0 for x in v) and z['direct_items']==sum(x['k'] for x in v)
            assert z['all_direct']==sum(x['k']==len(x['at']) for x in v)
            for c in ('180','600'):
                for field in ('passed','known'):assert z['budget'][c][field]==sum(bool(x['caps'][c][field]) for x in v)
        assert set(stats['comparisons'])=={'B3','head','LF','SF','M'}
        for m,z in stats['comparisons'].items():
            d={n:t['methods'][m]['total']-t['methods']['MF']['total'] for n,t in bybug.items()}
            assert d==z['delta']
            s=total(d.values());close(s,z['net'])
            win=s>0
            for n in bugs:
                val=s-d[n];close(val,z['drop'][n]);win=win and val>0
            for p in projects:
                val=s-total(v for n,v in d.items() if n.startswith(p+'-'))
                close(val,z['drop_project'][p]);win=win and val>0
            for c in ('180','600'):
                for field in ('passed','known'):
                    def seen(k):return {n for n,t in bybug.items() if t['methods'][k]['caps'][c][field]}
                    missing=seen(m)-seen('MF')
                    assert missing==set(z['loss'][c][field])
                    if missing:win=False
            assert z['success']==(win and all(stats['methods'][m][k]>stats['methods']['MF'][k] for k in ('first','correct')))
        assert stats['main']==stats['comparisons']['B3']['success']
        assert stats['extra']==all(z['success'] for z in stats['comparisons'].values())
        for p in projects:
            f=models[g+'-'+p]
            keys={j for j,x in enumerate(sch) if x['gen']==g}
            test={j for j in keys if sch[j]['bug'].startswith(p+'-')}
            assert test and set(f['train'])==keys-test
            for m in arms[3:]:
                z=f[m];train=[row for j in keys-test for row in fitrows[j,m]]
                assert z['n']==len(train)
                for values,mu,sd in zip(zip(*(x for x,y in train)),z['mu'],z['sd'],strict=True):
                    close(avg(values),mu);close(statistics.pstdev(values) or 1,sd)
                def design(v):return [1]+[(x-mu)/sd for x,mu,sd in zip(v,z['mu'],z['sd'],strict=True)]
                def model(v):return total(x*y for x,y in zip(design(v),z['coef'],strict=True))
                for i,w in enumerate(z['coef']):
                    # Zero gradient of the penalized loss, intercept exempt.
                    close(total((model(v)-y)*design(v)[i] for v,y in train),0 if i==0 else -w)
                for j in test:
                    out=sch[j]['arms'][m];pred=[]
                    for v,_ in fitrows[j,m]:
                        pred.append(model(v))
                        if pred[-1]<=0:break
                    assert out['k']==sum(t>0 for t in pred)
                    for x,y in zip(pred,out['pred'],strict=True):close(x,y)
    assert len(data)==117
    for k in ('main','extra'):assert r[k]==all(x[k] for x in r['summary'].values())
    print('OK 234 paired paths, 878 items, 40 ridge fits, 936 schedules, budgets, costs, bounds and gates')
if __name__=='__main__':test()
