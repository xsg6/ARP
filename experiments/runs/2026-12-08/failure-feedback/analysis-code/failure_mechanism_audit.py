"""Post-replay activation and compiler-transfer diagnostic; no policy changes."""
from pathlib import Path
from collections import defaultdict,Counter
import gzip,json,hashlib,datetime,sys
import numpy as np
BASE=Path('/home/keyan/TYY/thesis-experiments');ROOT=BASE/'failure-feedback-20261208'
sys.path.insert(0,str(ROOT/'code'))
from failure_scheduler import patch_lines,format_flags
def read(p):return json.loads(p.read_text())
assert read(ROOT/'complete.json')['replay_jobs']==5544
with gzip.open(ROOT/'results/all-traces.jsonl.gz','rt') as f:traces=[json.loads(s) for s in f]
lookup={(r['policy'],r['budget'],r['defect']):r for r in traces};protocol=read(ROOT/'protocol.json');activation=[]
for policy in protocol['policies']:
    for budget in protocol['budgets']:
        rows=[r for r in traces if r['policy']==policy and r['budget']==budget]
        updates=[step['feedback_update'] for r in rows for step in r['steps'] if 'feedback_update' in step]
        progress=[u for u in updates if u['quality']=='progress'];local=[u for u in updates if u['local_error_lines']]
        changed=0;changed_returns=0
        for row in rows:
            other=lookup['format_feedback',budget,row['defect']]
            a=[s['id'] for s in row['steps']];b=[s['id'] for s in other['steps']]
            changed+=any(x!=y for x,y in zip(a,b));changed_returns+=row['returned_id']!=other['returned_id']
        activation.append(dict(policy=policy,budget=budget,completed_observations=len(updates),progress_events=len(progress),
            unique_progress_candidates=len({u['id'] for u in progress}),local_compile_anchor_events=len(local),
            local_compile_events_affecting_remaining=sum(u['affected_candidates']>0 for u in local),
            changed_order_prefixes_vs_format_feedback=changed,changed_returned_candidates_vs_format_feedback=changed_returns))
rows=[r for r in map(json.loads,(BASE/'redesign-20261207/pool-v2/manifest.jsonl').read_text().splitlines()) if r['split']!='test'];bybug=defaultdict(list)
for r in rows:bybug[r['defect']].append(r)
feedback={r['id']:r for r in read(ROOT/'historical-feedback.json')};pairs=[];targets=set();false_correct=set();source_count=0;source_anchors=0;perbug=[]
for bug,rs in bybug.items():
    before=len(pairs);lines={r['id']:patch_lines(r['patch']) for r in rs}
    for source in rs:
        if source['status']!='compile_failed':continue
        source_count+=1;anchors=set(feedback[source['id']].get('local_error_lines',[]));source_anchors+=bool(anchors)
        if not anchors:continue
        for target in rs:
            if source['id']==target['id'] or not (anchors&lines[target['id']]):continue
            pairs.append(dict(source=source['id'],target=target['id'],defect=bug,target_status=target['status'],target_correct=target['correct']))
            targets.add(target['id'])
            if target['correct']==1:false_correct.add(target['id'])
    local=pairs[before:]
    if local:perbug.append(dict(defect=bug,edges=len(local),compile_failure_fraction=sum(r['target_status']=='compile_failed' for r in local)/len(local)))
flags=[r for r in rows if format_flags(r['patch'])]
result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Post-replay exploratory diagnostics. All parameters and live arms remain frozen.',
    policy_activation=activation,
    retrospective_compile_transfer=dict(source_compile_failures=source_count,sources_with_patch_local_error_anchor=source_anchors,
        directed_edges=len(pairs),unique_target_candidates=len(targets),target_status_edge_counts=dict(Counter(r['target_status'] for r in pairs)),
        known_correct_targets=sorted(false_correct),defects_with_edges=len(perbug),
        macro_defect_compile_failure_fraction=float(np.mean([r['compile_failure_fraction'] for r in perbug])) if perbug else None,
        per_defect=perbug,edges=pairs),
    format_flags=dict(candidates=len(flags),statuses=dict(Counter(r['status'] for r in flags)),known_correct=sum(r['correct']==1 for r in flags),ids=[r['id'] for r in flags]),
    limitations=['Transfer edges are retrospective associations on inspected development candidates; correlated edges and repeated budgets are not independent samples.',
        'Source-local line identity does not prove the same compiler outcome in another candidate context. Correct candidates can share such lines; no hard pruning is justified.',
        'Local compilation feedback changes both the affinity function (binary line match versus semantic kernel) and its support. This study does not separately identify a pure localization effect.',
        'Progress on original failing tests is prior-art intermediate quality, not semantic correctness; compilation/test outcomes of unselected candidates are never passed to a live scheduler.',
        'Identical targeted source regions across candidates are not a verified full AST modification matrix. This is not claimed as a faithful SeAPR implementation.'])
(ROOT/'mechanism-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(dict(typed_activation=[r for r in activation if r['policy']=='format_typed'],compile_transfer={k:v for k,v in result['retrospective_compile_transfer'].items() if k not in ['edges','per_defect','known_correct_targets']},known_correct_transfer_targets=len(false_correct),format_flags=result['format_flags']['candidates'])))
