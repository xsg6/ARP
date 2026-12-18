"""E15: accounting for completed paths only. No counterfactual order or extra replay."""
from pathlib import Path
import json,math
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def account(g,c):
    z=read(D/(g+'_'+c+'_rows.json'))
    data={m:{b:dict(zip(z['fields'],x)) for b,x in t.items()} for m,t in z['rows'].items()}
    summary=read(D/(g+'_summary.json'))[c]['pooled']
    result={}
    for m,by in data.items():
        no=[x for x in by.values() if not x['passed']]
        known=[x['known_rank'] for x in by.values() if x['known']]
        cut=[x for x in by.values() if x['trigger'] is not None]
        sec=math.fsum(x['spent'] for x in no)
        a=summary['methods'][m]
        assert len(cut)==a['triggers'] and len(known)==a['known_bugs']
        result[m]=dict(no_pass=len(no),no_pass_seconds=sec,no_pass_share=sec/a['spent'],
                       first_known_ranks=known,paid_out=sum(x['tail'] is None for x in cut),
                       empty=sum(x['tail']==[] for x in cut),trigger=len(cut),
                       switched_at_first=sum(x['trigger'][1]==1 for x in cut),
                       switched_on_known_hits=sum(bool(x['known']) for x in cut))
    contrasts={}
    for m,n in [('late_win','now_win'),('late_win','light'),('late_win','late_lex'),('late_lex','fixed20')]:
        items={}
        for b,x in data[m].items():
            y=data[n][b]
            assert x['passed']==y['passed'] and x['known']==y['known']
            items[b]=dict(outcome='known' if x['known'] else 'unresolved' if x['passed'] else 'not_found',
                changed=x['ids']!=y['ids'],added=sorted(set(x['ids'])-set(y['ids'])),
                removed=sorted(set(y['ids'])-set(x['ids'])),
                prep=y['prep']+y['screen_paid']-x['prep']-x['screen_paid'],
                control=y['charged_control']-x['charged_control'],
                completed=y['raw_time']-x['raw_time'],partial=y['partial_time']-x['partial_time'],
                saved=y['spent']-x['spent'])
        k=m+'--'+n
        parts={}
        for label in ('known','unresolved','not_found'):
            rows=[x for x in items.values() if x['outcome']==label]
            agg={field:math.fsum(x[field] for x in rows) for field in ('prep','control','completed','partial','saved')}
            assert abs(sum(agg[f] for f in ('prep','control','completed','partial'))-agg['saved'])<1e-7
            parts[label]=dict(n=len(rows),different=sum(x['changed'] for x in rows),**agg)
        assert abs(sum(z['saved'] for z in parts.values())-summary['contrasts'][k]['saved'])<1e-7
        contrasts[k]=dict(parts=parts,items=items)
    return dict(methods=result,contrasts=contrasts)
if __name__=='__main__':
    out={g:{c:account(g,c) for c in ['180','600']} for g in ['qwen','deepseek']}
    p=D/'descriptive.json'
    if p.exists():assert read(p)==out
    else:
        with p.open('x',encoding='utf8',newline='\n') as f:json.dump(out,f,separators=(',',':'),allow_nan=False)
    print('OK workload and switch accounting, 1120 common-hit identity comparisons')
