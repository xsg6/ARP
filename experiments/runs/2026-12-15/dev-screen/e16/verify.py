"""Read-only E16 verifier. Reconstruct the dispatch stream independently by round or block."""
import hashlib,json,lzma,base64
from pathlib import Path
from fractions import Fraction as Q
from collections import Counter
if not __debug__:raise RuntimeError('enable assertions')
D=Path(__file__).resolve().parent
H=D.parent
NS=10**9
SRC=dict(win='now_win',lex='fixed20',light='light',gen='generation',cheap='cheap')
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def unpack(p):
    z=read(p)
    data=lzma.decompress(base64.b64decode(z['data']))
    assert hashlib.sha256(data).hexdigest()==z['digest']
    return json.loads(data)
def eq(x,y):
    if x is None or y is None:assert x==y
    else:assert abs(x-y)<1e-8,(x,y)
def times(order,mode,db,seq,fees,budget):
    batch=sorted(order,key=lambda b:db[b]['n']) if mode=='S' else order
    N={b:max(1,len(seq[b])) for b in batch}
    if mode=='R':slots=((b,j) for j in range(max(N.values())) for b in batch if j<N[b])
    else:slots=((b,j) for b in batch for j in range(N[b]))
    rows={b:[-1,0,0,0,0,-1,-1,0] for b in order}
    left=budget-fees['init'+mode];prev=None;changes=0;end=None
    for b,j in slots:
        if not left:break
        switch=prev is not None and prev!=b
        need=fees['pop']+fees['switch' if switch else 'same']
        if need>=left:left=0;end=['dispatch',b];break
        left-=need;prev=b;changes+=switch
        r=rows[b]
        if j==0:
            r[0]=budget-left
            prep=seq[b].prep
            r[1]=min(prep,left);left-=r[1]
            if prep>r[1]:end=['prepare',b];break
        if not left or not seq[b]:continue
        i,dt,ok,judge=seq[b][j]
        r[2]+=min(left,dt)
        if left<dt:end=['validate',b,i,left];left=0;break
        left-=dt;r[4]+=1
        if ok:r[5:]=[budget-left,i,changes]
        r[3]+=min(judge,left)
        if left<judge:left=0;end=['judge',b];break
        left-=judge
        if j+1<N[b] and left:
            if left<fees['put'+mode]:left=0;end=['enqueue',b];break
            left-=fees['put'+mode]
    paid=budget-left
    ctrl=paid-sum(a[1]+a[2]+a[3] for a in rows.values())
    return [paid,ctrl,changes,end,list(rows.values())]
class Slots(list):pass
def runs_for(g,plan,ev):
    t=read(H/'e15'/(g+'_plans.json'));assert list(t)==list(plan)
    sources={d:read(H/d/(g+'_600.json')) for d in ('e13','e14','e15')}
    orders={}
    for k,src in SRC.items():
        base=sources[{'win':'e15','cheap':'e15','lex':'e13','gen':'e14','light':'e14'}[k]][src]
        orders[k]={}
        for b,x in plan.items():
            a=t[b]['arms'][src]
            assert x[k]['ids']==a['full'][:20]==a['order']
            assert x[k]['prep']==round(a['prep']*NS) and x['n']==len(ev[b])
            steps=Slots();steps.prep=x[k]['prep']
            for j,i in enumerate(x[k]['ids']):
                dt,kind,_=ev[b][i];fee=base[b]['completed'][j][2]
                assert base[b]['completed'][j][0]==i
                steps.append((i,round(dt*NS),kind=='passed',fee))
                if kind=='passed':break
            assert len(steps)==len(base[b]['completed'])
            orders[k][b]=steps
    return orders
def compute(start_series,runs,ev,cap):
    out=Counter();slack={'pass':[],'known':[]};hits={}
    for names,(cost,control,sw,stop,rows) in zip(start_series,runs):
        out['spent']+=cost;out['dispatch']+=control;out['switches']+=sw
        if stop:out[stop[0]+'_cut']+=1
        for b,(wait,prep,raw,fee,num,t,i,before) in zip(names,rows):
            out['n']+=1;out['prep']+=prep;out['work']+=raw;out['judge']+=fee
            out['done']+=num;out['unserved']+=wait<0;out['wait']+=cap if wait<0 else wait
            if t<0:continue
            assert ev[b][i][1]=='passed'
            h=hits.setdefault(b,[i,0,0]);assert h[0]==i
            h[1]+=1;h[2]+=t
            for k in ['pass','known']:
                if k=='known' and ev[b][i][2]!=1:continue
                out[k]+=1;out[k+'_rank']+=num;out[k+'_time']+=t
                if before:slack[k].append((cap-t)/NS/before)
    return hits,{k:Q(v,len(runs)) for k,v in out.items()},slack
def validate_summary(rows,s,cap):
    a=Counter()
    for r,_ in rows:a.update(r)
    for k in ('n','done','switches','unserved','validate_cut','prepare_cut','judge_cut','dispatch_cut','enqueue_cut'):
        eq(s[k],a[k])
    for k in ('spent','dispatch','prep','work','judge'):eq(s[k],a[k]/NS)
    eq(s['wait'],a['wait']/NS/a['n'])
    for k in ['pass','known']:
        h=a[k];eq(s[k],h)
        eq(s[k+'_rank'],a[k+'_rank']/h if h else None)
        eq(s[k+'_seconds'],a[k+'_time']/h/NS if h else None)
        eq(s[k+'_capped'],(a[k+'_time']+(a['n']-h)*cap)/a['n']/NS)
        eq(s[k+'_slack'],min((v for _,w in rows for v in w[k]),default=None))
