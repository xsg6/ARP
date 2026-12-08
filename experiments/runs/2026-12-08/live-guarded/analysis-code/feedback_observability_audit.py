"""Post-run availability audit of finer validation feedback; no policy changes."""
from pathlib import Path
from collections import Counter,defaultdict
import datetime,hashlib,json,re

BASE=Path('/home/keyan/TYY/thesis-experiments');ROOT=BASE/'live-guarded-20261208'
assert (ROOT/'complete.json').exists()
def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
records=[]
valid_keys={read(p)['key'] for p in (ROOT/'jobs').glob('*.json')}
for path in sorted((ROOT/'events').glob('*.jsonl')):
    if path.stem not in valid_keys:continue
    for e in map(json.loads,path.read_text().splitlines()):
        if e.get('event')!='candidate_end' or e['status'] not in ('compile_failed','tests_failed'):continue
        folder=next((ROOT/'logs'/path.stem).glob('*-'+e['id']))
        log=folder/('compile.log' if e['status']=='compile_failed' else 'test.log')
        text=log.read_text(errors='replace');messages=[];tests=[];count=None
        if e['status']=='compile_failed':
            messages=re.findall(r':\d+: error: ([^\r\n]+)',text)
            category=[]
            for message in messages:
                if 'cannot find symbol' in message:category.append('unresolved_symbol')
                elif any(s in message for s in ('incompatible types','cannot be applied','no suitable method','non-static','has private access')):category.append('type_or_call_or_access')
                elif any(s in message for s in ('expected','not a statement','illegal start','unclosed','reached end of file')):category.append('syntax')
                else:category.append('other_diagnostic')
        else:
            counts=re.findall(r'Failing tests:\s*(\d+)',text);count=int(counts[-1]) if counts else None
            tests=re.findall(r'^\s*-\s+([^\r\n]+::[^\r\n]+)\s*$',text,re.M)
            category=[]
        records.append(dict(job=path.stem,id=e['id'],status=e['status'],log=str(log.relative_to(ROOT)),log_sha256=sha(log),
            compiler_messages=messages,heuristic_categories=sorted(set(category)),failure_count=count,failed_test_ids=tests,
            complete_failure_list=count==len(tests) if count is not None else None))
compile_rows=[r for r in records if r['status']=='compile_failed'];test_rows=[r for r in records if r['status']=='tests_failed']
expected_failures=sum(r['status'] in ('compile_failed','tests_failed') for r in read(ROOT/'analysis/candidate-outcomes.json'))
assert len(records)==expected_failures, 'Feedback extraction must cover all completed failure events'
manifest=BASE/'redesign-20261207/pool-v2/manifest.jsonl'
dev=[r for r in map(json.loads,manifest.read_text().splitlines()) if r['split']!='test'];format_rows=[]
for r in dev:
    markers=[]
    if '```' in r['patch']:markers.append('markdown_fence')
    try:
        obj=json.loads(r['patch'])
        if isinstance(obj,dict) and {'file','replacement'}<=set(obj):markers.append('json_patch_wrapper')
    except (ValueError,TypeError):pass
    if markers:format_rows.append(dict(id=r['id'],defect=r['defect'],markers=markers,status=r['status'],known_correct=r['correct'],patch=r['patch']))
result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Post-run development-only observability diagnostic. No new scheduler, filtered repair count, or novel-method claim.',
    live_completed_failure_events=len(records),unique_failed_candidate_ids=len({r['id'] for r in records}),
    compile_events=len(compile_rows),compile_events_with_error_messages=sum(bool(r['compiler_messages']) for r in compile_rows),
    compile_category_event_counts=dict(Counter(c for r in compile_rows for c in r['heuristic_categories'])),
    test_failure_events=len(test_rows),test_failure_events_with_complete_names=sum(r['complete_failure_list'] is True for r in test_rows),
    historical_dev_candidates=len(dev),format_marker_candidates=len(format_rows),format_markers_by_status=dict(Counter(r['status'] for r in format_rows)),
    limitations=[
        'Compiler categories are transparent regex heuristics, not an oracle for semantic causes. A candidate may have multiple categories.',
        'A list of failing tests is not the complete patch-by-test execution matrix or a verified buggy-program baseline required for a faithful SeAPR replication.',
        'Only selected, completed validation events are represented. Unselected candidates and censored jobs are not filled in.',
        'Repeated candidates across arms and budgets are not independent observations.',
        'Format markers are an audit flag, not a proven safe filter. Parsing a replacement changes the candidate and requires fresh validation; no correction or exclusion is applied here.',
        'Any future filter must report correct-patch false rejections, preprocessing overhead, and comparison with a simple format/syntax baseline.'
    ],events=records,format_candidates=format_rows,manifest_sha256=sha(manifest),
    related_work=[dict(name='SeAPR',url='https://arxiv.org/abs/2104.04611',relevance='Patch-execution feedback for adaptive prioritization is prior work.'),
        dict(name='AccPR',url='https://xgdsmileboy.github.io/files/paper/fse21-src.pdf',relevance='Neural representations and adaptive failure-neighbor filtering are prior work.'),
        dict(name='RePair',url='https://aclanthology.org/2024.findings-acl.973/',relevance='Process feedback for iterative repair-policy optimization is prior work; it is a different setting from this fixed-pool scheduler.')])
(ROOT/'analysis/feedback-observability.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('events','format_candidates','limitations','related_work')}))
