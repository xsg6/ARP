"""Secondary description of changed validation paths. Never select on these values."""
from pathlib import Path
from statistics import mean
from collections import Counter
import json
D=Path(__file__).resolve().parent/'round1'
def rows(f):
    with f.open(encoding='utf8') as h:
        for line in h:yield json.loads(line)
out={};total=0
for path in sorted(D.glob('*.trace.jsonl')):
    tag=path.name.removesuffix('.trace.jsonl')
    allrows=list(rows(path))
    meta=json.loads((D/(tag+'.json')).read_text(encoding='utf8'))
    total+=len(allrows)
    assert len(allrows)==len(set((r['bug'],r['arm'],r['budget']) for r in allrows))==meta['n']*66
    out[tag]={}
    for t,q in meta['budgets'].items():
        pairs={a:{r['bug']:r for r in allrows if r['budget']==int(t) and r['arm']==a} for a in q['metrics']}
        for arm,tbl in pairs.items():
            assert len(tbl)==meta['n'] and sum(r['hit'] for r in tbl.values())==q['metrics'][arm]['hits']
            assert abs(mean(r['capped'] for r in tbl.values())-q['metrics'][arm]['mean_capped'])<1e-7
        result={}
        for a,b in [('O4','B3'),('O4','B2'),('O4','O3'),('O3','CLOCK'),('O4','MEAN'),('O1','B2')]:
            stats=Counter()
            for bug,x in pairs[a].items():
                y=pairs[b][bug]
                stats['call_defects']+=bool(x['semantic_calls'])
                stats['observed_prefix_reordered']+=any(i!=j for i,j in zip(x['trace'],y['trace']))
                stats['hit_gain']+=x['hit']>y['hit'];stats['hit_loss']+=x['hit']<y['hit']
                if x['hit'] and y['hit']:
                    stats['paired_hits']+=1
                    u=x['first_attempt'];v=y['first_attempt']
                    stats['fewer_attempts']+=u<v;stats['more_attempts']+=u>v
                    stats['same_prefix_to_first']+=x['trace'][:u]==y['trace'][:v]
                stats['historical_timeouts']+=x['archived_timeouts']
                stats['deadline_interruptions']+=x['interrupted'] is not None
            assert stats['hit_gain']==q['paired'][a+'-'+b]['hit']['win']
            assert stats['hit_loss']==q['paired'][a+'-'+b]['hit']['loss']
            result[a+'-'+b]=stats
        out[tag][t]=result
    print(tag,[(k,v['fewer_attempts'],v['more_attempts'],v['observed_prefix_reordered']) for k,v in out[tag]['600'].items()])
assert total==23298
(D/'mechanism.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
