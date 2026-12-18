"""E16. Post hoc accounting of frozen simulations. Counts use rational weights."""
import math
from prefix import *
from fractions import Fraction as Q
from collections import Counter
PAIRS=[('R.win',m) for m in METHODS if m!='R.win']+[
    ('R.'+k,'F.'+k) for k in SOURCE if k!='win']+[('F.win','F.lex'),('S.win','S.lex')]
FIELDS='known passed low high known_seconds'.split()
def check():
    lock=read(D/'lock.json');seal=read(D/'sealed.json');run=read(D/'run.json')
    assert lock['run_id']==run['run_id']==RUN and lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    for tab in [lock['scripts'],seal['files'],run['artifacts']]:
        for k,v in tab.items():assert sha(D/k)==v
    for k,h in {**lock['before'],**lock['after']}.items():assert sha(ROOT/k)==h
def outcomes(runs,starts,ev,cap):
    a=Counter();pmin=kmin=None
    for order,(paid,ctl,sw,partial,rows) in zip(starts,runs):
        a.update({'spent':paid,'dispatch':ctl,'switches':sw,'n':len(order)})
        if partial:a[partial[0]+'_cut']+=1
        for b,(first,prep,work,fee,done,t,i,j) in zip(order,rows):
            a.update({'prep':prep,'work':work,'judge':fee,'done':done,'unserved':int(first<0),
                      'wait':first if first>=0 else paid})
            if i<0:continue
            assert ev[b][i][1]=='passed'
            a.update({'pass':1,'pass_rank':done,'pass_hit':t})
            if j:pmin=min(pmin if pmin is not None else math.inf,(cap*NS-t)/j)
            if ev[b][i][2]==1:
                a.update({'known':1,'known_rank':done,'known_hit':t})
                if j:kmin=min(kmin if kmin is not None else math.inf,(cap*NS-t)/j)
    return {k:Q(v,len(starts)) for k,v in a.items()},pmin,kmin
def combine(items,cap):
    a=Counter()
    for z,_,_ in items:a.update(z)
    out={k:float(a[k]) for k in ('n','done','switches','unserved','validate_cut','prepare_cut','judge_cut','dispatch_cut','enqueue_cut')}
    for k in ('spent','prep','work','judge','dispatch'):out[k]=float(a[k]/NS)
    out['wait']=float(a['wait']/a['n']/NS)
    for tag,idx in [('pass',1),('known',2)]:
        n=a[tag]
        out[tag]=float(n)
        out[tag+'_rank']=float(a[tag+'_rank']/n) if n else None
        out[tag+'_seconds']=float(a[tag+'_hit']/n/NS) if n else None
        out[tag+'_capped']=float((a[tag+'_hit']/NS+(a['n']-n)*cap)/a['n'])
        vals=[z[idx] for z in items if z[idx] is not None]
        out[tag+'_slack']=min(vals)/NS if vals else None
    return out
def diff(x,y,n,ev,cap):
    # One latent truth per (source, defect, candidate), shared across every start.
    known=passed=benefit=0
    u=Counter()
    for sign,z in [(1,x),(-1,y)]:
        for b,(i,c,ns) in z.items():
            assert ev[b][i][1]=='passed'
            passed+=sign*c
            label=ev[b][i][2]
            if label==1:
                known+=sign*c
                benefit+=sign*(c*cap*NS-ns)
            elif label is None:u[b,i]+=sign*c
            else:assert label==0
    return tuple(Q(v,n) for v in [known,passed,known+sum(min(t,0) for t in u.values()),
                  known+sum(max(t,0) for t in u.values()),benefit])
def pairs(data,groups,ev,cap):
    terms={};full={}
    for p,drops in data.items():
        terms[p]={}
        for omit,methods in drops.items():
            starts=groups[p][omit]
            if omit=='all':
                full[p]={m:outcomes(r,starts,ev,cap) for m,r in methods.items()}
                count={m:compressed_drop(starts,r)[1] for m,r in methods.items()}
            else:count={m:r[1] for m,r in methods.items()}
            terms[p][omit]={x+'--'+y:diff(count[x],count[y],len(starts),ev,cap) for x,y in PAIRS}
    summary={p:{m:combine([d[m]],cap) for m in METHODS} for p,d in full.items()}
    summary['all']={m:combine([d[m] for d in full.values()],cap) for m in METHODS}
    def numbers(v,n):
        return [float(k) for k in v[:4]]+[float(v[4]/NS/n)]
    result={};checks={}
    for key in next(iter(terms.values()))['all']:
        by={p:d['all'][key] for p,d in terms.items()}
        total=[sum(z[col] for z in by.values()) for col in range(5)]
        row={'full':numbers(total,70),'strata':{},'bug':{},'project':{}}
        for p,init in by.items():
            rest=[a-b for a,b in zip(total,init)]
            row['project'][p]=numbers(rest,70-BLOCKS[p])
            row['strata'][p]=numbers(init,BLOCKS[p])
            for b,vals in terms[p].items():
                if b!='all':row['bug'][b]=numbers([a+v for a,v in zip(rest,vals[key])],69)
        def floor(arm):return [min(col) for col in zip(*row[arm].values())]
        mins=[row['full'],floor('bug'),floor('project')]
        ok=all(z[0]>0 and z[1]>=0 and z[2]>=0 and z[4]>=0 for z in mins)
        checks[key]=dict(passed=ok,full=mins[0],bug_min=mins[1],project_min=mins[2])
        result[key]=row
    return summary,result,checks
def report():
    check()
    plan=read(D/'plans.json')
    cells={};totals={};details={}
    for g in G:
        ev=read(ROOT/'e1'/(g+'_events.json'))
        for c in CAPS:
            key=g+'_'+str(c)
            data=unpack(read(D/(key+'.json')))
            totals[key],details[key],cells[key]=pairs(data,plan['starts'],ev,c)
            print(key,'R.win minus F.win',cells[key]['R.win--F.win'],flush=True)
    retained={k:all(t[k]['passed'] for t in cells.values()) for k in next(iter(cells.values()))}
    save('summary',totals)
    save('pairs',pack(dict(fields=FIELDS,cells=details)))
    save('gate',dict(cells=cells,retained=retained,fields=FIELDS,
         keep=all(retained['R.win--'+m] for m in METHODS if m!='R.win')))
if __name__=='__main__':report()
