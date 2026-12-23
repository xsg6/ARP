"""Replace public defect IDs and ordinal slots with order-preserving study codes."""
import json,gzip,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
def publish():
    raw=(D/'paired.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='ad28c5dc260a9f6fec9b446c266f2a74fe2ccc387577d2d4b0fef5197877fdc9'
    o=json.loads(raw)
    names={b for part in o['folds'].values() for b in part}|{r['defect'] for r in o['held']}
    rename={name:name.split('-')[0]+'-d%03d'%(i+1) for i,name in enumerate(sorted(names))}
    assert [rename[n] for n in sorted(names)]==sorted(rename.values())
    for r in o['held']:r['defect']=rename[r['defect']]
    for r in o['auc']:r[0]=rename[r[0]]
    for k,v in o['folds'].items():o['folds'][k]={rename[b]:row for b,row in v.items()}
    c=o['cold']
    c['eligible']=[rename[b] for b in c['eligible']]
    for b,rows in c['data'].items():
        idx=sorted({i for a,t,y in rows for i in y})
        for z in rows:z[2]=[idx.index(i) for i in z[2]]
    c['data']={rename[b]:row for b,row in c['data'].items()}
    data=(json.dumps(o,separators=(',',':'))+'\n').encode()
    p=D/'public-pairs.json.gz'
    if not p.exists():p.write_bytes(gzip.compress(data,mtime=0))
    assert gzip.decompress(p.read_bytes())==data
    print(hashlib.sha256(data).hexdigest(),p.stat().st_size)
if __name__=='__main__':publish()
