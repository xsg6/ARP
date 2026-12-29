"""G243. Share commitments to fold permissions and complete static orders only."""
from hashlib import sha256
import json,re
import G241_MODEL as model
if not __debug__:raise RuntimeError('assertions required')
def stamp(x):
    v=json.dumps(x,allow_nan=False,ensure_ascii=True,sort_keys=True,separators=(',',':')).encode('ascii')
    return sha256(b'G243/v1\n'+v).hexdigest()
def capture(folds,predictions):
    commitments=[]
    for d,held,test,allow,conflict,excluded in folds:
        entries=[]
        assert test and sorted(allow+conflict+excluded)==list(range(488))
        for i in test:
            v=predictions[d][i];n=len(v['P'])
            assert all(sorted(v[t])==list(range(n))for t in model.TARGETS)
            entries.append([v[t]for t in model.TARGETS])
        commitments.append([stamp([d,held,test,allow]),stamp(entries)])
    validate(commitments)
    return commitments
def validate(commitments):
    assert len(commitments)==len(set(c for c,v in commitments))==19
    assert all(len(row)==2 and all(re.fullmatch('[0-9a-f]{64}',t)for t in row)for row in commitments)
def matches(folds,predictions,old):
    validate(old)
    flags=[]
    for (permit,pred),(a,b)in zip(capture(folds,predictions),old,strict=True):
        flags.append(permit==a)
        if permit==a:assert pred==b
    return flags
