from common import *
from collections import Counter,defaultdict
import shutil,sys
prior=BASE/'redesign-20261207';pool=prior/'pool-v2/manifest.jsonl'
assert not (ROOT/'protocol.json').exists()
shutil.copy2(pool,ROOT/'manifest.jsonl');data=rows()
dev=sorted({r['defect'] for r in data if r['split']!='test'})
# Predetermined grouped holdout search uses development labels only.
chosen=None
for trial in range(100):
 order=sorted(dev,key=lambda d:hashlib.sha256(f'chapter3-split-57-{trial}:{d}'.encode()).hexdigest())
 val=set(order[:40]);fit=set(order[40:])
 groups=[{'0':0,'1':0} for _ in range(2)]
 for r in data:
  if r['status']=='passed' and r['correct'] in (0,1) and r['defect'] in set(dev):groups[int(r['defect'] in val)][str(r['correct'])]+=1
 if all(min(g.values())>=2 for g in groups):chosen=(trial,fit,val,groups);break
assert chosen,'Cannot construct disjoint development fitting and early-stop sets with both classes'
trial,fit,val,counts=chosen
save(ROOT/'split.json',dict(seed=57,trial=trial,fit_defects=sorted(fit),validation_defects=sorted(val),target_defects=sorted({r['defect'] for r in data if r['split']=='test'}),training_domain='Only test-passing candidates with known labels',passing_known_counts={'fit':counts[0],'validation':counts[1]},selection='First SHA-sorted 158/40 defect split with at least two examples of each class in both training and validation; no target labels inspected.'))
variants=['diff','edit_small','edit_large','large','fusion','mean','last','no_rank','equal_edit_large','equal_fusion']
protocol=dict(created_utc=utc(),scope='Exploratory matched-pool chapter 3 supplement; previously inspected target projects are not an untouched confirmation set.',
 source_doc_blob='9ae4fbe979b9b76aa4716518fbdeeb80ded730fe',candidate_count=9321,defect_count=395,
 manifest_sha256=sha(ROOT/'manifest.jsonl'),cache=str(prior/'features-batched.npz'),cache_metadata=read(prior/'features-batched.npz.json'),
 stages=['matched_existing_Base_cache_ablation','verified_Instruct_and_DeepSeek_download','fresh_Instruct_feature_and_entropy_extraction','Instruct_source_pooling_projection_ablation','matched_projected_Qwen_vs_DeepSeek'],
 variants=variants,seeds=[11,23,37,53,71],top_k=[1,3,5,10,20,30,50],retention_targets=[.90,.95,.99],
 training=dict(attention_width=64,hidden_width=512,dropout=.2,learning_rate=.001,weight_decay=.0001,batch_size=64,epochs=100,patience=10,rank_weight=.5,rank_margin=.2),
 projection=dict(kind='Frozen Gaussian random projection, not fitted to target features or labels',width_per_component=256,seed=991,head_input_width=768,inactive_small_component='Zero-filled slot retained for equal head width; active versus total parameter counts recorded.'),
 selection='Same defect split, seeds, training and early-stop objective for all variants. Unknown labels excluded from fitting only, retained in full-pool ranking. No variant selected using targets.',
 feature_policy='Fresh decoder states use the same candidate replacement strings without added region headers, own tokenizer, ten floor-relative positions, 2048 total tokens. Empty replacements have zero decoder states and remain in the pool. Unsupported long patches remain flagged and use generation-score ordering after supported candidates.',
 entropy='Qwen 7B adapted causal entropy delta = mean original-code NLL minus mean patched-code NLL under an identical context token prefix; includes explicit empty-code EOS convention. Not native InCoder infilling replication.',
 timing='Training and cached-head inference measured separately. Fresh model load and feature/entropy extraction recorded by model and defect. These costs do not constitute cold end-to-end validation timing.',
 limitations=['Original thesis candidate pool/logs are unavailable; this is the reconstructed 9321-candidate pool, not the historical 19750 draws or 8394 validation runs.',
  'Existing cache models are Qwen Base. The Base results remain separate from fresh Instruct results.',
  'Only 50 development test-passing candidates have resolved labels, including seven known overfitting examples; report exact fitting/validation counts and uncertainty.',
  'Native entropy, PRISM, PrevaRank and real cold-budget validation require separate audited adapters and are not counted as launched by this pipeline.'])
save(ROOT/'protocol.json',protocol)
for folder in ['logs','results','features','checkpoints','publication']:(ROOT/folder).mkdir(exist_ok=True)
old=BASE/'redesign-20261207/code/redesign_scorer.py';s=old.read_text()
s=s.replace('"edit_small":[0]', '"edit_small":[0], "edit_large":[1]')
assert '"edit_large":[1]' in s
(ROOT/'scorer.py').write_text(s)
save(ROOT/'dataset-audit.json',dict(candidates=len(data),defects=len({r['defect'] for r in data}),counts=[dict(split=split,status=status,correct=label,count=n) for (split,status,label),n in Counter((r['split'],r['status'],str(r['correct'])) for r in data).items()],original_scorer_sha256=sha(old)))
save(ROOT/'ods-source-provenance.json',dict(jar_sha256=sha(Path('/home/keyan/TYY/tools/ods-coming/coming-5.2.0-jar-with-dependencies.jar')),adapter_sha256=sha(BASE/'full-analysis-code/ods.py'),application_sha256=sha(BASE/'full-analysis-code/full_suite.py')))
for p in ROOT.glob('*.py'):compile(p.read_bytes(),str(p),'exec')
names=[p.name for p in ROOT.glob('*.py')]+['protocol.json','split.json','manifest.jsonl','dataset-audit.json','gap-review.json','ods-source-provenance.json']
names += [str(p.relative_to(ROOT)) for p in (ROOT/'source').glob('*modelscope.json')]
save(ROOT/'frozen.json',dict(utc=utc(),files={n:sha(ROOT/n) for n in sorted(names)}))
small=[n for n in names if n!='manifest.jsonl']+['frozen.json','source/source-manifest.json']
save(ROOT/'publication/preregistration-files.json',[dict(path=n,content=(ROOT/n).read_bytes().decode('utf-8')) for n in small])
print(json.dumps({'prepared':True,'variants':len(variants),'seeds':5,'split_counts':counts,'train_defects':len(fit),'validation_defects':len(val)}))
