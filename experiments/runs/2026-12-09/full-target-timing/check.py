from common import *
from runner import combined_result,safe_remove
from collections import Counter
import ast

for p in ROOT.glob('*.py'):ast.parse(p.read_text(),filename=str(p))
attempts=[dict(job=dict(attempt=i,logs=str(i)),status=s,returncode=rc,parent_elapsed_seconds=t,attempts=[]) for i,s,rc,t in [(1,'infrastructure_error',1,11.0),(2,'completed',0,17.0)]]
assert combined_result(attempts)['total_elapsed_seconds']==28.0
assert combined_result(attempts)['retry_count']==1
try:safe_remove(ROOT.parent)
except AssertionError:pass
else:raise AssertionError('cleanup escaped task workspace')
plan=read(ROOT/'live/job-plan.json')['jobs'];spec=read(ROOT/'protocol.json');audit=read(ROOT/'coverage-audit.json')
assert audit['known_correct']==58 and audit['known_repairable']==23 and audit['all_target_defects_included']
assert len(plan)==1970 and len({j['key'] for j in plan})==1970
assert set(Counter((j['defect'],j['repetition']) for j in plan).values())=={5}
assert all(Counter(j['method'] for j in plan)[m]==394 for m in spec['methods'])
assert all(j['k']==read(ROOT/'policies.json')[j['method']]['k'] for j in plan)
assert not any('correct' in r or 'status' in r for r in map(json.loads,(ROOT/'live/online-input.jsonl').read_text().splitlines()))
verify()
save(ROOT/'implementation-check.json',dict(passed=True,utc=utc(),checks=['Python syntax','retry overhead included','cleanup containment','complete target label coverage','unique 1970 jobs','paired complete blocks','development-frozen K','online inputs contain no outcome labels','frozen input and checkpoint fingerprints']))
print('9 preflight checks passed')
