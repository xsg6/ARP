"""Post hoc accounting of existing E14 traces only, without scheduling or new trials."""
from pathlib import Path
import hashlib,json,math
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def accounting(g,c):
    raw=read(D/(g+'_'+c+'_rows.json'))
    data={m:{b:dict(zip(raw['fields'],v)) for b,v in d.items()} for m,d in raw['rows'].items()}
    path='e1/'+g+'_events.json'
    assert hashlib.sha256((D.parent/path).read_bytes()).hexdigest()==read(D/'lock.json')['after'][path]
    ev=read(D.parent/path)
    r=data['light'];z=data['fixed20'];out={}
    assert {b:x['passed'] for b,x in r.items()}=={b:x['passed'] for b,x in z.items()}
    for tag in ('known','other_pass','unreached'):
        detail={}
        for b,x in r.items():
            if tag!=('known' if x['known'] else 'other_pass' if x['passed'] else 'unreached'):continue
            y=z[b]
            detail[b]=dict(same_ids=x['ids']==y['ids'],rank=[x['pass_rank'],y['pass_rank']],
                before_compile_fail=sum(ev[b][i][1]=='compile_failed' for i in x['ids']),
                spent_saved=x['spent']-y['spent'],prep_added=y['prep']-x['prep'],
                first_pass_saved=x['pass_capped']-y['pass_capped'],
                first_known_saved=x['capped']-y['capped'],raw_saved=x['raw_time']-y['raw_time'],
                multi_known_saved=x['capped']-data['multi'][b]['capped'])
        d=list(detail.values())
        out[tag]=dict(n=len(d),same_ids=sum(v['same_ids'] for v in d),
            first_rank_one=sum(v['rank'][0]==1 for v in d),
            early_compile_fail=sum(v['before_compile_fail']>0 for v in d),
            earlier=sum(v['first_pass_saved']>0 for v in d),
            later=sum(v['first_pass_saved']<0 for v in d),
            multi_later_known=sum(v['multi_known_saved']<0 for v in d),
            totals={k:math.fsum(v[k] for v in d) for k in
              ('spent_saved','prep_added','first_pass_saved','first_known_saved','raw_saved','multi_known_saved')},
            details=detail)
    assert sum(v['n'] for v in out.values())==70
    s=read(D/(g+'_summary.json'))[c]['pooled']['contrasts']['fixed20--light']
    assert abs(sum(v['totals']['spent_saved'] for v in out.values())-s['saved'])<1e-7
    return out
if __name__=='__main__':
    result={g:{c:accounting(g,c) for c in ('180','600')} for g in ('qwen','deepseek')}
    p=D/'descriptive.json'
    if p.exists():assert result==read(p)
    else:
        with p.open('x',encoding='utf8',newline='\n') as f:json.dump(result,f,separators=(',',':'),allow_nan=False)
    print('OK fixed20 and light first-pass identities, fees by outcome, 280 records')
