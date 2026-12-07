"""Execute frozen full-pool policies with one real deadline per defect and arm."""
import argparse,csv,hashlib,json,os,tempfile,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import defaultdict
from pathlib import Path
from full_suite import ENV,FAILURES,apply_edits,checkout_command,read_one,json_file
from public_pilot import timed
from redesign_replay import priority,ARMS
from redo_schedule_design import Candidate,digest

def load_online(path):
    groups=defaultdict(list)
    with path.open() as stream:
        for r in csv.DictReader(stream):
            if r['split']=='test':
                # Semantic labels and historical execution outcomes are absent from the decision records.
                item=Candidate(r['id'],r['project'],r['bug'],'test','',0.,False,None,0,float(r['generation']),
                    float(r['p']),float(r['u']),float(r['cost']),float(r['feature_seconds']))
                groups[item.defect].append(item)
    return groups

def validate_candidate(item,workspace,logs,deadline):
    stages={}
    def command(name,argv,cwd):
        remaining=deadline-time.monotonic()-.1
        if remaining<=0:return 124
        code,seconds=timed(argv,cwd,remaining,logs/(name+'.log'),ENV)
        stages[name]=dict(seconds=seconds,exit_code=code)
        return code
    executable=item['executable']
    repo=workspace/'project'
    rc=command('checkout',checkout_command(executable,item,'b',repo),workspace)
    if rc:return ('checkout_timeout' if rc==124 else 'checkout_failed'),stages
    started=time.monotonic()
    try:apply_edits(repo,item)
    except (ValueError,OSError) as error:
        (logs/'apply.log').write_text(str(error))
        return 'source_span_mismatch',stages
    stages['apply']=dict(seconds=time.monotonic()-started)
    if time.monotonic()>=deadline-.1:return 'apply_timeout',stages
    rc=command('compile',[executable,'compile'],repo)
    if rc:return ('compile_timeout' if rc==124 else 'compile_failed'),stages
    rc=command('test',[executable,'test'],repo)
    if rc:return ('test_timeout' if rc==124 else 'test_harness_error'),stages
    counts=FAILURES.findall((logs/'test.log').read_text(errors='replace'))
    if not counts:return 'test_harness_error',stages
    return ('passed' if int(counts[-1])==0 else 'tests_failed'),stages

def one_arm(args,defect,items,arm,beta):
    key=f'{defect[0]}-{defect[1]}-{arm}'
    result=args.output/'jobs'/(key+'.json')
    if result.exists():return read_one(result)
    folder=args.output/'logs'/key/f'attempt-{time.time_ns()}'
    folder.mkdir(parents=True,exist_ok=False)
    started=time.monotonic();deadline=started+args.budget;available=sorted(items,key=lambda r:r.identifier)
    attempts=[];returned=''
    while available and time.monotonic()<deadline-.1:
        remaining=deadline-time.monotonic()
        candidate=max(available,key=lambda r:priority(r,arm,beta,remaining,args.budget))
        available.remove(candidate)
        logs=folder/f'{len(attempts):03}-{candidate.identifier}';logs.mkdir()
        load_started=time.monotonic()
        item=read_one(args.combined/'candidate-spool'/(candidate.identifier+'.json'))
        loading=time.monotonic()-load_started
        validation_started=time.monotonic()
        with tempfile.TemporaryDirectory(dir=args.output/'work') as location:
            status,stages=validate_candidate(item,Path(location),logs,deadline)
            before_cleanup=time.monotonic()
        cleanup=time.monotonic()-before_cleanup
        ended=time.monotonic()
        within=ended<=deadline
        attempts.append(dict(id=candidate.identifier,status=status,stages=stages,load_seconds=loading,
            pipeline_seconds=ended-validation_started,cleanup_seconds=cleanup,within_deadline=within))
        if status=='passed' and within:returned=candidate.identifier;break
        if status.endswith('timeout') or not within:break
    elapsed=time.monotonic()-started
    row=dict(project=defect[0],bug=defect[1],arm=arm,beta=beta,budget=args.budget,attempts=attempts,
        returned_id=returned,elapsed_seconds=elapsed,overshoot_seconds=max(0,elapsed-args.budget),
        candidates_available=len(items),timing_scope='Live validation with precomputed frozen scores; loading, scheduling, checkout, apply, compile, tests and cleanup share the deadline')
    json_file(result,row)
    return row

def one_defect(args,defect,items,beta):
    arms=sorted(ARMS,key=lambda arm:hashlib.sha256(f'57:{defect}:{arm}'.encode()).hexdigest())
    result=[one_arm(args,defect,items,arm,beta if arm=='joint' else 0) for arm in arms]
    print('Completed',defect,[(r['arm'],len(r['attempts']),bool(r['returned_id'])) for r in result],flush=True)
    return result

def run(args):
    for name in ('jobs','logs','work'): (args.output/name).mkdir(parents=True,exist_ok=True)
    online=args.replay/'online-input-10.csv'
    groups=load_online(online)
    roster=[json.loads(s) for s in (args.pool/'roster.jsonl').read_text().splitlines()]
    defects=sorted((str(r['project']),str(r['bug'])) for r in roster if r['split']=='test')
    beta=json.loads((args.replay/'settings.json').read_text())['selected_beta']['10']['beta']
    settings=dict(online_sha256=digest(online),roster_sha256=digest(args.pool/'roster.jsonl'),
        code_sha256=digest(Path(__file__)),budget=args.budget,workers=args.workers,beta=beta,arms=list(ARMS),
        test_defects=len(defects),execution='Parallel defects, seeded rotating arm order, sequential candidates per arm',
        scope='Live validation with precomputed scores. Cold feature-inclusive time is reported in the replay.')
    config=args.output/'settings.json'
    if config.exists() and read_one(config)!=settings:raise ValueError('Live resume settings changed')
    json_file(config,settings)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures=[pool.submit(one_defect,args,d,groups[d],beta) for d in defects]
        for future in as_completed(futures):future.result()
    labels={r['id']:r['correct'] for r in map(json.loads,(args.pool/'manifest.jsonl').read_text().splitlines())}
    counts=defaultdict(lambda:defaultdict(float))
    for path in (args.output/'jobs').glob('*.json'):
        row=read_one(path);c=counts[row['arm']];c['defects']+=1
        c['attempted']+=len(row['attempts']);c['returned']+=bool(row['returned_id'])
        if row['returned_id']:
            label=labels[row['returned_id']]
            c['correct_lower']+=label==1;c['correct_upper']+=label!=0;c['unknown_returned']+=label is None
        c['elapsed_seconds']+=row['elapsed_seconds'];c['overshoot_seconds']+=row['overshoot_seconds']
        c['overshoot_count']+=row['overshoot_seconds']>0
    json_file(args.output/'summary.json',dict(counts))
    json_file(args.output/'complete.json',dict(completed=time.time(),defects=len(defects)))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('combined','pool','replay','output'):parser.add_argument(key,type=Path)
    parser.add_argument('--budget',type=float,default=60.)
    parser.add_argument('--workers',type=int,default=8)
    run(parser.parse_args())

