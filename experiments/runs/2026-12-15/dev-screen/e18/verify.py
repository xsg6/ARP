"""Reconstruct the allocations and charges independently from frozen files."""
from merge import *
def check(p,items):
    for k,h in items.items():assert sha(p/k)==h,k
def close(a,b):assert abs(a-b)<1e-7,(a,b)
def rebuild(m,src,log):
    # Enumeration among eligible candidates, not the original merge code.
    ids=[sorted(range(len(a['light']['score'])),key=lambda i:(-a['light']['score'][i],i)) for a in src]
    order=[(s,i,j) for s in range(2) for j,i in enumerate(ids[s],1)]
    def key(t):
        s,i,j=t
        if m=='generation':return (-log[s]['generation'][i],s,i)
        if m in ('alt_q','alt_d'):return (j,s if m=='alt_q' else -s)
        if m in ('q_only','d_only'):return (j,s)
        return (-(log[s]['generation'][i] if m=='gen_head' else src[s][m]['score'][i]),s)
    if m in ('q_only','d_only'):order=[x for x in order if x[0]==int(m=='d_only')]
    out=[]
    while order and len(out)<20:
        if m in SEM+('gen_head',):
            eligible=[next(t for t in order if t[0]==s) for s in {t[0] for t in order}]
        else:eligible=order
        x=min(eligible,key=key);out.append(list(x));order.remove(x)
    return out
def audit_row(m,p,ev,cap,fee,r):
    t=p['plan']+sum(p['pay']);done=[];hit=cut=None;checks=0;sources=[]
    end='limit' if len(p['order'])==20 else 'exhausted'
    for s,i,j in p['order']:
        if t==cap:end='deadline';break
        sources.append(s);dt,kind,y=ev[s][i];t+=round(dt*NS)
        if t>cap:cut=[s,i];end='cut';t=cap;break
        done.append(t)
        if kind=='passed':hit=[s,i,len(done),t,y];end='passed'
        old=t;t=min(cap,t+fee);checks+=t-old
        if hit:break
    assert r['check']==checks and r['spent']==t and r['done_ns']==done and r['hit']==hit
    assert cut==r['cut'] and end==r['reason'] and [sources.count(s) for s in range(2)]==r['starts']
    assert r['switch']==sum(a!=b for a,b in zip(sources,sources[1:]))
    return [int(hit is not None and hit[-1]==1),int(hit is not None),t/NS,
        (hit[3] if hit else cap)/NS,(hit[3] if hit and hit[-1]==1 else cap)/NS]
def interval(a,b):
    # Enumerate legal outcomes for up to two different first-pass identities.
    x=a['hit'];y=b['hit']
    def truth(v):
        if not v:return [0]
        return [0,1] if v[-1] is None else [v[-1]]
    vals=[i-j for i in truth(x) for j in truth(y) if not(x and y and x[:2]==y[:2]) or i==j]
    return [min(vals),max(vals)]
def main():
    seal=read(D/'sealed.json');run=read(D/'run.json');plans=read(D/'plans.json');s=read(D/'summary.json')
    assert seal['run_id']==run['run_id']==RUN and seal['sealed']<=run['finished']
    for group in ['before','after']:check(ROOT,seal[group])
    check(D,seal['files']);check(D,run['artifacts']);assert s['run_sha']==sha(D/'run.json')
    fee=seal['timing']['check_ns'];assert fee==max(1,round(seal['timing']['raw_ns']/100000))
    frozen=[read(ROOT/('e1/'+g+'_frozen.json')) for g in G]
    gen=[read(ROOT/('d10/'+g+'_scores.json')) for g in G]
    event=[read(ROOT/('e1/'+g+'_events.json')) for g in G]
    assert len(plans)==70 and all(set(db)==set(plans) for db in frozen+gen+event)
    for b,j in plans.items():
        src=[d[b] for d in frozen];logs=[d[b] for d in gen]
        assert j['n']==[len(e[b]) for e in event]
        for m,p in j['arms'].items():
            assert p['order']==rebuild(m,src,logs) and p['plan']>0
            pay=[round(a[m if m in SEM else 'light']['prep']*NS) if a['light']['order'] else 0 for a in src]
            if m=='generation':pay=[0,0]
            if m=='q_only':pay[1]=0
            if m=='d_only':pay[0]=0
            assert pay==p['pay']
    decisions=[]
    for c in CAPS:
        tag=str(c);rows={m:read(D/(m+'_'+tag+'.json')) for m in M}
        pairs=read(D/('paired_'+tag+'.json'));result=s['results'][tag];vals={}
        for m,v in rows.items():
            assert set(v)==set(plans)
            z=vals[m]={b:audit_row(m,plans[b]['arms'][m],[a[b] for a in event],c*NS,fee,r) for b,r in v.items()}
            for group in ['all']+list(BLOCKS):
                names=[b for b in z if group=='all' or project(b)==group]
                a=result['arms'][m];mt=a['all'] if group=='all' else a['projects'][group]
                assert mt['n']==len(names)
                for i,k in enumerate(pairs['keys'][:5]):close(mt[k],math.fsum(z[b][i] for b in names))
                assert mt['unknown']==sum(bool(v[b]['hit'] and v[b]['hit'][-1] is None) for b in names)
                assert mt['complete']==sum(len(v[b]['done_ns']) for b in names)
        for m in ['multi','light']:
            for ref in M:
                if m==ref:continue
                stats=result['pairs'][m][ref];x=pairs['values'][m][ref]
                for b in plans:
                    assert x[b]==[i-j for i,j in zip(vals[m][b],vals[ref][b])]+interval(rows[m][b],rows[ref][b])
                for i,k in enumerate(pairs['keys']):
                    t=stats['metrics'][k];a={b:v[i] for b,v in x.items()}
                    close(t['delta'],math.fsum(a.values()))
                    drops=[math.fsum(v for b,v in a.items() if b!=y) for y in a]
                    close(t['drop_bug'][0],min(drops));close(t['drop_bug'][1],max(drops))
                    for g in BLOCKS:
                        close(t['drop_project'][g],math.fsum(v for b,v in a.items() if project(b)!=g))
                        close(t['project'][g],math.fsum(v for b,v in a.items() if project(b)==g))
                    if i<2:
                        assert set(t['gain'])=={b for b in a if a[b]>0} and set(t['loss'])=={b for b in a if a[b]<0}
                t=stats['metrics'];p=t['known']
                floor=min([p['drop_bug'][0]]+list(p['drop_project'].values()))
                assert stats['strict_delete']==(floor>0)
                assert stats['ok']==(p['delta']>0 and floor>=0 and t['passed']['delta']>=0 and t['lower']['delta']>=0)
        def win(m,refs):return all(result['pairs'][m][r]['ok'] for r in refs)
        decisions.append([win('light',('q_only','d_only')),win('multi',BASE),win('multi',M[:-1])])
    assert [s['decision'][k] for k in ('complement','semantic','weighted')]==list(map(all,zip(*decisions)))
    print('OK 700 allocations, 1400 traces, 2520 paired records, deadlines, unknown truth, deletions and decisions')
if __name__=='__main__':main()
