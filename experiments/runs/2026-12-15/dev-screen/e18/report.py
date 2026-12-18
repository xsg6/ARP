"""Pre-specified E18 contrasts. Counts and additive time in seconds."""
from merge import *
def known(h):return int(bool(h and h[-1]==1))
def metric(v,cap):
    h=v['hit'];z=known(h)
    return [z,int(bool(h)),v['spent']/NS,h[3]/NS if h else cap,h[3]/NS if z else cap]
KEYS=['known','passed','spent','first_pass','first_known']
def summary(db,cap,plans,m):
    rows=list(db.values());mt={k:sum(v) for k,v in zip(KEYS,zip(*(metric(r,cap) for r in rows)))}
    return dict(n=len(rows),**mt,unknown=sum(bool(r['hit'] and r['hit'][-1] is None) for r in rows),
        complete=sum(len(r['done_ns']) for r in rows),cut=sum(r['cut'] is not None for r in rows),
        switches=sum(r['switch'] for r in rows),starts=[sum(r['starts'][s] for r in rows) for s in (0,1)],
        first_by_source=[sum(bool(r['hit'] and r['hit'][0]==s) for r in rows) for s in (0,1)],
        prep=sum(sum(plans[b]['arms'][m]['pay']) for b in db)/NS,
        planning=sum(plans[b]['arms'][m]['plan'] for b in db)/NS,
        checks=sum(r['check'] for r in rows)/NS)
def compare(a,b,cap):
    delta={}
    for k,r in a.items():
        v=b[k];lo,hi=bounds(r['hit'],v['hit'])
        delta[k]=[x-y for x,y in zip(metric(r,cap),metric(v,cap))]+[lo,hi]
    stats={}
    for j,key in enumerate(KEYS+['lower','upper']):
        d={k:v[j] for k,v in delta.items()}
        tot=sum(d.values());groups={p:sum(x for k,x in d.items() if project(k)==p) for p in BLOCKS}
        stats[key]=dict(delta=tot,drop_bug=[tot-max(d.values()),tot-min(d.values())],
            project=groups,drop_project={p:tot-x for p,x in groups.items()})
    for j,key in enumerate(KEYS[:2]):
        stats[key].update(gain=[k for k,v in delta.items() if v[j]>0],loss=[k for k,v in delta.items() if v[j]<0])
    known_diff=stats['known']
    floor=min(known_diff['drop_bug'][0],min(known_diff['drop_project'].values()))
    ok=known_diff['delta']>0 and stats['passed']['delta']>=0 and stats['lower']['delta']>=0 and floor>=0
    return dict(metrics=stats,ok=ok,strict_delete=floor>0),delta
def main():
    plans=read(D/'plans.json');out={}
    for cap in CAPS:
        src={m:read(D/(m+'_'+str(cap)+'.json')) for m in M}
        arms={};pairs={};raw={}
        for m,r in src.items():
            arms[m]=dict(all=summary(r,cap,plans,m),
                projects={p:summary({k:v for k,v in r.items() if project(k)==p},cap,plans,m) for p in BLOCKS})
        for m in ['light','multi']:
            pairs[m]={};raw[m]={}
            for k in M:
                if k!=m:pairs[m][k],raw[m][k]=compare(src[m],src[k],cap)
        save('paired_'+str(cap),dict(keys=KEYS+['lower','upper'],values=raw))
        out[cap]=dict(arms=arms,pairs=pairs)
    def wins(a,refs):return all(v['pairs'][a][k]['ok'] for k in refs for v in out.values())
    decision=dict(complement=wins('light',BASE[:2]),semantic=wins('multi',BASE),weighted=wins('multi',M[:-1]))
    save('summary',dict(run_sha=sha(D/'run.json'),results=out,decision=decision))
    print(stamp(),decision)
if __name__=='__main__':main()
