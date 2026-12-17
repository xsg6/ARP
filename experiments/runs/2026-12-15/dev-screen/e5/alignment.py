"""Post-review time and attribution analysis of locked choices only."""
from pathlib import Path
from collections import Counter
import math,json
D=Path(__file__).resolve().parent
def read(k):return json.loads((D/(k+'.json')).read_bytes())
out={}
for g,s in read('summary').items():
    p=read(g+'_plans')
    out[g]={}
    for cap in ('full','180','600'):
        rr=read(g+'_'+cap)
        limit=math.inf if cap=='full' else int(cap)
        inc={b:t['arms']['win']['conversion_ns']/1.e9 for b,t in p.items()}
        assert all(0<=t['arms']['win']['conversion_ns']<=t['arms']['win']['ns'] for t in p.values())
        charged=math.fsum(min(limit,r['spent']+inc[b]) for b,r in rr['multi'].items())
        pairs={}
        for ref in ('light','cheap','light32','multi','lex','single','mean','tok'):
            d={b:rr[ref][b]['spent']-r['spent'] for b,r in rr['win'].items()}
            pairs[ref]=dict(saved=math.fsum(d.values()),worst_drop=math.fsum(d.values())-max(d.values()),
                       projects={pr:math.fsum(t for b,t in d.items() if b.startswith(pr+'-'))
                                 for pr in ('Codec','Csv','Gson','JacksonCore')},
                       lost={k:[b for b in p if rr[ref][b][k] and not rr['win'][b][k]] for k in ('known','plausible')})
        skipped={m:{(b,i) for b,t in rr[m].items() for i,k in t['skips']} for m in ('multi','win','tok')}
        def classify(b,i,k):
            row=p[b]
            if row['exact'][i]==row['exact'][k]:return 'exact'
            for mode in ('lex','win','tok'):
                keys=row['arms'][mode]['groups']
                if keys[i]==keys[k]:return mode
            return 'distinct'
        out[g][cap]=dict(window_pairs=pairs,
            multi_charged_for_window=charged,
            multi_charged_minus_win=charged-s['results'][cap]['win']['spent'],
            multi_skip_origin=Counter(classify(b,i,k) for b,t in rr['multi'].items() for i,k in t['skips']),
            only_multi=list(map(list,sorted(skipped['multi']-skipped['win']))),
            only_win=list(map(list,sorted(skipped['win']-skipped['multi']))),
            different_tokens=len(skipped['win']^skipped['tok']))
if (D/'alignment.json').exists():
    assert read('alignment')==out
else:
    with (D/'alignment.json').open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(out,separators=(',',':'))+'\n')
print('E5 aligned costs OK')
