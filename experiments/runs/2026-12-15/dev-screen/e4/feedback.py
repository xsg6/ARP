"""E4. Conditional tail filtering after an observed compilation failure."""
from pathlib import Path
from datetime import datetime,timezone
from statistics import mean
from time import perf_counter_ns as tic
import math, hashlib, json, os, platform, sys
D=Path(__file__).resolve().parent
G=('qwen','deepseek')
P=('Codec','Csv','Gson','JacksonCore')
M=('feedback','multi')
ARMS=('light','cheap')+M
B=(180,600)
REG='1a86d9ddf9263d922c53fc0d4baffa9b5e90e44ccf97ea7cbba0eb471ea2e52f'
INPUT={
  "e1/qwen_frozen.json": "36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb",
  "e1/qwen_events.json": "a26a563f2a4bee340844f20f8490fdad302782d0fb912bacd41c7e7d264e3c87",
  "d10/qwen_scores.json": "58db116e29a34a4854a6d8408cc107a8e2021ec6e764bb315e03ff0a4db0ad88",
  "e1/stop.py": "f048eb037ac9b2d069921200d6f19a9b34c2981551e6f44a51cc7120b3744dab",
  "e1/deepseek_frozen.json": "fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a",
  "e1/deepseek_events.json": "5fa030d1423c8cdb5ff1fbce383e189522690915b3f592b1ae1063deed8e1a94",
  "d10/deepseek_scores.json": "66d604909a23256423661464309c956198d4e5e596e4ece870fb9bfa97c5d760",
  "e2/deepseek_plans.json": "739c7a2c8a45d17d081e454025983143a788594c8940ec23e588828b8824ca46",
  "e2/qwen_plans.json": "3e0bb7036a5c445ad36e59668807dda4d3e6147696f5b8b34533a4fde0b78bf6",
  "e2/risk.py": "7fcf36e93450a044418219499e2d5666d6806362c0af1b33a8062be05b6c1433"
}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_bytes())
def save(k,o):
    with (D/(k+'.json')).open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(o,separators=(',',':'),allow_nan=False)+'\n')
def project(b):return b.split('-')[0]

sys.path.insert(0,str(D.parent/'e2'))
from risk import features, fit, predict, classify, load_scores, outcomes, project
sys.path.insert(0,str(D.parent/'e1'))
from stop import compare

def tail(raw,m):
    assert m in M
    order=raw['light']['order']
    if len(order)<2:return []
    values=features(raw,'cheap' if m=='feedback' else 'multi')
    first=values[order[0]]
    return [tuple(values[j])+tuple(abs(x-y) for x,y in zip(values[j],first)) for j in order[1:]]

def subset(data,compiled,projects):
    # Supplied flags are only those from this fold's training projects.
    assert set(map(project,compiled))==set(projects)
    raw={};y={}
    for b,labels in compiled.items():
        order=data[b]['light']['order']
        assert len(labels)==len(order)
        if len(order)>1 and not labels[order[0]]:
            raw[b]=data[b]
            y[b]=[labels[j] for j in order[1:]]
    return raw,y

def train(raw,y,m):
    assert set(map(project,raw))==set(map(project,y)) and len(set(map(project,raw)))==3
    examples={b:list(zip(tail(r,m),y[b])) for b,r in raw.items()}
    models={}
    for hold in sorted(set(map(project,raw))):
        fit2=fit([z for b,v in examples.items() if project(b)!=hold for z in v])
        good=[predict(fit2,x) for b,v in examples.items() if project(b)==hold for x,t in v if t]
        models[hold]=dict(model=fit2,success=len(good),minimum=min(good,default=1.))
    limit=min((v['minimum'] for v in models.values() if v['success']),default=0.)
    return dict(inner=models,cut=limit,outer=fit([z for v in examples.values() for z in v]))

def branch(r,m,model):
    order=r['light']['order']
    if len(order)<2:return dict(p=[],keep=[],ns=0,prep=0.)
    t=tic()
    p=[predict(model['outer'],v) for v in tail(r,m)]
    keep=[j for j,q in zip(order[1:],p) if q>=model['cut']]
    ns=tic()-t
    assert len(p)+1==len(order)
    fee=r['light_cost']['prep']+(r['multi']['prep'] if m=='multi' else 0)
    return dict(p=p,keep=keep,ns=ns,prep=fee)

