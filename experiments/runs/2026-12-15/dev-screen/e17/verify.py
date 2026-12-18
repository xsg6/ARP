"""E17 independent arithmetic checks. No fitting or rule selection."""
from pool import *
def close(a,b,tol=1e-8):assert abs(a-b)<tol,(a,b)
def check_hash(folder,items):
    for k,h in items.items():assert sha(folder/k)==h,k
def margin(v,d):
    left=[mean([x for k,x in d.items() if k!=b]) for b in d]
    close(v['delta'],mean(d.values()))
    close(v['min_bug'],min(left));close(v['max_bug'],max(left))
    for p in BLOCKS:close(v['projects'][p],mean([x for k,x in d.items() if project(k)!=p]))
    assert v['stable']==(min(left+list(v['projects'].values()))>0)
def logistic(f,v):
    t=f['coef'][0]+math.fsum((x-a)/s*c for x,a,s,c in zip(v,f['mu'],f['sd'],f['coef'][1:]))
    return 1/(1+math.exp(-t))
def audit(g,r,l):
    ev=take('e1/'+g+'_events.json',l['after'])
    db=read(D/(g+'_inputs.json'));models=read(D/(g+'_models.json'));pred=read(D/(g+'_predictions.json'))
    cases=read(D/(g+'_cases.json'))
    nz={b for b in ev if ev[b]}
    y={b:int('passed' in [a[1] for a in ev[b]]) for b in ev}
    assert len(nz)==r['nonempty'] and sum(y.values())==r['passed']
    for b in ev:
        assert cases['labels'][b]['passed']==[i for i,a in enumerate(ev[b]) if a[1]=='passed']
    for m in METHODS:
        for k in BLOCKS:
            rows=models[m][k]
            assert {v['project'] for v in rows}==set(BLOCKS)-{k} and len(rows)==3
            ps={b:[] for b in nz if project(b)==k};ts=[]
            for v in rows:
                cal=v['project'];tr=v['train'];ca=v['cal']
                assert len(tr)==len(set(tr)) and set(tr)=={b for b in nz if project(b) not in (k,cal)}
                assert set(ca)=={b for b in nz if project(b)==cal}
                f=v['fit'];np=sum(y[b] for b in tr)
                assert v['npos']==np and v['cpos']==sum(y[b] for b in ca)
                x={b:db[b]['x'][m] for b in nz}
                if m in ('max','union'):scores={b:x[b][0] for b in nz}
                elif m=='prior' or np in (0,len(tr)):
                    close(f['constant'],(np+1)/(len(tr)+2))
                    scores=dict.fromkeys(nz,f['constant'])
                else:
                    scores={b:logistic(f,x[b]) for b in nz}
                    close(sum(scores[b]-y[b] for b in tr),0,1.1e-7)
                    for j,w in enumerate(f['coef'][1:]):
                        col=[x[b][j] for b in tr];mu=mean(col);sd=pstdev(col) or 1
                        close(mu,f['mu'][j]);close(sd,f['sd'][j])
                        close(w+sum((scores[b]-y[b])*(x[b][j]-mu)/sd for b in tr),0,1.1e-7)
                z=[scores[b] for b in ca if y[b]]
                if z:close(v['threshold'],min(z))
                else:assert v['threshold'] is None
                ts.append(v['threshold'])
                for b in ps:ps[b].append(scores[b])
            for b,t in ps.items():
                a=pred[m][b];close(a['p'],sum(t)/3)
                for i in range(3):close(t[i],a['ps'][i])
                eligible=[i for i,h in enumerate(ts) if h is not None]
                assert a['skip']==(len(eligible)>1 and not any(a['ps'][i]>=ts[i] for i in eligible))
        assert all(pred[m][b]['p']==0 and not pred[m][b]['skip'] for b in set(ev)-nz)
        assert r['skip'][m]['lost']==sorted(b for b in nz if pred[m][b]['skip'] and y[b])
        for tag,mt in r['prediction'].items():
            bugs=[b for b in ev if (tag in ('all','nonempty') or project(b)==tag.split('_')[0])
                  and (tag.endswith('all') or b in nz)]
            pos=[b for b in bugs if y[b]];neg=list(set(bugs)-set(pos));p={b:pred[m][b]['p'] for b in bugs}
            close(mt[m]['brier'],mean((p[b]-y[b])**2 for b in bugs))
            if pos and neg:
                close(mt[m]['roc'],mean((p[b]>p[d])+.5*(p[b]==p[d]) for b in pos for d in neg))
                close(mt[m]['ap'],mean(sum(p[d]>=p[b] for d in pos)/sum(p[d]>=p[b] for d in bugs) for b in pos))
        if m!='multi':
            margin(r['paired'][m],{b:(pred[m][b]['p']-y[b])**2-(pred['multi'][b]['p']-y[b])**2 for b in nz})
    for k,src in zip(FLOWS,['e14','e15']):
        old=take(src+'/'+g+'_600.json',l['after'])[k]
        for c in CAPS:
            tag=k+'_'+str(c);tab=r['service'][tag]
            records=read(D/(g+'_'+tag+'.json'))
            for m,rows in records.items():
                mt=tab['metrics'][m];hits=[];good=[];unk=[]
                for b,a in rows.items():
                    gate=0;prep=db[b]['flow'][k][1];skip=False
                    if m!='no_gate' and b in nz:
                        s,ns=db[b]['cost'][m];q=pred[m][b]
                        gate=s+(ns+q['ns'])/NS;skip=q['skip']
                        if k=='light' and m not in ('gen','prior'):prep-=db[b]['flow'][k][2]
                    close(a['gate'],gate);close(a['down'],0 if skip else prep)
                    assert skip==a['skip']
                    shift=gate+prep-db[b]['flow'][k][1]
                    expected=[];cut=None
                    if not skip:
                        for i,t,fee in old[b]['completed']:
                            if t+shift>c:
                                if t+shift-ev[b][i][0]<c:cut=i
                                break
                            expected.append([i,t+shift])
                    assert [x[0] for x in expected]==[x[0] for x in a['done']] and cut==a['cut']
                    for left,right in zip(expected,a['done']):close(left[1],right[1])
                    close(a['spent'],gate if skip else min(c,old[b]['spent']+shift))
                    if expected and ev[b][expected[-1][0]][1]=='passed':
                        i,t=expected[-1];assert a['hit'][:2]==[i,len(expected)] and a['hit'][-1]==ev[b][i][-1]
                        close(t,a['hit'][2]);hits.append(b)
                        if ev[b][i][-1]==1:good.append(b)
                        if ev[b][i][-1] is None:unk.append(b)
                    else:assert not a['hit']
                assert [len(hits),len(good),len(unk)]==[mt['hit'],mt['known'],mt['unknown']]
                if m=='no_gate':h0=set(hits);g0=set(good);u0=set(unk)
                assert set(mt['lost'])==h0-set(hits) and set(mt['known_lost'])==g0-set(good)
                assert mt['bound']==[len(good)-len(g0)-len(u0-set(unk)),len(good)-len(g0)+len(set(unk)-u0)]
                close(mt['spent'],sum(v['spent'] for v in rows.values()))
                if m!='multi':
                    pair=tab['paired'][m];ds={b:rows[b]['spent']-records['multi'][b]['spent'] for b in db}
                    close(pair['delta'],sum(ds.values()));close(pair['min_bug'],sum(ds.values())-max(ds.values()))
                    for p in BLOCKS:close(pair['projects'][p],sum(x for b,x in ds.items() if project(b)!=p))
                    assert pair['stable']==(min([pair['min_bug']]+list(pair['projects'].values()))>0)
                assert mt['safe']==(not r['skip'][m]['lost'] and not mt['lost'] and not mt['known_lost'] and mt['bound'][0]>=0)
            refs=['no_gate']+[m for m in BASE if tab['metrics'][m]['safe']]
            assert refs==tab['required']
            assert tab['success']==(tab['metrics']['multi']['safe'] and all(tab['paired'][m]['stable'] and tab['paired'][m]['bound'][0]>=0 for m in refs))
def main():
    l=read(D/'lock.json');s=read(D/'sealed.json');r=read(D/'run.json');summary=read(D/'summary.json')
    assert l['run_id']==r['run_id']==RUN and l['locked']<=s['sealed']<=r['finished']
    for p,m in [(ROOT,l['before']),(ROOT,l['after']),(D,l['files']),(D,s['files']),(D,r['artifacts'])]:check_hash(p,m)
    assert summary['run_sha']==sha(D/'run.json')
    for g in G:audit(g,summary['results'][g],l)
    results=list(summary['results'].values())
    def ok(methods):return all(r['paired'][m]['stable'] for r in results for m in methods)
    assert summary['decision']==dict(semantic=ok(BASE),weighted=ok(METHODS[:-1]),screening=all(t['success'] for r in results for t in r['service'].values()))
    print('OK inputs, held projects, gradients, calibration, abstentions, paired losses, timestamps, costs, censoring and decisions')
if __name__=='__main__':main()
