from common import *
import sys,concurrent.futures
verify();sys.path.insert(0,str(BASE/'full-analysis-code'))
from full_suite import validation_job
spec=read(ROOT/'protocol.json')
roster={r['id']:r for r in map(json.loads,(BASE/'full-suite-combined/roster.jsonl').read_text().splitlines())}
root=ROOT/'live-canary';root.mkdir(exist_ok=True);(root/'work').mkdir(exist_ok=True);(root/'controls').mkdir(exist_ok=True)
chosen=[]
for project in ['Chart','Lang','Math']:
    chosen.append(next(b for b in spec['live']['cohort'] if roster[b]['project']==project))
jobs=[(roster[b],v) for b in chosen for v in ['b','f']]
def one(pair):
    item,v=pair;path=root/'controls'/(item['id']+'-'+v+'.json')
    if path.exists():return read(path)
    return validation_job(item,root,180,v,1)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    records=list(pool.map(one,jobs))
ok=all(r['status']==('passed' if r['variant']=='f' else 'tests_failed') for r in records)
save(root/'summary.json',dict(passed=ok,records=records,scope='Fresh buggy/fixed environment controls only; not candidate semantic labels.'))
assert ok,'Cold timing environment controls failed; see live-canary logs'