def precommit(g,data):
    ev=outcomes(g)
    assert ev.keys()==data.keys() and sum(map(len,ev.values()))=={'qwen':1509,'deepseek':1264}[g]
    prior=read(D.parent/'e2'/(g+'_plans.json'))
    fs={}
    for held in P:
        projects=set(P)-{held}
        compiled={b:[int(z[1]!='compile_failed') for z in row] for b,row in ev.items() if project(b) in projects}
        raw,y=subset(data,compiled,projects)
        fitted={}
        for m in M:
            t=tic()
            f=train(raw,y,m)
            fitted[m]=dict(**f,fit_ns=tic()-t)
        choices={}
        for b,r in data.items():
            if project(b)!=held:continue
            base=prior[held]['choices'][b]['cheap']
            order=r['light']['order']
            opts={m:branch(r,m,fitted[m]) for m in M}
            opts['light']=dict(keep=order,prep=r['light']['prep'],ns=0)
            opts['cheap']=dict(keep=base['keep'],prep=base['prep'],ns=base['extra_ns'])
            choices[b]=opts
        fs[held]=dict(fits=fitted,choices=choices,training_count=sum(map(len,y.values())))
    save(g+'_plans',fs)

def trigger(completed_status):
    return completed_status=='compile_failed'

def simulate(opts,m,ev,cap):
    adaptive=m in M
    base=opts['light'] if adaptive else opts[m]
    seq=base['keep']
    start_fee=base['prep']+base['ns']*1.e-9
    spent=min(cap,start_fee)
    head_time=tail_time=gate_ns=after=0
    done=known=passed=0
    first=cap
    fired=False
    removed=[]
    while spent<cap and done<len(seq):
        idx=seq[done]
        dt=ev[idx][0]
        complete=spent+dt<=cap
        actual=dt if complete else cap-spent
        if done:tail_time+=actual
        else:head_time=actual
        spent=spent+dt if complete else cap
        if not complete:break
        done+=1
        state=ev[idx][1]
        if adaptive and done==1 and len(seq)>1 and spent<cap:
            start=tic()
            fired=trigger(state)
            gate_ns=tic()-start
            spent=min(cap,spent+gate_ns*1.e-9)
            if fired:
                branch_plan=opts[m]
                fee=branch_plan['prep']+branch_plan['ns']*1.e-9
                after=min(cap-spent,fee)
                spent=min(cap,spent+fee)
                if spent<cap:
                    removed=[j for j in seq[1:] if j not in branch_plan['keep']]
                    seq=[idx]+branch_plan['keep']
        # Only the evaluator records success. The sequence never depends on it.
        if not passed and state=='passed':passed=done
        if not known and ev[idx][2]==1:
            assert state=='passed' and not (done==1 and fired)
            known=done
            first=(start_fee+dt if done==1 else spent)
    return dict(done=done,known=known,plausible=passed,spent=spent,capped=first,
                fired=fired,gate_ns=gate_ns,initial=min(start_fee,cap),after=after,
                head=head_time,tail=tail_time,removed=removed)

