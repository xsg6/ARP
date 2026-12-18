"""Independent reconstruction of aliases, signed influences, decisions and residual widths."""
from audit import *
import random,collections,statistics
def close(x,y):assert abs(x-y)<1e-9,(x,y)
def check_hash(d,paths):
    for k,h in paths.items():assert sha(d/k)==h,k
def reconstruct(seal):
    ev=[read(ROOT/('e1/'+g+'_events.json')) for g in G]
    z={}
    for j,g in enumerate(G):
        f=read(ROOT/('e1/'+g+'_frozen.json'))
        for b,row in ev[j].items():
            for i,(dt,state,y) in enumerate(row):
                if state=='passed' and y is None:
                    p=f[b]['light']['score'][i]
                    z[b+'|'+g+'|'+str(i)]={'light':p,**{k:f[b][k]['score'][i]/p-.5 for k in HEADS}}
    assert len(z)==85
    aliases={};positive={};hits={};U={}
    for m in ARMS:
        r=read(ROOT/('e18/'+m+'.json'))
        assert len(r)==70 and set(r)==set(ev[0])==set(ev[1])
        q={};ok=[];u=set()
        for b,v in sorted(r.items()):
            if not v['hit']:continue
            j,i,rank,at,y=v['hit']
            x=b+'|'+G[j]+'|'+str(i)
            assert ev[j][b][i][1:]==['passed',y] and ((y is None)==(x in z))
            q[b]=x
            if y==1:ok.append(x)
            if y is None:u.add(x)
        hits[m]=q;positive[m]=ok;U[m]=u
        match=next((k for k in aliases if hits[k]==q),m)
        aliases.setdefault(match,[]).append(m)
    data=read(D/'identities.json')
    assert data['scores']==z and data['bugs']==sorted(ev[0]) and list(data['vectors'])==list(aliases)
    for k,v in data['vectors'].items():
        assert v['first']==hits[k] and v['aliases']==aliases[k] and v['known']==positive[k] and set(v['missing'])==U[k]
    v=read(D/'comparisons.json');links={}
    for i,j in combinations(aliases,2):
        name=i+' vs '+j;a=v[name];links[name]=U[i]^U[j]
        assert a['known']==len(positive[i])-len(positive[j])
        assert set(a['left'])==U[i]-U[j] and set(a['right'])==U[j]-U[i]
        assert a['upper']==a['known']+len(U[i]-U[j]) and a['lower']==a['known']-len(U[j]-U[i])
    assert list(v)==list(links)
    pr=read(D/'priority.json')
    for c,d in pr['focus'].items():
        l='light_'+c;r='q_only_'+c
        assert set(d['review'])==U[l]^U[r] and set(d['left'])==U[l]-U[r] and set(d['right'])==U[r]-U[l]
        assert d['upper']==len(positive[l])-len(positive[r])+len(d['left'])
        assert d['lower']==len(positive[l])-len(positive[r])-len(d['right'])
    return z,aliases,U,links,pr
def stats(test,selected):
    a=[len(v.difference(selected)) for v in test.values()]
    return max(a,default=0),sum(a)/max(1,len(a)),a
