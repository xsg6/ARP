"""Post hoc D9 attribution. Reads only locked D9 orders and anonymized outcomes."""
import json,sys,math
from pathlib import Path
D=Path(__file__).resolve().parent
def read(f):return json.loads((D/f).read_bytes())
def diag(g):
    records=read(g+'.json')['records']
    orders=read(g+'_orders.json')
    out=dict(known={},extra_count=0,extra_below_both=0,slower_vs_quality=0,
             same_set_light_cost=0,same_set_gate_multi=0,missing_from_light_prefix=0,
             common_before_light=0,extra_seconds=0,missing_seconds=0)
    for b,row in records.items():
        arms=row['arms']
        if not arms['light'][0]:continue
        seq={m:s[:arms[m][0]] for m,s in orders[b]['order'].items()}
        first={s[-1] for s in seq.values()}
        assert len(first)==1
        known=first.pop()
        light=set(seq['light'])
        cost=set(seq['light_cost'])
        multi=set(seq['gate_multi'])
        d9=set(seq['d9'])
        e=sorted(d9-light)
        r=sorted(light-d9)
        ranks=[[orders[b]['order'][m].index(c)+1 for m in ['light','gate_multi']] for c in e]
        extra=math.fsum(row['events'][c][0] for c in e)
        missing=math.fsum(row['events'][c][0] for c in r)
        assert abs(extra-missing-(arms['d9'][6]-arms['light'][6]))<1e-7
        out['known'][b]=dict(prefixes=seq,first_id=known,inserted=e,dropped=r,
            inserted_quality_ranks=ranks,inserted_s=extra,dropped_s=missing)
        out['extra_count']+=len(e)
        out['extra_below_both']+=sum(a>len(light) and z>len(multi) for a,z in ranks)
        out['slower_vs_quality']+=int(extra>missing)
        out['same_set_light_cost']+=int(cost==d9)
        out['same_set_gate_multi']+=int(light==multi)
        out['common_before_light']+=len((multi&light)-{known})
        out['missing_from_light_prefix']+=len(r)
        out['extra_seconds']+=extra
        out['missing_seconds']+=missing
    return out
if __name__=='__main__':
    assert not sys.flags.optimize
    out={n:diag(n) for n in ['qwen','deepseek']}
    if sys.argv[1:]==['write']:
        with (D/'diagnostic.json').open('x',encoding='utf-8',newline='\n') as f:
            json.dump(out,f,indent=2)
            f.write('\n')
    else:assert not sys.argv[1:] and read('diagnostic.json')==out
    for n,x in out.items():print(n,{k:v for k,v in x.items() if k!='known'})
