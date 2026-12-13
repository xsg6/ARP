from common import *
import numpy as np
# The prior modules import a same-named common.py. Bind them to their original directory.
sys.path.insert(0,str(SRC))
sys.modules.pop('common',None)
import apostle as ap
def main():
    split=read(SRC/'splits.json')['primary']
    roster={r['id']:r for r in lines(POOL/'roster.jsonl')}
    tok,net=ap.load_model('unixcoder-base')
    def enc(t):return ap.encoder_vector(t,tok,net)
    def tests(b):return [enc(r['source']) for r in read(SRC/'external/test-sources'/(b+'.json'))['tests']]
    history=[];refs={};skips={}
    for b in split['fit_defects']:
        p=POOL/'references'/(b+'.json')
        if not p.exists():skips[b]='no_reference';continue
        query=tests(b)
        if not query:skips[b]='no_test_source';continue
        original='\n'.join(x['original'] for x in roster[b]['regions'])
        fixed='\n'.join(read(p)['replacements'])
        v=enc(original)-enc(fixed)
        if np.linalg.norm(v)<1e-12:skips[b]='zero_vector';continue
        refs[b]=ap.unit(v)
        for i,t in enumerate(query):history.append(dict(id=b+'-'+str(i),candidate_id=b,defect=b,vector=t))
    assert not (set(refs)&set(split['validation_defects']+split['target_defects']))
    data=groups([r for r in lines(ROOT/'historical.jsonl') if r['part']=='target'])
    scores={};support={}
    for b,rr in data.items():
        centers=ap.retrieve(tests(b),history,refs)
        for r in rr:
            inc=read(SRC/'external/apostle'/(r['id']+'.json'))
            scores[r['id']]=ap.score_patch(np.asarray(inc['vector']),inc['flags'],centers)
        support[b]=sum(scores[r['id']] is not None for r in rr)
    save(ROOT/'apostle-scores.json',scores)
    save(ROOT/'apostle-coverage.json',dict(utc=now(),reference_bugs=len(refs),test_vectors=len(history),skips=skips,reference_ids=sorted(refs),threshold=.8,supported=sum(support.values()),total=len(scores),supported_defects=sum(bool(v) for v in support.values()),per_defect=support,valid_at_nonzero_coverage=bool(sum(support.values())),scope='Sensitivity adaptation with privileged fitting-only developer references. Original no-coverage comparison remains reported.'))
if __name__=='__main__':main()
