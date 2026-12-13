from common import *
import csv,importlib.metadata as md
assert not (ROOT/'frozen.json').exists()
split=read(SRC/'splits.json')['primary']
parts={d:g for g in ['fit','validation','target'] for d in split[g+'_defects']}
assert len(parts)==sum(len(split[g+'_defects']) for g in ['fit','validation','target'])==395
raw=ROOT/'2274_ori.jsonl';b=raw.read_bytes()
assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()=='35af326eaab27b6e8f09589f4d02d7aa418b1528'
ex=lines(raw);assert len(ex)==2274
assert all(x['label']==1 for x in ex if x['patch_info']['patch_tool']=='Developer')
assert collections.Counter(x['label'] for x in ex if x['patch_info']['patch_tool']=='3sFix')=={1:1,0:65}
old=[]
for d in lines(SRC/'manifest.jsonl'):
    row={k:d[k] for k in ['id','defect','original','patch','gen_score','status','seconds','correct','label_basis']}
    row.update(part=parts[d['defect']],source='existing',window=change(d['buggy_context'],d['patched_context']))
    old.append(row)
assert len(old)==9321 and len({r['id'] for r in old})==len(old)
jsonl(ROOT/'historical.jsonl',old)
pub=[];excluded=collections.Counter()
for i,d in enumerate(ex):
    info=d['patch_info'];key=info['project']+'-'+str(int(info['bug_id']))
    if key not in parts:excluded['outside_existing_split']+=1;continue
    pub.append(dict(id='public-'+str(i),defect=key,part=parts[key],correct=int(d['label']),source=info['patch_tool'],window=change(d['buggy_code'],d['fixed_code']),status='passed'))
# Exclude collisions without using held-out labels. Per-part conflicts are then removed.
labels=[r for r in old if r['status']=='passed' and r['correct'] in [0,1]]
protected={s:{semantic_id(r) for r in old+pub if r['part']==s} for s in ['validation','target']}
sem=[];counts={}
for part in ['fit','validation','target']:
    block=[x for x in labels+pub if x['part']==part]
    index=collections.defaultdict(list)
    deny=set()
    if part=='fit':deny=protected['validation']|protected['target']
    if part=='validation':deny=protected['target']
    for row in block:
        sig=semantic_id(row)
        if sig in deny:excluded['heldout_overlap']+=1;continue
        if row['window'][0]==row['window'][1]:excluded['no_token_change']+=1;continue
        index[sig].append(row)
    for sig,rr in sorted(index.items()):
        if len({x['correct'] for x in rr})!=1:excluded['conflict']+=len(rr);continue
        if len({x['defect'] for x in rr})>1:excluded['ambiguous_defect']+=len(rr);continue
        rr.sort(key=lambda x:(x['source']!='existing',x['source'].lower() in ['developer','dev'],x['id']))
        excluded['duplicates']+=len(rr)-1;sem.append(rr[0])
    counts[part]={}
    for ablation in ['all','no_developer','existing']:
        rr=[x for x in sem if x['part']==part and (ablation=='all' or (ablation=='no_developer' and x['source'].lower() not in ['developer','dev']) or (ablation=='existing' and x['source']=='existing'))]
        counts[part][ablation]=dict(rows=len(rr),defects=len(groups(rr)),classes=dict(collections.Counter(x['correct'] for x in rr)),pairable=sum(len({x['correct'] for x in bb})==2 for bb in groups(rr).values()))
jsonl(ROOT/'semantic.jsonl',sem)
for g in ['validation','target']:
    assert not ({semantic_id(r) for r in sem if r['part']=='fit'} & protected[g])
assert not ({x['defect'] for x in sem if x['part']=='fit'} & set(split['target_defects']+split['validation_defects']))
fresh=[];meta=HOME/'tools/defects4j/framework/projects'
for project in ['Csv','Codec','Gson','JacksonCore']:
    with (meta/project/'active-bugs.csv').open() as f:
        for v in list(csv.reader(f))[1:]:
            defect=project+'-'+v[0];assert defect not in parts
            fresh.append(dict(id=defect,project=project,bug=v[0],split='external_transfer',buggy_revision=v[1],fixed_revision=v[2],metadata=str(meta/project),executable='defects4j',harness='2.0.1/java8'))
