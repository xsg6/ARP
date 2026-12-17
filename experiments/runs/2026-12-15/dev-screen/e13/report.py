"""E13. No alternative ordering or simulation in the reporting stage."""
from prefix import *
from statistics import mean
NAMES=('count',)+M+BASE
PAIRS=[('count','matched'),('matched','fixed20'),('count','fixed20')]+[(m,b) for m in ('count',)+M for b in BASE]
FIELDS='spent prep prefix_ns decision_ns done mask partial pass_rank known_rank pass_time known_time capped pass_capped passed known unknown reason ids timeouts raw_time partial_time charged_control net trace'.split()
DELTA='saved capped_saved d_pass d_known low high trace_saved net_saved different_ids different_partial different_timeout extra_pass lost_pass extra_known lost_known'.split()
CODES={'D':'completed','F':'filtered','L':'outside','A':'abort','B':'budget','S':'stopped'}
def check():
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    assert lock['run_id']==run['run_id']==RUN
    assert lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    assert set(seal['files'])=={'lock.json',*(g+'_plans.json' for g in G)}
    assert set(run['artifacts'])==set(seal['files'])|{'sealed.json'}|{g+'_'+c+'.json' for g in G for c in CAPS}
    for table in [lock['files'],seal['files'],run['artifacts']]:
        for k,h in table.items():assert sha(D/k)==h
    for k,h in {**lock['before'],**lock['after']}.items():assert sha(ROOT/k)==h
def load(g,c):
    check()
    p=read(D/(g+'_plans.json'))
    e=read(ROOT/'e1'/(g+'_events.json'))
    fname=g+'_'+c+'.json'
    r=read(D/fname)
    refs=read(ROOT/'e10'/fname)
    r.update({m:refs[m] for m in BASE})
    r['count']=read(ROOT/'e12'/fname)['count']
    assert r.keys()==set(NAMES) and all(t.keys()==p.keys() for t in r.values())
    return p,e,r
def row(m,p,r,ev,c):
    base=p['arms'][m if m in BASE else 's_lex']
    a=p['arms'][m] if m in M else base
    ids=[v[0] for v in r['completed']]
    assert ids==a['order'][:len(ids)]
    reason=r['reason']
    code={'pass':'S','failure':'A','budget':'B','exhausted':'-'}[reason]
    mask=''.join('D' if i in ids else 'F' if i not in base['order'] else 'L' if i not in a['order'] else code for i in range(p['n']))
    assert '-' not in mask
    passed=[i for i in ids if ev[i][1]=='passed']
    known=[i for i in passed if ev[i][2]==1]
    unknown=[i for i in passed if ev[i][2] is None]
    assert not passed or passed==ids[-1:]
    cap=None if c=='full' else int(c)
    capval=math.inf if cap is None else cap
    pr=len(ids) if passed else 0;kr=len(ids) if known else 0
    pt=r['completed'][-1][1] if passed else None
    kt=pt if known else None
    raw=math.fsum(ev[i][0] for i in ids)
    fee=min(capval,a['prep'])-min(capval,base['prep'])+math.fsum(min(capval-z[1],z[2]/1e9) for z in r['completed'])
    net=r['spent']-fee
    trace=capval if r['interrupted']!=None else min(capval,base['prep']+raw)
    part=net-raw-min(capval,base['prep']) if r['interrupted']!=None else 0.
    assert part>=-1e-8 and math.isfinite(trace)
    return dict(spent=r['spent'],prep=base['prep'],prefix_ns=a.get('prefix_ns',0),decision_ns=sum(v[2] for v in r['completed']),
                done=len(ids),mask=mask,partial=r['interrupted'],pass_rank=pr,known_rank=kr,
                pass_time=pt,known_time=kt,capped=kt if known else cap,pass_capped=pt if passed else cap,
                passed=passed,known=known,unknown=unknown,reason=reason,ids=ids,
                timeouts=[i for i in ids if ev[i][1]=='test_timeout'],raw_time=raw,partial_time=part,
                charged_control=fee,net=net,trace=trace)
def avg(v):return mean(v) if v else None
def total(data,bugs,e):
    vals=[data[b] for b in bugs]
    o={k:sum(r[k] for r in vals) for k in ('spent','prep','prefix_ns','decision_ns','done','raw_time','partial_time','charged_control','net','trace')}
    o['timeouts']=sum(len(v['timeouts']) for v in vals)
    o['causes']={k:sum(r['reason']==k for r in vals) for k in ('pass','failure','budget','exhausted')}
    o['n']=len(vals);o['partial']=sum(r['partial']!=None for r in vals)
    o['capped']=avg([v['capped'] for v in vals if v['capped']!=None])
    o['pass_capped']=avg([v['pass_capped'] for v in vals if v['pass_capped']!=None])
    for t in ('pass','known'):
        hits=[v for v in vals if v[t+'_rank']]
        o[t+'_bugs']=len(hits)
        for k in ('rank','time'):o[t+'_'+k]=avg([v[t+'_'+k] for v in hits])
    for code,key in CODES.items():
        ids=[(b,i) for b in bugs for i,y in enumerate(data[b]['mask']) if y==code]
        o[key]=[len(ids),sum(e[b][i][1]=='passed' for b,i in ids),sum(e[b][i][2]==1 for b,i in ids)]
    return o
