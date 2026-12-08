from common import *
import numpy as np
from scipy.spatial.distance import cosine
from features import encoder_vector,load_model
import gc,torch
from metrics import evaluate,retention

def unit(v):
    v=np.asarray(v)
    return v/max(np.linalg.norm(v),1e-12)

def patch_parts(row):
    item=read(BASE/'full-suite-combined/candidate-spool'/(row['id']+'.json'))
    return '\n'.join(x['original'] for x in item['regions']),'\n'.join(item['replacements'])

def vector_patch(row,tok,net):
    before,after=patch_parts(row);a=encoder_vector(before,tok,net);b=encoder_vector(after,tok,net)
    distance=np.linalg.norm(b-a)
    return unit(a-b),dict(large_change=len(before)+len(after)>700,semantic_change=distance/(1+distance)>.2)

def score_patch(vector,flags,centers):
    if not centers:return None
    # Official method 2 returns one mean center for one query test, or sums weighted centers for multiple tests.
    center=np.asarray(centers).sum(0)
    if np.linalg.norm(center)<1e-12 or np.linalg.norm(vector)<1e-12:return None
    d=float(cosine(vector,center));score=1/(1+d)
    if flags['large_change']:score*=.55
    if flags['semantic_change']:score*=.95
    return score

def retrieve(query,history,ref_vectors):
    groups=[]
    for q in query:
        scored=sorted([(1/(1+np.linalg.norm(unit(q)-unit(h['vector']))),h) for h in history],key=lambda x:(-x[0],x[1]['id']))[:5]
        selected=[x for x in scored if x[0]>=.8]
        if selected:groups.append(selected)
    if not groups:return []
    if len(groups)==1:return [np.mean([ref_vectors[h['candidate_id']] for _,h in groups[0]],axis=0)]
    centers=[]
    for group in groups:
        weights=np.array([max(0,s-.8) for s,_ in group]);weights=weights/weights.sum() if weights.sum()>0 else np.ones(len(weights))/len(weights)
        centers.append(sum(w*ref_vectors[h['candidate_id']] for w,(_,h) in zip(weights,group)))
    return centers

def live_scores(records, tok,net):
    library=read(ROOT/'external/apostle/library.json')
    ref={k:np.asarray(v) for k,v in library['reference_vectors'].items()}
    tests=read(ROOT/'external/test-sources'/(records[0]['defect']+'.json'))['tests']
    queries=[encoder_vector(t['source'],tok,net) for t in tests]
    centers=retrieve(queries,library['history'],ref)
    values=[]
    for row in records:
        vec,flags=vector_patch(row,tok,net);values.append(score_patch(vec,flags,centers))
    return np.array([np.nan if x is None else x for x in values])

if __name__=='__main__':
    verify();placement=choose_gpu(2500);torch.set_num_threads(2)
    folder=ROOT/'external/apostle';folder.mkdir(exist_ok=True)
    data=rows();split=read(ROOT/'splits.json')['primary'];tok,net=load_model('unixcoder-base')
    vector_cache={};patch_vectors={};flags={}
    # Cache all embeddings by input text; candidates never access any target correctness label.
    for r in data:
        path=folder/(r['id']+'.json')
        if path.exists():
            d=read(path);patch_vectors[r['id']]=np.asarray(d['vector']);flags[r['id']]=d['flags'];continue
        before,after=patch_parts(r)
        for text in (before,after):
            key=hashlib.sha256(text.encode()).hexdigest()
            if key not in vector_cache:vector_cache[key]=encoder_vector(text,tok,net)
        a,b=[vector_cache[hashlib.sha256(t.encode()).hexdigest()] for t in (before,after)]
        distance=np.linalg.norm(b-a);patch_vectors[r['id']]=unit(a-b)
        flags[r['id']]=dict(large_change=len(before)+len(after)>700,semantic_change=distance/(1+distance)>.2)
        save(path,dict(vector=patch_vectors[r['id']],flags=flags[r['id']]))
    tests={};history=[];refs={}
    for bug in sorted({r['defect'] for r in data}):
        test=read(ROOT/'external/test-sources'/(bug+'.json'))
        tests[bug]=[encoder_vector(t['source'],tok,net) for t in test['tests']]
    for r in data:
        if r['defect'] in split['fit_defects'] and r['correct']==1:
            refs[r['id']]=patch_vectors[r['id']]
            for j,v in enumerate(tests[r['defect']]):
                history.append(dict(id=r['id']+'-'+str(j),candidate_id=r['id'],defect=r['defect'],vector=v))
    assert refs and history
    save(folder/'library.json',dict(history=history,reference_vectors=refs,reference_scope='Only known-correct candidates from primary fitting defects; same correctness-label access as supervised scorers. No target official patches.'))
    scores=[]
    for r in data:
        # Fitting-query self retrieval is excluded too, although only validation/target are evaluated.
        restricted=[h for h in history if h['defect']!=r['defect']]
        centers=retrieve(tests[r['defect']],restricted,refs)
        score=score_patch(patch_vectors[r['id']],flags[r['id']],centers)
        scores.append(np.nan if score is None else score)
    scores=np.asarray(scores);atomic_npz(folder/'scores.npz',ids=np.array([r['id'] for r in data]),scores=scores)
    stats,details=evaluate(data,scores,split['target_defects'])
    save(folder/'summary.json',dict(method='APOSTLE same-pool UniXcoder adaptation',metrics=stats,per_defect=details,retention=retention(data,scores,split),supported=int(np.isfinite(scores).sum()),reference_candidates=len(refs),reference_tests=len(history),placement=placement,
        deviations=['Historical developer patch library replaced by fitting-only known-correct candidate library for equal label access.',
                    'UniXcoder for both patch and failing-test encodings, an upstream-supported model variant.',
                    'Separate intended size and semantic penalty flags; upstream UniXcoder branch conflates these flags.',
                    'Undefined zero vectors or missing related tests retained with generation-score fallback; never dropped.']))
    print(json.dumps(dict(apostle_completed=True,supported=int(np.isfinite(scores).sum()))),flush=True)
