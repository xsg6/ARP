"""Compile and test development probe patches under a shared per-candidate cap."""
import argparse,hashlib,json,tempfile,time
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from full_suite import defect_candidates,read_rows,json_file,save_rows
from redesign_live import validate_candidate

def sha(path):return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()

def run(args):
    for name in ('jobs','logs','work'):(args.output/name).mkdir(parents=True,exist_ok=True)
    roster={r['id']:r for r in read_rows(args.roster)}
    labels={r['id']:r['correct'] for r in read_rows(args.manifest)}
    draws=[];candidates={};paths=sorted(args.generation.glob('*.jsonl'))
    for path in paths:
        for draw in read_rows(path):
            items=defect_candidates(roster[draw['defect']],[draw])
            row=dict(draw,candidate_id=items[0]['id'] if items else None)
            draws.append(row)
            for item in items:candidates[item['id']]=item
    settings=dict(code_sha256=sha(Path(__file__)),generation_sha256={p.name:sha(p) for p in paths},
        manifest_sha256=sha(args.manifest),draws=len(draws),unique_candidates=len(candidates),
        workers=args.workers,budget_per_candidate=args.budget,
        scope='Four development cases only; descriptive parsing/compilation/test diagnostic, not held-out repair efficacy',
        correctness='Only exact candidate-ID matches inherit frozen independently adjudicated labels; new passing patches remain unknown')
    config=args.output/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise ValueError('Validation resume settings changed')
    json_file(config,settings);save_rows(args.output/'draw-index.jsonl',draws)
    save_rows(args.output/'candidate-inputs.jsonl',list(candidates.values()))
    def validate(item):
        target=args.output/'jobs'/(item['id']+'.json')
        if target.exists():return json.loads(target.read_text())
        logs=args.output/'logs'/item['id']/str(time.time_ns());logs.mkdir(parents=True)
        start=time.monotonic();deadline=start+args.budget
        with tempfile.TemporaryDirectory(dir=args.output/'work') as location:
            status,stages=validate_candidate(item,Path(location),logs,deadline)
        elapsed=time.monotonic()-start
        row=dict(id=item['id'],defect=item['defect'],status=status,stages=stages,elapsed=elapsed,
            completed_within_cap=elapsed<=args.budget,passed=status=='passed' and elapsed<=args.budget,
            correct=labels.get(item['id']))
        json_file(target,row);print(row['defect'],item['id'][:12],status,round(elapsed,3),flush=True)
        return row
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures=[pool.submit(validate,item) for item in candidates.values()]
        for future in as_completed(futures):future.result()
    jobs={p.stem:json.loads(p.read_text()) for p in (args.output/'jobs').glob('*.json')}
    result=defaultdict(Counter)
    for row in draws:
        out=result[row['arm']];out['draws']+=1;out[row['parse_status']]+=1
        job=jobs.get(row['candidate_id'])
        if job is None:continue
        out['validation_'+job['status']]+=1;out['test_passing_draws']+=job['passed']
        if job['passed']:
            out['correct_lower']+=job['correct']==1;out['correct_upper']+=job['correct']!=0
            out['unknown_passing_draws']+=job['correct'] is None
    paired={(r['defect'],r['draw'],r['arm']):r for r in draws}
    same=sum(r['raw']==paired[r['defect'],r['draw'],'residual_injection']['raw']
             for r in draws if r['arm']=='base')
    json_file(args.output/'summary.json',dict(by_arm=dict(result),base_residual_identical_text_draws=same,
        unique_candidates=len(candidates),scope=settings['scope']))
    json_file(args.output/'complete.json',dict(completed=time.time(),validated=len(jobs)))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('roster','manifest','generation','output'):p.add_argument(name,type=Path)
    p.add_argument('--workers',type=int,default=4);p.add_argument('--budget',type=float,default=600.)
    run(p.parse_args())
