"""Exploratory taxonomy of frozen development compiler diagnostics, not a policy."""
from pathlib import Path
from collections import Counter, defaultdict
import datetime, hashlib, json, re, sys

ROOT = Path('/home/keyan/TYY/thesis-experiments/live-failure-20261208')
RESEARCH = ROOT.parent/'failure-feedback-20261208'
sys.path.insert(0, str(ROOT/'code'))
from failure_scheduler import format_flags

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def categorize(message):
    s = message.lower()
    if 'cannot find symbol' in s or ('package ' in s and 'does not exist' in s):
        return 'unresolved_symbol_or_package'
    if any(x in s for x in ('incompatible types', 'cannot be applied', 'no suitable method',
                            'no suitable constructor', 'bad operand', 'cannot be converted',
                            'cannot infer type', 'unexpected type', 'type argument')):
        return 'type_or_signature'
    if any(x in s for x in ('already defined', 'has private access', 'has protected access',
                            'cannot override', 'does not override', 'non-static',
                            'unreported exception', 'might not have been initialized',
                            'missing return statement', 'unreachable statement')):
        return 'declaration_access_or_control_flow'
    if any(x in s for x in ('expected', 'illegal start', 'not a statement', 'unclosed',
                            'reached end', 'illegal character', 'orphaned', 'else without',
                            'try without', 'catch without', 'finally without')):
        return 'syntax_or_structure'
    return 'other_javac_diagnostic'

historical = RESEARCH/'historical-feedback.json'
rows = json.loads(historical.read_text())
online_path = ROOT/'online-input.jsonl'
online = {r['id']:r for r in map(json.loads, online_path.read_text().splitlines())}
assert len(rows) == 4828 and len({r['defect'] for r in rows}) == 198
assert all(r['id'] in online for r in rows)
messages, category_candidates, category_defects = Counter(), Counter(), defaultdict(set)
flags_by_status = defaultdict(Counter)
missing, entries = [], []
for r in rows:
    flags = format_flags(online[r['id']]['patch'])
    flags_by_status[r['status']]['total'] += 1
    flags_by_status[r['status']]['format_flagged'] += bool(flags)
    if r['status'] != 'compile_failed':
        continue
    unique = set(r['compiler_messages'])
    categories = sorted({categorize(m) for m in unique})
    messages.update(unique)
    if not unique:
        missing.append(r['id'])
    for category in categories:
        category_candidates[category] += 1
        category_defects[category].add(r['defect'])
    entries.append(dict(id=r['id'], defect=r['defect'], format_flags=flags,
                        diagnostic_count=len(r['compiler_messages']), categories=categories))
result = dict(
    scope='Exploratory post-hoc analysis of the existing 198-defect development pool. No held-out rows or new live outcomes used.',
    created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    source_sha256={str(p):sha(p) for p in (historical, online_path)},
    candidates=len(rows), defects=198, compile_failed=len(entries),
    compile_failed_fraction=len(entries)/len(rows),
    categories=[dict(name=k,candidates=v,defects=len(category_defects[k])) for k,v in category_candidates.most_common()],
    most_common_messages_by_candidate=[dict(message=k,candidates=v) for k,v in messages.most_common(40)],
    status_format_flags={k:dict(v) for k,v in flags_by_status.items()},
    no_parsed_diagnostic_ids=missing, candidate_diagnostics=entries,
    caveats=[
        'A candidate can belong to multiple diagnostic families; family counts must not be summed as disjoint categories.',
        'Messages can be downstream symptoms of an earlier edit; this text taxonomy does not establish root causes.',
        'A format flag is a soft heuristic and does not prove malformed Java or semantic incorrectness.',
        'These findings motivate generation/context experiments; they do not prove that a suggested intervention will improve correct repairs.',
        'No policy, parameters, or budget in the concurrently running frozen live experiment were changed.'])
(ROOT/'analysis/compiler-diagnostic-inventory.json').write_text(json.dumps(result, indent=2)+'\n')
(ROOT/'analysis/compiler-diagnostic-summary.json').write_text(json.dumps(
    {k:v for k,v in result.items() if k not in ('candidate_diagnostics','no_parsed_diagnostic_ids')}, indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('candidate_diagnostics','no_parsed_diagnostic_ids')}))