def evaluate(g):
    fs=read(D/(g+'_plans.json'))
    opts={b:d for f in fs.values() for b,d in f['choices'].items()}
    ev=outcomes(g)
    assert opts.keys()==ev.keys()
    labels={}
    for b,t in opts.items():
        order=t['light']['keep']
        if len(order)>1 and ev[b][order[0]][1]=='compile_failed':
            labels[b]=[int(ev[b][j][1]!='compile_failed') for j in order[1:]]
    assert (len(labels),sum(map(len,labels.values())))=={'qwen':(41,931),'deepseek':(45,894)}[g]
    stats={}
    for m in M:
        stats[m]={pr:classify({b:opts[b][m]['p'] for b in labels if pr=='all' or project(b)==pr},labels)
                  for pr in ('all',)+P}
    all_removed={}
    for m in M:
        skipped=[(b,j) for b in labels for j in opts[b]['light']['keep'][1:]
                 if j not in opts[b][m]['keep']]
        all_removed[m]=dict(count=len(skipped),
             compiled=[[b,j] for b,j in skipped if ev[b][j][1]!='compile_failed'],
             passed=[[b,j] for b,j in skipped if ev[b][j][1]=='passed'],
             known=[[b,j] for b,j in skipped if ev[b][j][2]==1])
    tables={};results={};pairs={}
    for cap in B:
        table=tables[cap]={}
        report=results[cap]={}
        for m in ARMS:
            trials=table[m]={b:simulate(t,m,ev[b],cap) for b,t in opts.items()}
            r=report[m]={k:sum(v[k] for v in trials.values()) for k in
                 ('done','spent','capped','fired','gate_ns','initial','after','head','tail')}
            r['trigger_pools']=[b for b,v in trials.items() if v['fired']]
            r['trigger_items']=sum(len(ev[b]) for b in r['trigger_pools'])
            r['projects']={pr:math.fsum(v['spent'] for b,v in trials.items() if project(b)==pr) for pr in P}
            for k in ('known','plausible'):r[k]=sorted(b for b,v in trials.items() if v[k])
            dropped={b:(sorted(set(t['light']['keep'])-set(t['cheap']['keep'])) if m=='cheap'
                        else trials[b]['removed']) for b,t in opts.items()}
            r['removed']={k:[[b,i] for b,ids in dropped.items() for i in ids if predicate(*ev[b][i])]
                for k,predicate in (('failed',lambda t,s,z:s=='compile_failed'),('compiled',lambda t,s,z:s!='compile_failed'),
                                    ('passed',lambda t,s,z:s=='passed'),('known',lambda t,s,z:z==1))}
        pairs[cap]={m:compare(table['multi'],table[m]) for m in ARMS[:-1]}
    main=stats['multi']['all'];control=stats['feedback']['all']
    advance=(not all_removed['multi']['known'] and main['auc']>control['auc'] and main['brier']<=control['brier']
             and all(p['advance'] for v in pairs.values() for p in v.values())
             and all(not r['multi']['removed']['known'] for r in results.values()))
    save(g+'_replay',tables)
    return dict(classification=stats,all_removed=all_removed,results=results,paired=pairs,advance=advance)

def sanity():
    cost=dict(keep=[0,1,2],ns=0,prep=1.)
    s=dict(keep=[2],ns=0,prep=2.)
    plans=dict(light=cost,feedback=s,multi=s)
    events=[[2.,'compile_failed',0],[4.,'tests_failed',0],[1.,'passed',1]]
    assert simulate(plans,'light',events,9)['known']==3
    a=simulate(plans,'multi',events,10)
    assert a['known']==2 and a['fired'] and a['removed']==[1]
    assert abs(a['spent']-6.-a['gate_ns']*1.e-9)<1.e-8
    for cap in (1.,2.,3.):
        b=simulate(plans,'multi',events,cap)
        assert not b['fired'] and b['spent']==cap and not b['after']
    assert simulate(plans,'multi',events,4)['done']==1
    assert not simulate(plans,'multi',[[2.,'tests_failed',0]]+events[1:],15)['fired']
    a=simulate(plans,'feedback',[[2.,'passed',1]]+events[1:],15)
    assert not a['fired'] and a['capped']==3. and a['done']==3
    assert not simulate(dict(light=dict(keep=[],prep=0.,ns=0)),'multi',[],10)['done']
    print('M0 OK',stamp())
def run():
    assert not list(D.glob('*.json')) and os.nice(0)>=10 and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert sha(D/'PLAN.md')==REG
    for path,h in INPUT.items():assert sha(D.parent/path)==h
    meta=dict(run_id='run_20261217_de53f729',started=stamp(),phase='development',nice=os.nice(0),gpu=False,
              python=platform.python_version(),budgets=B,plan=REG,script=sha(Path(__file__)))
    raw={g:load_scores(g) for g in G}
    assert raw['qwen'].keys()==raw['deepseek'].keys()
    save('lock',dict(locked=stamp(),inputs=INPUT,plan=REG,script=meta['script']))
    for g in G:precommit(g,raw[g])
    save('sealed',dict(sealed=stamp(),plans={g:sha(D/(g+'_plans.json')) for g in G}))
    print('M1 OK',stamp())
    meta['evaluation']=stamp()
    summary={g:evaluate(g) for g in G}
    save('summary',summary)
    meta.update(decision='advance' if all(v['advance'] for v in summary.values()) else 'stop',
                finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))})
    save('run',meta)
    print('M2 OK',meta['decision'],stamp())
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in (['sanity'],['run'])
    if sys.argv[1]=='sanity':sanity()
    else:run()