def checkplan(tag,plan,e,U,z,links,pr):
    train=plan['train'];seen=sorted(set().union(*(U[m] for m in train)),
        key=lambda x:hashlib.sha256(x.encode()).digest())
    assert seen==plan['available']
    pairs=[U[m]^U[k] for m,k in combinations(train,2)]
    test={k:v for k,v in links.items() if tag=='all' or tag in k.split(' vs ')}
    assert e['test']==list(test) and set(e['unseen'])==set().union(*test.values())-set(seen)
    for m in RULES:
        out=plan['policies'][m]['order']
        todo=seen[:];res=[set(v) for v in pairs]
        for i,x in enumerate(out):
            def value(w):
                if m=='impact':return sum(w in t for t in pairs)
                if m=='frequency':return sum(w in U[k] for k in train)
                if m=='semantic':return z[w]['multi']
                if m=='light':return z[w]['light']
                return -sum(len(t-{w})**2 for t in res),z[w][m[2:]] if m!='balance' else 0
            assert x==max(todo,key=value);todo.remove(x)
            updated=[t-{x} for t in res]
            if m=='balance' and tag=='all':
                r=pr['all_balance'][i]
                assert r['id']==x and r['rank']==i+1 and r['affected']==[k for k,v in links.items() if x in v]
                assert r['squared_drop']==sum(len(t)**2 for t in res)-sum(len(t)**2 for t in updated)
                assert r['prior_max']==max(map(len,res),default=0) and r['remaining_max']==max(map(len,updated),default=0)
            res=updated
        assert not todo
        for k in BUDGETS:
            row=e['policies'][m][str(k)]
            worst,avg,widths=stats(test,set(out[:k]))
            assert row['n']==min(len(seen),k) and row['widths']==widths and row['worst']==worst
            close(row['avg'],avg)
    rng=random.Random(plan['seed'])
    samples={k:[] for k in BUDGETS};tot=dict.fromkeys(BUDGETS,0.)
    for _ in range(REPS):
        pick=list(seen);rng.shuffle(pick)
        for k in BUDGETS:
            worst,avg,_=stats(test,set(pick[:k]));samples[k].append(worst);tot[k]+=avg
    for k,v in samples.items():
        r=e['policies']['random'][str(k)]
        assert r['histogram']=={str(x):n for x,n in collections.Counter(v).items()}
        close(r['worst'],statistics.mean(v));close(r['se'],statistics.stdev(v)/math.sqrt(REPS));close(r['avg'],tot[k]/REPS)
def main():
    seal=read(D/'sealed.json');run=read(D/'run.json');s=read(D/'summary.json')
    assert seal['run_id']==run['run_id']==s['run_id']==RUN and seal['locked']<=run['frozen']<=s['finished']
    for d,items in [(D,seal['files']),(ROOT,seal['sources']),(D,run['artifacts']),(D,s['files'])]:check_hash(d,items)
    z,aliases,U,links,pr=reconstruct(seal);plans=read(D/'selections.json');ev=read(D/'evaluation.json')
    assert len(aliases)==s['vectors'] and len(links)==s['pairs'] and s['through']==len(z)
    assert list(plans)==list(ev)==['all']+list(aliases)
    for i,(tag,p) in enumerate(plans.items()):
        assert p['seed']==20261218+i and p['train']==[m for m in aliases if m!=tag]
        checkplan(tag,p,ev[tag],U,z,links,pr)
    pool=plans['all']['available']
    assert set(pr['not_first'])==set(z)-set(pool) and len(pool)==s['available']
    assert len(set().union(*links.values()))==s['influential']
    a=s['exact'];k=min(5,len(pool))
    assert a['count']==math.comb(len(pool),k)
    if a['count']<=1000000:
        masks=[sum(1<<i for i,x in enumerate(pool) if x in row) for row in links.values()]
        freq=collections.Counter()
        for picks in combinations(range(len(pool)),k):
            rem=~sum(1<<i for i in picks)
            freq[max(((v&rem).bit_count() for v in masks),default=0)]+=1
        assert a['exact'] and a['lower']==a['upper']==min(freq)==stats(links,set(a['witness']))[0]
        assert {str(i):v for i,v in freq.items()}==a['histogram']
    else:assert not a['exact'] and a['lower']<=a['upper']
    for m in RULES+('random',):
        for k in map(str,BUDGETS):
            v=s['metrics'][m][k]
            for stat in ['worst','avg']:
                close(v[stat],ev['all']['policies'][m][k][stat])
                close(v['held_'+stat],statistics.mean(ev[h]['policies'][m][k][stat] for h in aliases))
    def test(x,refs):
        z={m:r['5'] for m,r in s['metrics'].items()}
        return z[x]['worst']<min(z[m]['worst'] for m in refs) and z[x]['held_worst']<=min(z[m]['held_worst'] for m in refs)
    assert s['decision']==dict(balance=test('balance',['impact','frequency','light','semantic','random']),
      semantic=test('b_multi',['balance','b_light','b_single','b_mean']))
    print('OK identities, aliases, contrasts, held-out selection, tie order, uniform permutations, exact reference, lists and decisions')
if __name__=='__main__':main()
