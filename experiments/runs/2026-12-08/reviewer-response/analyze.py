from common import *
import collections,difflib
import numpy as np
from metrics import evaluate,retention,paired,ordered_indices
from sklearn.metrics import roc_auc_score
verify();data=rows();splits=read(ROOT/'splits.json');spec=read(ROOT/'protocol.json')
results={};scores={};sourcepaths={}
for p in sorted((ROOT/'results').glob('*.json')):
    v=read(p)
    if 'variant' not in v:continue
    name=v['variant']['name'];results[name]=v
    with np.load(p.with_suffix('.npz')) as z:scores[name]=z['scores']
    sourcepaths[name]=str(p.with_suffix('.npz'))
split=splits['primary']
scores['generation']=np.asarray([r['gen_score'] for r in data])
ep=PRIOR/'features/entropy-qwen7-adapted.json'
entropy={r['id']:r.get('entropy_delta') for r in read(ep)}
scores['entropy_adapted']=np.array([entropy.get(r['id']) if entropy.get(r['id']) is not None else np.nan for r in data])
for name,path in [('apostle_adapted',ROOT/'external/apostle/scores.npz'),('compass_adapted',ROOT/'external/compass/full-scores.npz'),('compass_passing_adapted',ROOT/'external/compass/passing-scores.npz')]:
    if path.exists():
        with np.load(path) as z:
            assert z['ids'].tolist()==[r['id'] for r in data];scores[name]=z['scores']
        sourcepaths[name]=str(path)
ods=PRIOR/'ods/scores.jsonl'
if ods.exists():
    records={v['id']:v for v in map(json.loads,ods.read_text().splitlines())}
    if len(records)==len(data):scores['ods_retrained']=np.array([records[r['id']]['score'] if records[r['id']]['supported'] else np.nan for r in data])
for name in list(scores):
    if name in results:continue
    stats,dd=evaluate(data,scores[name],split['target_defects'])
    results[name]=dict(ensemble=stats,per_defect=dd,retention=retention(data,scores[name],split))
comparisons=[]
def compare(a,b):
    if a in results and b in results:
        comparisons.append(dict(left=a,right=b,rr=paired(results[a]['per_defect'],results[b]['per_defect'])))
for fold in splits:
    for domain in ['passing','full']:
        for source in ['edit_large','fusion']:
            prefix=f'{fold}-{domain}-{source}'
            compare(prefix+'-10-attention-rank',prefix+'-10-mean-rank')
            compare(prefix+'-10-mean-rank',prefix+'-1-mean-rank')
            if fold=='primary':
                compare(prefix+'-10-attention-rank',prefix+'-5-attention-rank')
                compare(prefix+'-10-mean-rank',prefix+'-5-mean-rank')
                compare(prefix+'-10-attention-rank',prefix+'-10-attention-no_rank')
        compare(f'{fold}-{domain}-fusion-10-attention-rank',f'{fold}-{domain}-edit_large-10-attention-rank')
    compare(f'{fold}-full-fusion-10-attention-rank',f'{fold}-passing-fusion-10-attention-rank')
for method in ['generation','entropy_adapted','apostle_adapted','compass_adapted','compass_passing_adapted','ods_retrained']:
    compare('primary-full-fusion-10-attention-rank',method)

# Paired AUC differences: resample defects, preserving both methods' identical candidate membership.
auc_intervals=[]
target=set(split['target_defects'])
group={b:[i for i,r in enumerate(data) if r['defect']==b and r['status']=='passed' and r['correct'] in (0,1)] for b in sorted(target)}
label=np.array([r['correct'] if r['correct'] is not None else -1 for r in data])
for other in ['generation','primary-passing-fusion-10-attention-rank','apostle_adapted','compass_adapted']:
    a='primary-full-fusion-10-attention-rank'
    if other not in scores:continue
    indices={b:[i for i in ix if np.isfinite(scores[a][i]) and np.isfinite(scores[other][i])] for b,ix in group.items()}
    bugs=[b for b,ix in indices.items() if ix];rng=np.random.default_rng(20261208);values=[]
    for _ in range(1000):
        ii=[i for b in rng.choice(bugs,len(bugs),replace=True) for i in indices[b]]
        if len(set(label[ii]))==2:values.append(roc_auc_score(label[ii],scores[a][ii])-roc_auc_score(label[ii],scores[other][ii]))
    ii=[i for ix in indices.values() for i in ix]
    auc_intervals.append(dict(left=a,right=other,candidates=len(ii),paired_valid_draws=len(values),
        difference=float(roc_auc_score(label[ii],scores[a][ii])-roc_auc_score(label[ii],scores[other][ii])) if len(set(label[ii]))==2 else None,
        descriptive95=np.quantile(values,[.025,.975]).tolist() if values else None,scope='Paired supported-known-passing subset, coverage separately reported; exploratory.'))

