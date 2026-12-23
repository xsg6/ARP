"""Server intake. Read only completed archives. No code, scores or candidate IDs exported."""
from pathlib import Path
from collections import defaultdict,Counter
from datetime import datetime,timezone
import hashlib,os,sys,json,csv,io,re,tempfile,subprocess,math
import numpy as np
from scipy.stats import rankdata
if not __debug__: raise SystemExit('assertions required')
D=Path(__file__).resolve().parent
B=D.parent
V=B/'reviewer-response-20261208'
P=B/'ch3-significance-20261220'
H=B/'full-target-timing-20261209/publication/final-20261216'
X=B/'expanded-validation-20261214/publication/replay-20261216/replay.zip'
E=B/'external-baselines-20261213/publication/historical'
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
rows=lambda p:list(csv.DictReader(io.StringIO(p.read_text(encoding='utf8'))))
now=lambda:datetime.now(timezone.utc).isoformat()
def save(p,v):
    buf=(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode()
    if p.exists():assert p.read_bytes()==buf
    else:
        with p.open('xb') as fp:fp.write(buf)
def verify_inputs():
    o=read(D/'inputs.json')
    for loc,root in [('plan',D),('prior',P),('timing',H),('rr',V)]:
        for f,h in o[loc].items():assert sha(root/f)==h,(loc,f)
    for f,h in read(P/'plan.json')['sources'].items():assert sha(X if f=='replay.zip' else E/f)==h,f
    splits=read(V/'splits.json')
    for split,c in splits.items():
        ids=[j for k in ('fit_defects','validation_defects','target_defects') for j in c[k]]
        assert len(ids)==len(set(ids))==395
    vv=read(V/'variants.json')
    assert len(vv)==104 and len(splits)==7
    result={f:sha(V/'results'/f) for v in vv for f in [v['name']+'.npz',v['name']+'.json']}
    assert len(result)==208
    return dict(inputs=sha(D/'inputs.json'),results=result,prior=read(P/'plan.json')['sources'])
def prior():
    with tempfile.TemporaryDirectory(dir=D) as temp:
        subprocess.run([sys.executable,'-B',str(P/'analyze.py'),'--archive',str(X),'--old',str(E),'--out',temp],check=True)
        for k in ['mrr','topk','ranks']:
            assert sha(Path(temp)/(k+'.csv'))==sha(P/(k+'.csv'))
    subprocess.run([sys.executable,'-B',str(P/'verify.py')],check=True)
    subprocess.run([sys.executable,'-B',str(H/'verify.py')],check=True)
    return [dict(generator=s['generator'],defect=s['defect'],multi=int(s['multi']),single=int(s['single'])) for s in rows(P/'ranks.csv')
            if s['cohort']=='holdout' and s['labels']=='validated']
def timing():
    names=read(H/'audit.json')['methods']
    assert names==['generation','primary-full-fusion-10-attention-rank','primary-passing-fusion-10-attention-rank','primary-full-fusion-1-mean-rank','compass_adapted']
    labels=read(H/'labels.json')
    out={b:[] for b in sorted(labels)}
    for j,method in enumerate(names):
        d=defaultdict(dict)
        for r in rows(H/f'jobs-{j}.csv'):
            b=r['defect'];rep=int(r['rep'])
            picks=re.findall(r'(\d+)([A-Z])',r['picks'])
            correct=sorted(int(i) for i,status in picks if status=='P' and labels[b][int(i)]=='K')
            assert rep not in d[b]
            d[b][rep]=[float(r['total_s']),correct]
        for b in out:
            assert set(d[b])=={0,1} and d[b][0][1]==d[b][1][1]
            out[b].append([d[b][0][0],d[b][1][0],d[b][0][1]])
    elig=sorted(k for k,v in labels.items() if 'K' in v)
    assert len(elig)==23 and len(out)==197
    return dict(eligible=elig,data=out)
def intake():
    inputs=verify_inputs()
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and os.sched_getaffinity(0)=={35} and os.nice(0)>=15
    save(D/'sources.json',inputs)
    held=prior()
    cold=timing()
    data=[{k:r[k] for k in ('id','defect','correct','status','gen_score')} for r in map(json.loads,(V/'manifest.jsonl').read_bytes().splitlines())]
    assert len(data)==len(set(r['id'] for r in data))==9321
    groups=defaultdict(list)
    for i,r in enumerate(data):groups[r['defect']].append(i)
    splits=read(V/'splits.json')
    folds={};scores={};alltest=[]
    for fold,v in splits.items():
        ids=sorted(v['target_defects'])
        if fold!='primary':
            assert all(b.split('-')[0]==fold[5:] for b in ids)
            alltest.extend(ids)
        else:assert ids==sorted(cold['data'])
        folds[fold]={b:dict(size=len(groups[b]),correct=sum(data[i]['correct']==1 for i in groups[b]),ranks={}) for b in ids}
    assert len(set(alltest))==len(alltest)==395
    assert set(groups)<=set(alltest)
    for spec in read(V/'variants.json'):
        name=spec['name'];fold=spec['split'];key=name[len(fold)+1:]
        p=V/'results'/name
        old=read(p.with_suffix('.json'))
        assert old['variant']==spec
        records={r['defect']:r for r in old['per_defect']}
        with np.load(p.with_suffix('.npz'),allow_pickle=False) as obj:
            assert obj['ids'].tolist()==[r['id'] for r in data]
            vals=obj['scores']
            assert np.isfinite(vals).all() and obj['members'].shape==(5,len(data))
            assert np.allclose(obj['members'].mean(0),vals,rtol=1e-6,atol=1e-8)
        for b,q in folds[fold].items():
            ordered=sorted(groups[b],key=lambda i:(-float(vals[i]),data[i]['id']))
            hits=[k for k,i in enumerate(ordered,1) if data[i]['correct']==1]
            assert (not ordered and b not in records) or hits==records[b]['correct_ranks']
            q['ranks'][key]=hits[0] if hits else 0
        if fold=='primary' and key in ('full-fusion-10-attention-rank','passing-fusion-10-attention-rank'):
            scores[spec['domain']]=vals
    targets=folds['primary']
    assert sum(q['size'] for q in targets.values())==4493 and sorted(b for b,q in targets.items() if q['correct'])==cold['eligible']
    idx=[i for b in targets for i in groups[b] if data[i]['correct'] in (0,1)]
    assert len(idx)==4370
    # Integer midranks preserve all comparisons and ties on every subset.
    vals=[(2*rankdata(scores[d][idx])).astype(int).tolist() for d in ('full','passing')]
    auc=[[data[i]['defect'],data[i]['status'],data[i]['correct'],vals[0][j],vals[1][j]] for j,i in enumerate(idx)]
    assert inputs==verify_inputs()
    save(D/'paired.json',dict(held=held,cold=cold,folds=folds,auc=auc))
    print('PAIRED',sha(D/'paired.json'),len(held),len(alltest),len(auc),now())
if __name__=='__main__':intake()
