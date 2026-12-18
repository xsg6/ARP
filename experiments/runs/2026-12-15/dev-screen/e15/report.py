"""E15. Summarize each paid path and compare on shared candidate truth."""
from prefix import *
from statistics import mean
NAMES=M+REF
PAIRS=[('late_win',m) for m in NAMES if m!='late_win']+[
      ('late_lex',m) for m in ('fixed20','light','generation','cheap')]+[('now_win','fixed20')]
FIELDS='spent prep sort_ns prefix_ns decision_ns calls done mask partial pass_rank known_rank pass_time known_time capped pass_capped passed known unknown reason ids timeouts raw_time partial_time charged_control net trace trigger screen_paid switch_ns tail'.split()
METRICS='saved capped_saved d_pass d_known low high trace_saved pass_saved different_ids different_partial different_timeout replaced both_controls'.split()
DELTA=METRICS+'extra_pass lost_pass extra_known lost_known'.split()
CODES={'D':'completed','F':'filtered','L':'outside','B':'budget','S':'stopped'}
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
    old=read(ROOT/'e14'/fname)
    for m in ('light','generation'):r[m]=old[m]
    r['fixed20']=read(ROOT/'e13'/fname)['fixed20']
    assert r.keys()==set(NAMES) and all(t.keys()==p.keys() for t in r.values())
    return p,e,r
def row(m,p,r,ev,c):
    a=p['arms'][m]
    base=dict(order=a['full'],prep=a['base'])
    ids=[v[0] for v in r['completed']]
    trigger=r.get('trigger');screen=r.get('screen_paid',0.);sw=r.get('switch_ns',0);tail=r.get('tail')
    selected=a['order']
    if tail is not None:
        pivot=trigger[1]
        selected=selected[:pivot]+tail
        base['order']=p['screen'][LATE[m]]['order']
    assert ids==selected[:len(ids)] and len(ids)==len(set(ids))<=20
    reason=r['reason']
    code={'pass':'S','budget':'B','exhausted':'-'}[reason]
    mask=''.join('D' if i in ids else 'F' if i not in base['order'] else 'L' if i not in selected else code for i in range(p['n']))
    assert '-' not in mask
    passed=[i for i in ids if ev[i][1]=='passed']
    known=[i for i in passed if ev[i][2]==1]
    unknown=[i for i in passed if ev[i][2] is None]
    assert not passed or passed==ids[-1:]
    cap=capval=int(c)
    pr=len(ids) if passed else 0;kr=len(ids) if known else 0
    pt=r['completed'][-1][1] if passed else None
    kt=pt if known else None
    raw=math.fsum(ev[i][0] for i in ids)
    fee=min(capval,a['prep'])-min(capval,base['prep'])+math.fsum(min(capval-z[1],z[2]/1e9) for z in r['completed'])
    if trigger:fee+=min(max(0.,capval-trigger[3]-screen),sw/1e9)
    net=r['spent']-fee
    trace=capval if r['interrupted'] is not None else min(capval,base['prep']+raw+screen)
    part=net-raw-screen-min(capval,base['prep']) if r['interrupted'] is not None else 0.
    assert part>=-1e-8 and math.isfinite(trace)
    assert abs(r['spent']-(base['prep']+screen+raw+part+fee))<1e-7
    return dict(spent=r['spent'],prep=base['prep'],sort_ns=a['sort_ns'],calls=a['calls'],prefix_ns=a.get('prefix_ns',0),decision_ns=sum(v[2] for v in r['completed']),
                done=len(ids),mask=mask,partial=r['interrupted'],pass_rank=pr,known_rank=kr,
                pass_time=pt,known_time=kt,capped=kt if known else cap,pass_capped=pt if passed else cap,
                passed=passed,known=known,unknown=unknown,reason=reason,ids=ids,
                timeouts=[i for i in ids if ev[i][1]=='test_timeout'],raw_time=raw,partial_time=part,
                charged_control=fee,net=net,trace=trace,trigger=trigger,screen_paid=screen,switch_ns=sw,tail=tail)