# All eligible real pairs, not just favorable examples.
cases=[]
for bug in sorted({r['defect'] for r in data}):
    ii=[i for i,r in enumerate(data) if r['defect']==bug]
    pos=[i for i in ii if data[i]['status']=='passed' and data[i]['correct']==1]
    neg=[i for i in ii if data[i]['status']=='passed' and data[i]['correct']==0]
    if not pos or not neg:continue
    ranks={}
    methods=['generation','primary-full-fusion-10-attention-rank','primary-full-fusion-1-mean-rank','primary-full-fusion-10-mean-rank']
    for name in methods:ranks[name]={i:j+1 for j,i in enumerate(ordered_indices(data,scores[name],ii))}
    for good in pos:
        for bad in neg:
            artifacts=[]
            for i in [good,bad]:
                item=read(BASE/'full-suite-combined/candidate-spool'/(data[i]['id']+'.json'))
                diff=''.join(''.join(difflib.unified_diff(z['original'].splitlines(keepends=True),p.splitlines(keepends=True),fromfile=z['file']+' (buggy)',tofile=z['file']+' (candidate)')) for z,p in zip(item['regions'],item['replacements']))
                artifacts.append(dict(id=data[i]['id'],known_correct=data[i]['correct'],label_basis=data[i].get('label_basis'),
                    diff=diff,scores={m:float(scores[m][i]) if np.isfinite(scores[m][i]) else None for m in methods},ranks={m:ranks[m][i] for m in methods}))
            cases.append(dict(defect=bug,split='target' if bug in target else 'validation' if bug in split['validation_defects'] else 'fitting',candidates=artifacts,
                  ranking_change=ranks[methods[2]][good]-ranks[methods[1]][good],
                  ten_position_puts_wrong_first=ranks[methods[1]][bad]<ranks[methods[1]][good]))
save(ROOT/'cases/all-passing-correct-incorrect-pairs.json',cases)
save(ROOT/'cases/selection.json',dict(rule='Largest improvement and largest regression in first-correct candidate rank, ties by defect and candidate IDs. All eligible pairs retained and fitting/validation/target membership explicit; no new human correctness adjudication or held-out case availability implied.',
    improvements=sorted(cases,key=lambda x:(-x['ranking_change'],x['defect']))[:3],
    regressions=sorted(cases,key=lambda x:(x['ranking_change'],x['defect']))[:3],annotation_agreement=None))
primary={name:dict(ensemble=v['ensemble'],retention=v['retention']) for name,v in results.items() if not name.startswith('lopo-')}
save(ROOT/'analysis.json',dict(utc=utc(),primary=primary,paired_mrr=comparisons,paired_auc=auc_intervals,
    lopo={name:v['ensemble'] for name,v in results.items() if name.startswith('lopo-')},cases=len(cases),
    exploratory=True,unknowns_retained=True,unavailable_external=[m for m in ['apostle_adapted','compass_adapted','ods_retrained'] if m not in results]))

# Online input has no correctness labels or historical compile/test outcomes.
online=[]
for r in data:
    if r['defect'] not in spec['live']['cohort']:continue
    item=read(BASE/'full-suite-combined/candidate-spool'/(r['id']+'.json'))
    online.append({k:r[k] for k in ['id','defect','project','bug','buggy_context','patched_context','gen_score']} |
                  dict(_original='\n'.join(x['original'] for x in item['regions']),_replacement='\n'.join(item['replacements'])))
(ROOT/'live/online-input.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in online))
policies={}
for name in spec['live']['methods']:
    if name not in results:continue
    policies[name]=dict(retention=results[name]['retention'],scores_file=sourcepaths.get(name))
save(ROOT/'live/policies.json',policies)
print(json.dumps(dict(analyzed=len(results),live_policies=list(policies),cases=len(cases))),flush=True)