def contrast(x,y):
    ka,kb=bool(x['known']),bool(y['known'])
    lo,hi=bounds(ka,set(x['unknown']),kb,set(y['unknown']))
    return [y['spent']-x['spent'],y['capped']-x['capped'] if None not in (x['capped'],y['capped']) else None,
        int(bool(x['passed']))-int(bool(y['passed'])),int(ka)-int(kb),lo,hi,
        y['trace']-x['trace'],y['net']-x['net'],int(x['ids']!=y['ids']),
        int(x['partial']!=y['partial']),int(x['timeouts']!=y['timeouts']),
        *[sorted(set(u[k])-set(v[k])) for k in ('passed','known') for u,v in [(x,y),(y,x)]]]
def analyze(d,bugs):
    out={k:sum(d[b][i] for b in bugs if d[b][i]!=None) for i,k in enumerate(DELTA[:11])}
    out.update(pass_loss=sum(d[b][2]<0 for b in bugs),known_loss=sum(d[b][3]<0 for b in bugs),
               possible_loss=sum(d[b][4]<0 for b in bugs),possible_gain=sum(d[b][5]>0 for b in bugs),
               n_capped=sum(d[b][1]!=None for b in bugs))
    return out
def report():
    check()
    gate={}
    for g in G:
        summary={}
        for c in CAPS:
            plans,ev,r=load(g,c)
            bugs=list(plans)
            assert all(t in (0,1,None) and (t!=1 or state=='passed') for xs in ev.values() for dt,state,t in xs)
            data={m:{b:row(m,plans[b],r[m][b],ev[b],c) for b in bugs} for m in NAMES}
            pairs={x+'--'+y:{b:contrast(data[x][b],data[y][b]) for b in bugs} for x,y in PAIRS}
            strata={'pooled':bugs,**{z:[b for b in bugs if z in (project(b),plans[b]['layer'])] for z in P+L}}
            result={}
            for k,ids in strata.items():
                result[k]=dict(empty=sum(not plans[b]['arms']['s_lex']['order'] for b in ids),
                    methods={m:total(data[m],ids,ev) for m in NAMES},
                    contrasts={key:analyze(v,ids) for key,v in pairs.items()})
            summary[c]=result
            leave={}
            for key,v in pairs.items():
                def drop(ids):
                    w=analyze(v,ids)
                    return [w[k] for k in DELTA[:11]]
                leave[key]=dict(bug={b:drop([i for i in bugs if i!=b]) for b in bugs},
                      project={k:drop([i for i in bugs if project(i)!=k]) for k in P})
                if c!='full':
                    score=result['pooled']['contrasts'][key]
                    mb=min(z[0] for z in leave[key]['bug'].values())
                    mp=min(z[0] for z in leave[key]['project'].values())
                    tb=min(z[6] for z in leave[key]['bug'].values())
                    tp=min(z[6] for z in leave[key]['project'].values())
                    tests=dict(trace_better=score['trace_saved']>0,trace_bug=tb>0,trace_project=tp>0,preserve_pass=score['pass_loss']==0,preserve_known=score['known_loss']==0,
                               shared_truth=score['low']>=0,faster=score['saved']>0,del_bug=mb>0,del_project=mp>0)
                    gate.setdefault(key,{})[g+'_'+c]=dict(tests=tests,min_bug=mb,min_project=mp,min_trace_bug=tb,min_trace_project=tp,passed=all(tests.values()))
            save(g+'_'+c+'_rows',dict(fields=FIELDS,codes=CODES,
                 rows={m:{b:[x[k] for k in FIELDS] for b,x in d.items()} for m,d in data.items()}))
            save(g+'_'+c+'_pairs',dict(fields=DELTA,rows=pairs,leave_fields=DELTA[:11],leave=leave))
            print(g,c,'count vs matched',result['pooled']['contrasts']['count--matched'])
        save(g+'_summary',summary)
    retained={k:len(t)==4 and all(z['passed'] for z in t.values()) for k,t in gate.items()}
    save('gate',dict(cells=gate,retained=retained,
        count_ok=all(retained['count--'+k] for k in M+BASE),matched_ok=all(retained['matched--'+k] for k in ('fixed20',)+BASE)))
if __name__=='__main__':report()