def avg(v):return mean(v) if v else None
def total(data,bugs,e):
    vals=[data[b] for b in bugs]
    o={k:sum(r[k] for r in vals) for k in ('spent','prep','sort_ns','calls','prefix_ns','decision_ns','done','raw_time','partial_time','charged_control','net','trace','screen_paid','switch_ns')}
    o['triggers']=sum(r['trigger'] is not None for r in vals)
    o['empty_switch']=sum(r['tail']==[] for r in vals)
    o['timeouts']=sum(len(v['timeouts']) for v in vals)
    o['causes']={k:sum(r['reason']==k for r in vals) for k in ('pass','budget','exhausted')}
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
    return [y['spent']-x['spent'],y['capped']-x['capped'],
        int(bool(x['passed']))-int(bool(y['passed'])),int(ka)-int(kb),lo,hi,
        y['trace']-x['trace'],y['pass_capped']-x['pass_capped'],int(x['ids']!=y['ids']),
        int(x['partial']!=y['partial']),int(x['timeouts']!=y['timeouts']),
        int(bool(x['passed'] and y['passed'] and x['passed']!=y['passed'])),
        x['charged_control']+y['charged_control'],
        *[sorted(set(u[k])-set(v[k])) for k in ('passed','known') for u,v in [(x,y),(y,x)]]]
def analyze(d,bugs):
    out={k:math.fsum(d[b][i] for b in bugs) for i,k in enumerate(METRICS)}
    out.update(pass_loss=sum(d[b][2]<0 for b in bugs),known_loss=sum(d[b][3]<0 for b in bugs),
               possible_loss=sum(d[b][4]<0 for b in bugs),possible_gain=sum(d[b][5]>0 for b in bugs))
    return out

def test(score,leave):
    def margin(row):
        z=[row[k] for k in ('saved','pass_saved','capped_saved')]
        return max(z)-row['both_controls']
    def valid(row):
        return min(row[k] for k in ('saved','capped_saved','pass_saved','low'))>=0 and margin(row)>0
    minima={}
    ok=score['pass_loss']==score['known_loss']==0 and valid(score)
    for key,group in leave.items():
        rows=[dict(zip(METRICS,x)) for x in group.values()]
        minima[key]={v:min(row[v] for row in rows) for v in ('saved','capped_saved','pass_saved','low')}
        minima[key]['margin']=min(map(margin,rows))
        ok=ok and all(map(valid,rows))
    return dict(minima=minima,margin=margin(score),passed=ok)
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
            strata={'pooled':bugs,**{z:[b for b in bugs if z==project(b)] for z in P}}
            result={}
            for k,ids in strata.items():
                result[k]=dict(methods={m:total(data[m],ids,ev) for m in NAMES},
                    contrasts={key:analyze(v,ids) for key,v in pairs.items()})
            summary[c]=result
            leave={}
            for key,v in pairs.items():
                def drop(ids):
                    w=analyze(v,ids)
                    return [w[k] for k in METRICS]
                leave[key]=dict(bug={b:drop([i for i in bugs if i!=b]) for b in bugs},
                      project={k:drop([i for i in bugs if project(i)!=k]) for k in P})
                gate.setdefault(key,{})[g+'_'+c]=test(result['pooled']['contrasts'][key],leave[key])
            save(g+'_'+c+'_rows',dict(fields=FIELDS,codes=CODES,
                 rows={m:{b:[x[k] for k in FIELDS] for b,x in d.items()} for m,d in data.items()}))
            save(g+'_'+c+'_pairs',dict(fields=DELTA,rows=pairs,leave_fields=METRICS,leave=leave))
            print(g,c,'late_win vs now_win',result['pooled']['contrasts']['late_win--now_win'])
        save(g+'_summary',summary)
    retained={k:len(t)==4 and all(z['passed'] for z in t.values()) for k,t in gate.items()}
    save('gate',dict(cells=gate,retained=retained,
        late_win_ok=all(retained['late_win--'+k] for k in NAMES if k!='late_win')))
if __name__=='__main__':report()
