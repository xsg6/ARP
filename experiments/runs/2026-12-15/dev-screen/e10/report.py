"""All correctness labels and past traces are used only after E10 has finished."""
from first import *
from statistics import mean
BASE=M+tuple('dyn_'+m for m in DYN)
NAMES=tuple('stop_'+m for m in M)+BASE
PAIRS=[('stop_'+m,m) for m in M]+[('stop_s_win','stop_'+m) for m in M[:-1]]+[
    ('stop_s_lex','stop_all'),('stop_all','stop_cheap'),('stop_cheap','stop_light')]
FIELDS='spent prep decision_ns done mask partial pass_rank known_rank pass_time known_time capped pass_capped passed known unknown'.split()
DELTA='saved capped_saved d_pass d_known low high extra_pass lost_pass extra_known lost_known'.split()
CODES={'D':'completed','F':'filtered','J':'skipped','B':'budget','S':'stopped'}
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
    a=read(ROOT/'e8'/(g+'_plans.json'))
    fname=g+'_'+c+'.json'
    v=read(ROOT/'e5'/fname)
    r={'stop_'+k:x for k,x in read(D/fname).items()}
    r.update(light=v['light'],cheap=v['cheap'],all=read(ROOT/'e7'/fname)['all'])
    r.update({'s_'+k:x for k,x in read(ROOT/'e9'/fname).items()})
    r.update({'dyn_'+k:x for k,x in read(ROOT/'e8'/fname).items()})
    assert r.keys()==set(NAMES) and all(t.keys()==p.keys() for t in r.values())
    return p,e,a,r
def row(m,p,a,r,ev,c):
    cap=None if c=='full' else int(c)
    stop=m.startswith('stop_');dyn=m.startswith('dyn_')
    arm=p['arms']['all' if dyn else m.removeprefix('stop_')]
    prep=a['arms'][m[4:]]['prep'] if dyn else arm['prep']
    order=arm['order']
    skip={i for i,j in r.get('skips',[])}
    if stop:
        ids=[i for i,t,n in r['completed']]
        times=[t for i,t,n in r['completed']]
        ns=sum(n for i,t,n in r['completed'])
    elif m in ('light','cheap','all'):
        ids=order[:r['done']];times=[];t=prep;ns=0
        for i in ids:
            t+=ev[i][0];times.append(t)
    else:
        ids=[i for i,t in r['completed']]
        times=[t for i,t in r['completed']]
        ns=r['decision_ns']
    assert not set(ids)&skip and len(set(ids))==len(ids)
    waiting='S' if stop and r['reason']=='pass' else 'B'
    mask=''.join('F' if i not in order else 'D' if i in ids else 'J' if i in skip else waiting for i in range(p['n']))
    passed=[i for i in ids if ev[i][1]=='passed']
    known=[i for i in passed if ev[i][2]==1]
    unknown=[i for i in passed if ev[i][2] is None]
    def info(xs):
        j=ids.index(xs[0]) if xs else None
        return (j+1,times[j]) if j is not None else (0,None)
    pr,pt=info(passed);kr,kt=info(known)
    capped=kt if kr else cap
    if not stop:
        assert (r['plausible'],r['known'],r['done'])==(pr,kr,len(ids))
        assert r['capped']==capped
    else:assert not passed or (passed==ids[-1:] and not skip)
    return dict(spent=r['spent'],prep=prep,decision_ns=ns,done=len(ids),mask=mask,partial=r['interrupted'],
                pass_rank=pr,known_rank=kr,pass_time=pt,known_time=kt,capped=capped,pass_capped=pt if pr else cap,
                passed=passed,known=known,unknown=unknown)
def avg(v):return mean(v) if v else None
def total(data,bugs,e):
    vals=[data[b] for b in bugs]
    o={k:sum(r[k] for r in vals) for k in ('spent','prep','decision_ns','done')}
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
        *[sorted(set(u[k])-set(v[k])) for k in ('passed','known') for u,v in [(x,y),(y,x)]]]
def analyze(d,bugs):
    out={k:sum(d[b][i] for b in bugs if d[b][i]!=None) for i,k in enumerate(DELTA[:6])}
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
            plans,ev,prev,r=load(g,c)
            bugs=list(plans)
            assert all(t in (0,1,None) and (t!=1 or state=='passed') for xs in ev.values() for dt,state,t in xs)
            data={m:{b:row(m,plans[b],prev[b],r[m][b],ev[b],c) for b in bugs} for m in NAMES}
            pairs={x+'--'+y:{b:contrast(data[x][b],data[y][b]) for b in bugs} for x,y in PAIRS}
            strata={'pooled':bugs,**{z:[b for b in bugs if z in (project(b),plans[b]['layer'])] for z in P+L}}
            result={}
            for k,ids in strata.items():
                result[k]=dict(empty=sum(not plans[b]['arms']['all']['order'] for b in ids),
                    methods={m:total(data[m],ids,ev) for m in NAMES},
                    contrasts={key:analyze(v,ids) for key,v in pairs.items()})
            summary[c]=result
            leave={}
            for key,v in pairs.items():
                def drop(ids):
                    w=analyze(v,ids)
                    return [w[k] for k in DELTA[:6]]
                leave[key]=dict(bug={b:drop([i for i in bugs if i!=b]) for b in bugs},
                      project={k:drop([i for i in bugs if project(i)!=k]) for k in P})
                if c!='full':
                    score=result['pooled']['contrasts'][key]
                    mb=min(z[0] for z in leave[key]['bug'].values())
                    mp=min(z[0] for z in leave[key]['project'].values())
                    tests=dict(preserve_pass=score['pass_loss']==0,preserve_known=score['known_loss']==0,
                               shared_truth=score['low']>=0,faster=score['saved']>0,del_bug=mb>0,del_project=mp>0)
                    gate.setdefault(key,{})[g+'_'+c]=dict(tests=tests,min_bug=mb,min_project=mp,passed=all(tests.values()))
            save(g+'_'+c+'_rows',dict(fields=FIELDS,codes=CODES,
                 rows={m:{b:[x[k] for k in FIELDS] for b,x in d.items()} for m,d in data.items()}))
            save(g+'_'+c+'_pairs',dict(fields=DELTA,rows=pairs,leave_fields=DELTA[:6],leave=leave))
            print(g,c,'win vs lex',result['pooled']['contrasts']['stop_s_win--stop_s_lex'])
        save(g+'_summary',summary)
    retained={k:len(t)==4 and all(z['passed'] for z in t.values()) for k,t in gate.items()}
    save('gate',dict(cells=gate,retained=retained,
        win_vs_all_stops=all(retained['stop_s_win--stop_'+m] for m in M[:-1])))
if __name__=='__main__':report()
