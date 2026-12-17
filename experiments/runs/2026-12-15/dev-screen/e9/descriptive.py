"""Post hoc descriptions of existing E9 rows only. No schedule, labelling or refit."""
from pathlib import Path
import json
D=Path(__file__).resolve().parent
if not __debug__:raise RuntimeError('E9 requires assertions enabled')
def read(k):return json.loads((D/(k+'.json')).read_bytes())
def calculate():
    out={}
    for g in ['qwen','deepseek']:
        out[g]={}
        for c in ['180','600','full']:
            b=read(g+'_'+c+'_pairs')
            r={k:{i:dict(zip(b['fields'],t)) for i,t in v.items()} for k,v in b['rows'].items()}
            s=r['s_lex'];d=r['lex']
            assert all(s[i][k]==d[i][k] for i in s for k in ['known_rank','pass_rank'])
            assert all(x['hit_known']==[] or x['hit_pass'][0]==x['hit_known'][0] for x in s.values())
            assert all(x['hit_pass'][:1]==d[i]['hit_pass'][:1] for i,x in s.items())
            # Strict subset with multiple passed candidates and no known-correct item.
            more={i:x['hit_pass'] for i,x in s.items() if not x['hit_known'] and len(x['hit_pass'])>1}
            remain={i:x['spent']-x['pass_time'] for i,x in s.items() if x['hit_pass']}
            gap={i:d[i]['spent']-x['spent'] for i,x in s.items()}
            win={i:x['spent']-r['s_win'][i]['spent'] for i,x in s.items()}
            out[g][c]=dict(multiple_passes_without_known=more,after_first_pass=remain,
                           after_first_pass_sum=sum(remain.values()),
                           never_pass_sum=sum(x['spent'] for x in s.values() if not x['hit_pass']),
                           ids_with_different_realized_savings_gt_1ms=[i for i,x in gap.items() if x>.001],
                           win_gain_without_codec=sum(x for i,x in win.items() if not i.startswith('Codec-')))
    return out
if __name__=='__main__':
    data=calculate()
    file=D/'descriptive.json'
    if file.exists():
        assert read('descriptive')==data
    else:
        with file.open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(data,allow_nan=False)+'\n')
    print('Checked descriptions for',sum(len(v) for v in data.values()),'cells')
