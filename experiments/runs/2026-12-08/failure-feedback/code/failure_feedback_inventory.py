"""Inventory historical development feedback without inspecting held-out outcomes."""
from pathlib import Path
from collections import Counter,defaultdict
import datetime,hashlib,json,re
from failure_scheduler import parse_tests,test_progress,parse_compile

BASE=Path('/home/keyan/TYY/thesis-experiments');ROOT=BASE/'failure-feedback-20261208'
ROOT.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(n,v):(ROOT/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
sources=[BASE/n for n in ('full-suite-01','full-suite-overflow','full-suite-lang25')]
rows=[r for r in map(json.loads,(BASE/'redesign-20261207/pool-v2/manifest.jsonl').read_text().splitlines()) if r['split']!='test']
assert len(rows)==4828 and len({r['defect'] for r in rows})==198
def find_logs(category,identity,record):
    found=[]
    for source in sources:
        check=source/category/(identity+'.json')
        if not check.exists():continue
        ck=read(check)
        if ck['status']!=record['status'] or abs(ck['seconds']-record['seconds'])>1e-8:continue
        folder=source/category/identity/('attempt-%02d'%ck['attempt'])
        if folder.exists():found.append(folder)
    assert found,(identity,'matching original log absent')
    return found[0]
baselines={};inventory={};details=[];testsets=defaultdict(set);partial=[];location_sets=defaultdict(set)
for bug in sorted({r['defect'] for r in rows}):
    control=read(BASE/'full-suite-combined/controls'/(bug+'-b.json'))
    folder=find_logs('controls',bug+'-b',control);p=folder/'test.log';test=parse_tests(p.read_text(errors='replace'))
    assert test['complete'] and test['failure_count']>0
    baselines[bug]=dict(**test,source=str(p),sha256=sha(p));inventory[str(p)]=sha(p)
for r in rows:
    folder=find_logs('jobs',r['id'],r);detail=dict(id=r['id'],defect=r['defect'],status=r['status'],log_directory=str(folder))
    item=read(BASE/'full-suite-combined/candidate-spool'/(r['id']+'.json'))
    location_sets[r['defect']].add(tuple((x['file'],x['start'],x['stop']) for x in item['regions']))
    if r['status'] in ('tests_failed','passed'):
        p=folder/'test.log';detail.update(parse_tests(p.read_text(errors='replace')))
        fixed=set(baselines[r['defect']]['failed_test_ids'])-set(detail['failed_test_ids'])
        detail['original_failing_tests_now_absent']=sorted(fixed)
        if r['status']=='tests_failed':
            testsets[r['defect']].add(tuple(sorted(detail['failed_test_ids'])))
            if test_progress(baselines[r['defect']],detail):partial.append(dict(id=r['id'],defect=r['defect'],fixed_original_tests=sorted(fixed),remaining_failures=detail['failed_test_ids']))
        inventory[str(p)]=sha(p)
    elif r['status']=='compile_failed':
        p=folder/'compile.log';text=p.read_text(errors='replace');detail.update(parse_compile(text,r['patch']));inventory[str(p)]=sha(p)
    details.append(detail)
summary=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Development-only feasibility inventory, not a scheduler outcome study.',
    candidates=len(rows),defects=len(baselines),candidate_statuses=dict(Counter(r['status'] for r in rows)),
    original_failing_test_count_distribution=dict(Counter(r['failure_count'] for r in baselines.values())),
    defects_with_multiple_observed_test_failure_sets=sum(len(s)>1 for s in testsets.values()),
    defects_with_observed_test_failures=len(testsets),partial_progress_candidates=len(partial),partial_progress_defects=len({r['defect'] for r in partial}),
    candidate_region_patterns_per_defect=dict(Counter(len(s) for s in location_sets.values())),
    partial_progress_cases=partial,
    limitations=['Full successful test-command logs name failing tests; absent original failures are inferred passed, not a measured test-by-test duration matrix.',
        'Only original 198 development defects are analyzed. During initial path discovery one existing Math-52 metadata row was accidentally previewed; it is not used here and must not later be represented as wholly unseen.',
        'Baseline buggy execution is an explicitly available pre-repair input. New live runs must record/charge its collection or explicitly report a known-baseline boundary.'])
save('feedback-availability.json',summary);save('buggy-baselines.json',baselines);save('historical-feedback.json',details);save('log-input-hashes.json',inventory)
print(json.dumps({k:v for k,v in summary.items() if k not in ('partial_progress_cases','limitations')}))