assert len(fresh)==78 and len(set(x['id'] for x in fresh))==78
fresh.sort(key=lambda r:digest('20261213:'+r['id']));save(ROOT/'new-cohort.json',fresh)
audit=dict(utc=now(),source='https://github.com/iSEngLab/ComPass/blob/main/Data/2274_ori.jsonl',source_rows=len(ex),source_sha256=sha(raw),label_check='Developer rows positive; 3sFix 1 correct / 65 overfitting as reported in Table 2, https://arxiv.org/html/2602.07561v2. Imported labels, no new human adjudication.',public_by_partition=dict(collections.Counter(r['part'] for r in pub)),semantic_dedup=counts,exclusions=excluded,training_overlap_defects=0,training_overlap_normalized_windows=0,transfer_projects=dict(collections.Counter(x['project'] for x in fresh)),target_candidates=sum(x['part']=='target' for x in old),current_timing_snapshot=read(OLD/'status.json'))
save(ROOT/'audit.json',audit)
save(ROOT/'protocol.json',dict(frozen_utc=now(),seed_list=SEEDS,arms=ARMS,primary_budget_seconds=600,sensitivity_seconds=[180,1800],model=MODEL,generators=GEN,draws_per_generator_defect=20,temperature=.8,top_p=.95,max_new_tokens=384,max_prompt_tokens=4096,
    data='Fixed 158/40/197 development fit/validation/target defects, augmented semantic labels only for matching fit IDs. All four transfer projects excluded from fit and development. Previously inspected target is exploratory. New projects do not establish post-training chronology.',
    semantic='Frozen decoder on lexical edit window plus 16 tokens per side, original window in prefix. 1 last/10 mean/10 learned attention. Five seeds. Existing-only and no-developer sensitivity runs. Separate test-passing predictor and log-time regression. Unknown semantics excluded from training and kept in ranks.',
    gate='Top two light-score relative gap <= median across validation defects, at most 5 highest-ranked candidates. Unqueried candidates use same neutral semantic multiplier. Cost-aware variants divide by predicted validation seconds. No actual validation outcomes available to scheduler.',
    outcomes='Known-correct validated within 600s per defect, marginal paired differences and defect bootstrap CIs. Also report unknown passing outcomes, validation and call counts, timeouts, first-known-correct time post hoc. Never stop on oracle. Historical replay and prospective cold/warm live results separate.',
    timing='Already generated candidate pool outside validation budget. Live 600s capped, fresh checkout/compile/test, 180s per candidate. Resident excludes one-time model load, reported separately. 180/1800s sensitivity via replay. Reuse one trace for model-free arms across deployment modes. Cold worker includes model initialization. Same task boundaries for each arm.',
    transfer='All active Csv, Codec, Gson and JacksonCore defects. Paired Qwen/DeepSeek native chat templates, identical textual localized repair prompts, sample budgets and parser. D4J localization from source hunks only. Green exact reference after common indentation removal is a conservative known positive, other passing candidates unknown. Record all failures, empty pools and both environment controls.',
    external='Prior same-pool ODS and ComPass ranking only. APOSTLE sensitivity uses all available fitting-only developer fixes with failing tests, immutable 0.8 threshold, explicit finite coverage. No cross-paper superiority claim.',
    scope='One real-time trial per method/defect/deployment for both new generators and prior 197 targets. Existing cold trial continues. New live trial delayed until earlier timing exits to reduce interference. Replay draws use actual recorded per-candidate costs; they are not live timing.'))
paths=list(ROOT.glob('*.py'))+list(ROOT.glob('*.sh'))+[ROOT/n for n in ['protocol.json','audit.json','new-cohort.json','historical.jsonl','semantic.jsonl','2274_ori.jsonl']]
paths += [SRC/'manifest.jsonl',SRC/'splits.json',BASE/'full-analysis-code/full_suite.py',BASE/'full-analysis-code/public_pilot.py',SRC/'apostle.py',SRC/'features.py']
paths += [HOME/'models'/model/'download-manifest.json' for model in [MODEL]+GEN]
save(ROOT/'versions.json',{x:md.version(x) for x in ['torch','transformers','numpy','scikit-learn','accelerate']})
save(ROOT/'frozen.json',dict(files={str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p):sha(p) for p in paths}))
print(render(audit))
