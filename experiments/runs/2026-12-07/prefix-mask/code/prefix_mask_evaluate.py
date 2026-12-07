"""Fixed-parameter development diagnostic; no post-hoc policy search or test rows."""
import argparse,csv,datetime,gzip,hashlib,json,zipfile
from pathlib import Path
import numpy as np
from optimization_evaluate import prepare,simulate
from optimization_diagnostics import ranks,paired

BUDGETS=(60,120,240,480)
BETAS=(0.,.5)
KS=(1,3,5,10,20)

def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def load(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(base):
    root=base/'prefix-mask-20261207';old=base/'optimization-20261207'
    assert (root/'scores/complete.json').exists()
    protocol=load(root/'evaluation-protocol.json')
    assert protocol['analysis_code_sha256']==sha(Path(__file__))
    for name,digest in protocol['dependencies'].items():assert sha(Path(name))==digest,name
    for name,digest in load(root/'protocol.json')['files'].items():assert sha(root/'code'/name)==digest,name
    output=root/'analysis';output.mkdir(exist_ok=True)
    rows=[r for r in read(base/'redesign-20261207/pool-v2/manifest.jsonl') if r['split']!='test']
    assert len(rows)==4828 and len({r['defect'] for r in rows})==198
    ids={r['id'] for r in rows};bugs=sorted({r['defect'] for r in rows})
    repairable=sorted({r['defect'] for r in rows if r['correct']==1})
    folders={name:root/'scores'/name for name in ('masked-fusion5','masked-fusion10')}
    folders.update({name:old/'hard-negative-scores'/name for name in ('hard-fusion5','hard-fusion10','hard-last')})
    matched=[]
    for density in (5,10):
        left,right=folders[f'masked-fusion{density}'],folders[f'hard-fusion{density}']
        for fold in range(3):
            roles=f'fold-{fold}-roles.json';assert load(left/roles)==load(right/roles)
            for seed in (11,23,37,53,71):
                name=f'head-{fold}-{seed}.json';a,b=load(left/name),load(right/name)
                for k in ('train_candidates','train_defects','positive','references','bootstrap_defect_counts'):
                    assert a[k]==b[k],(density,fold,seed,k)
                assert a['references']==0
        matched.append(dict(density=density,fold_roles_identical=True,bootstrap_counts_identical=True,
                            train_candidate_and_label_counts_identical=True,auxiliary_reference_training=False))
    all_ranks={'generation':ranks(rows,{r['id']:r['gen_score'] for r in rows})}
    groups={};summaries=[];outcomes={};metrics=[]
    for name,folder in folders.items():
        assert (folder/'complete.json').exists()
        predictions=list(csv.DictReader((folder/'predictions.csv').open()))
        assert len(predictions)==len(rows) and {r['id'] for r in predictions}==ids
        assert np.isfinite([[float(r[k]) for k in ('p','u','feature_seconds')] for r in predictions]).all()
        # gamma=0/completion=False: cost and sigma never affect the fixed policies.
        groups[name]=prepare(rows,predictions,np.ones(len(rows)),np.ones(len(rows)))
        all_ranks[name]=ranks(rows,{r['id']:float(r['p']) for r in predictions})
        metrics.append(dict(model=name,**load(folder/'metrics.json')))
    groups['generation']=groups['hard-last']
    with gzip.open(output/'fixed-policy-outcomes.jsonl.gz','wt') as stream:
        for name,gg in groups.items():
            for beta in ((0.,) if name=='generation' else BETAS):
                policy=dict(name='generation' if name=='generation' else 'candidate',beta=beta,gamma=0.,completion=False,signal='u')
                for budget in BUDGETS:
                    totals={k:0. for k in ('correct_lower','correct_upper','unknown','returned','attempted','elapsed')}
                    for bug,g in gg.items():
                        result=simulate(g,policy,budget,charged=True,rule='first',trace=True)
                        row=dict(model=name,beta=beta,budget=budget,defect=bug,**result)
                        outcomes[name,beta,budget,bug]=row;stream.write(json.dumps(row)+'\n')
                        for k in totals:totals[k]+=result[k]
                    summaries.append(dict(model=name,beta=beta,budget=budget,**totals))
    rank_pairs=[];policy_pairs=[]
    comparisons=[('masked-fusion5','hard-fusion5'),('masked-fusion10','hard-fusion10'),
                 ('masked-fusion5','hard-last'),('masked-fusion10','hard-last')]
    for left,right in comparisons:
        for k in KS:
            aa={b:int(all_ranks[left][b]<=k) for b in repairable};bb={b:int(all_ranks[right][b]<=k) for b in repairable}
            rank_pairs.append(dict(left=left,right=right,k=k,**paired(aa,bb,repairable)))
        for beta in BETAS:
            for budget in BUDGETS:
                aa={b:outcomes[left,beta,budget,b] for b in bugs};bb={b:outcomes[right,beta,budget,b] for b in bugs}
                lo=hi=0
                for bug in bugs:
                    a,b=aa[bug],bb[bug]
                    if a['returned_id']!=b['returned_id']:
                        lo+=a['correct_lower']-b['correct_upper'];hi+=a['correct_upper']-b['correct_lower']
                policy_pairs.append(dict(left=left,right=right,beta=beta,budget=budget,unknown_label_delta_bounds=[lo,hi],
                    **paired({b:v['correct_lower'] for b,v in aa.items()},{b:v['correct_lower'] for b,v in bb.items()},bugs)))
    ranking=[dict(model=name,known_repairable_defects=len(repairable),
                  retained_at_k={str(k):sum(rr[b]<=k for b in repairable) for k in KS},
                  mrr_known_repairable=float(np.mean([1/rr[b] for b in repairable]))) for name,rr in all_ranks.items()]
    report=dict(completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        scope='Development-only matched mask ablation and historical-duration replay, not new live wall-clock evidence or an untouched test.',
        changes='Only header/duplicate attention masking; no resampling or re-encoding.',
        budgets=BUDGETS,betas=BETAS,gamma=0.,completion=False,selection='None: every preregistered variant and fixed policy is retained.',
        development_candidates=len(rows),development_defects=len(bugs),known_repairable_defects=len(repairable),
        matched_training=matched,ranking=ranking,calibration_metrics=metrics,fixed_policy_summary=summaries,
        mask_preprocessing=load(root/'scores/mask-preprocessing.json'),
        timing='Per-candidate mask preprocessing charged. Shared tokenizer loading separate. Historical extraction/validation and measured head inference are replayed; no claim of live total latency.',
        limitations=['Repeated development experimentation; bootstrap intervals are descriptive and do not correct for tuning or multiple comparisons.',
                    'Known-correct ranking uses 18 defects; unknown passing candidates remain unknown.',
                    'Removing header positions does not remove header information already encoded in later prefix states.'])
    save(output/'report.json',report);save(output/'ranking-by-defect.json',all_ranks)
    save(output/'ranking-paired.json',rank_pairs);save(output/'scheduling-paired.json',policy_pairs)
    checkpoints=[dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=sha(p)) for p in (root/'scores').rglob('*.pt')]
    assert len(checkpoints)==30
    save(output/'checkpoint-inventory.json',checkpoints)
    # Preserve full records and member predictions; large head weights remain on server.
    records=[]
    for p in sorted(root.rglob('*')):
        if not p.is_file() or '__pycache__' in p.parts or 'publication' in p.parts:continue
        if p.suffix not in ('.py','.sh','.json','.jsonl','.csv','.log','.gz','.npz'):continue
        if p.name=='analysis-complete.json':continue
        records.append((str(p.relative_to(root)),p))
    publication=root/'publication';publication.mkdir(exist_ok=True);inventory=[]
    archive=publication/'prefix-mask-data.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,p in records:
            content=p.read_bytes();z.writestr(name,content)
            inventory.append(dict(path=name,bytes=len(content),sha256=hashlib.sha256(content).hexdigest()))
        z.writestr('artifact-inventory.json',json.dumps(inventory,indent=2)+'\n')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for r in inventory:assert hashlib.sha256(z.read(r['path'])).hexdigest()==r['sha256']
    manifest=dict(bytes=archive.stat().st_size,sha256=sha(archive),files=len(records),zip_crc_and_hashes_passed=True)
    save(publication/'data-archive.json',manifest)
    review=[dict(path=name,content=p.read_text()) for name,p in records if p.suffix in ('.py','.sh') or name in
            ('protocol.json','evaluation-protocol.json','launch.json','implementation-check.json','scores/settings.json','scores/mask-preprocessing.json',
             'analysis/report.json','analysis/ranking-paired.json','analysis/scheduling-paired.json','analysis/checkpoint-inventory.json')]
    review.append(dict(path='publication/data-archive.json',content=(publication/'data-archive.json').read_text()))
    save(publication/'review-files.json',review)
    save(root/'analysis-complete.json',dict(completed_utc=report['completed_utc'],archive=manifest))
    print(json.dumps(dict(ranking=ranking,archive=manifest)),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);run(p.parse_args().base)