def profile(hit,ev,n,cap):
    a=Counter();unknown={}
    for b,(i,num,sec) in hit.items():
        a['pass']+=num
        if ev[b][i][2]==1:
            a['known']+=num;a['credit']+=cap*num-sec
        elif ev[b][i][2] is None:unknown[b,i]=num
    return a,unknown,n
def diff(a,b):
    u,x,n=a;v,y,m=b;assert n==m
    known=u['known']-v['known']
    # Min and max each shared label's whole coefficient, never assigning different starts separately.
    common=sum(min(x.get(k,0),y.get(k,0)) for k in set(x)|set(y))
    return [Q(z,n) for z in (known,u['pass']-v['pass'],known-sum(y.values())+common,
                                known+sum(x.values())-common,u['credit']-v['credit'])]
def check_pair(z,expected,n):
    assert len(z)==5
    for i,x in enumerate(expected):eq(z[i],x if i!=4 else x/NS/n)
    return expected[0]>0 and min(expected[1],expected[2],expected[4])>=0
def main():
    seal=read(D/'sealed.json');run=read(D/'run.json');lock=read(D/'lock.json')
    assert lock['run_id']==run['run_id']=='run_20261218_c9ae1a2b'
    assert sha(D/'PLAN.md')=='cc2f189e69616ab83bceb65ff0107741a57ceef17cb13592e1aee03e5dfab193'
    assert lock['start']<=seal['sealed']<=run['evaluated']<=run['finished']
    assert run['nice']>=10 and run['gpu']==False
    for group in [lock['scripts'],seal['files'],run['artifacts']]:
        for p,h in group.items():assert sha(D/p)==h
    for p,h in {**lock['before'],**lock['after']}.items():assert sha(H/p)==h
    plan=read(D/'plans.json');meter=read(D/'meter.json')
    for item in meter.values():
        for k,v in item['ns'].items():
            timespan=item['elapsed'][k] if not k.startswith('put') else item['elapsed']['next'+k[-1]]-item['elapsed']['pop']
            assert v==max(1,round(timespan/item['reps']))
    sums=read(D/'summary.json');comparisons=unpack(D/'pairs.json')['cells'];gate=read(D/'gate.json')
    methods={i+'.'+k for i in 'RFS' for k in SRC}
    assert methods==set(plan['arms'])
    checks={};nr=nd=nc=0
    for g,db in plan['sources'].items():
        ev=read(H/'e1'/(g+'_events.json'));seq=runs_for(g,db,ev)
        for c in [180,600]:
            k=g+'_'+str(c);cap=c*NS;raw=unpack(D/(k+'.json'));stats=sums[k]
            prof={};total={m:[] for m in methods}
            for p,variants in raw.items():
                prof[p]={};names=[b for b in db if b.split('-')[0]==p]
                assert set(variants)==set(names)|{'all'}
                for drop,v in variants.items():
                    bugs=[b for b in names if b!=drop];n=len(bugs)
                    starts=[bugs[i:]+bugs[:i] for i in range(n)]
                    assert starts==plan['starts'][p][drop] and set(v)==methods
                    costs=meter[str(n)]['ns'];prof[p][drop]={}
                    for m in methods:
                        rr=[times(order,m[0],db,seq[m[2:]],costs,cap) for order in starts]
                        if drop=='all':
                            assert rr==v[m]
                            hits,ctr,slack=compute(starts,rr,ev,cap)
                            validate_summary([(ctr,slack)],stats[p][m],cap)
                            total[m].append((ctr,slack));nr+=n
                        else:
                            h=hashlib.sha256(json.dumps(rr,separators=(',',':')).encode()).hexdigest()
                            assert h==v[m][0]
                            hits={}
                            for order,z in zip(starts,rr):
                                for bug,t in zip(order,z[-1]):
                                    if t[6]<0:continue
                                    rec=hits.setdefault(bug,[t[6],0,0])
                                    assert rec[0]==t[6]
                                    rec[1]+=1;rec[2]+=t[5]
                            assert hits==v[m][1];nd+=n
                        prof[p][drop][m]=profile(hits,ev,n,cap)
            for m in methods:validate_summary(total[m],stats['all'][m],cap)
            assert len(comparisons[k])==20
            for key,table in comparisons[k].items():
                x,y=key.split('--')
                entries={p:diff(a['all'][x],a['all'][y]) for p,a in prof.items()}
                row=list(map(sum,zip(*entries.values())))
                passed=check_pair(table['full'],row,70)
                for p,family in prof.items():
                    orig=entries[p];size=len(family)-1
                    check_pair(table['strata'][p],orig,size)
                    rest=[s-t for s,t in zip(row,orig)]
                    passed &= check_pair(table['project'][p],rest,70-size)
                    for d,group in family.items():
                        if d=='all':continue
                        delta=diff(group[x],group[y])
                        passed &= check_pair(table['bug'][d],[t+z for t,z in zip(rest,delta)],69)
                cell=gate['cells'][k][key]
                assert cell['full']==table['full'] and cell['passed']==passed
                for group in ('bug','project'):assert list(map(min,zip(*table[group].values())))==cell[group+'_min']
                checks[key]=checks.get(key,True) and passed;nc+=1
            print(k,'OK',flush=True)
    assert gate['retained']==checks and gate['keep']==all(checks['R.win--'+m] for m in methods if m!='R.win')
    assert (nr,nd,nc)==(4200,71280,80)
    print('verified original rotations, rebuilt rotations, contrasts',nr,nd,nc)
if __name__=='__main__':main()
