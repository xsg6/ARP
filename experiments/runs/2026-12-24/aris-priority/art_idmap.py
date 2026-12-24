"""Build a private nested-membership map over the prior development order."""
import json,re
from collections import Counter
from art_manifest import ROOT,DEV,SUB,BENCH,args,inputs,sha,identifiers

def main():
    files,_,dev=inputs(args())
    check=json.loads((ROOT/'art-manifest-check.json').read_bytes())
    old=(ROOT/'art-manifest.json').read_bytes()
    assert check['report_sha256']==sha(old)=='93c3fdb7079585b91f405d8ac83cbb91db784011cebb998b5299128b6c1916d8'
    ref=json.loads(old)
    assert {k:sha(v) for k,v in files.items()}==ref['member_pins']
    bench=identifiers(files[BENCH])
    other=[s.decode() for s in re.findall(rb'(?m)^[ \t]*"([A-Za-z]+-\d+)"\s*:\s*\{',files[BENCH])]
    subset=set(files[SUB].decode().splitlines())
    matches=files[SUB].decode().split()
    assert set(other)==bench and set(matches)==subset and subset<=bench
    rows=sorted(dev)
    groups=''.join('2' if k in subset else '1' if k in bench else '0' for k in rows)
    assert groups==''.join(str(other.count(k)+matches.count(k)) for k in rows)
    assert Counter(groups)=={'2':21,'1':22,'0':27}
    doc=dict(order=sha('\n'.join(rows).encode()),seal=DEV,groups=groups)
    data=(json.dumps(doc,sort_keys=True,separators=(',',':'))+'\n').encode()
    p=ROOT/'art-order.local'
    if not p.exists():
        with p.open('xb') as f:f.write(data)
    assert p.read_bytes()==data
    print('verified',len(rows),sha(data))

if __name__=='__main__':
    if not __debug__:raise SystemExit('checks required')
    main()
