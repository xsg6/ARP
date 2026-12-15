"""Check stage accounting and paired summaries without accessing any Java source."""
from pathlib import Path
import json,hashlib,math
from statistics import mean
D=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def same(x,y):assert math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-10),(x,y)
s=read(D/'summary.json')
assert sha(D/'stages.py')==s['script'] and sha(D/'PLAN.md')==s['plan']
assert sha(D.parent/'d4/summary.json')==s['d4']
prior=read(D.parent/'d4/summary.json')
def verify_stats(v,tab):
    assert len(v)==tab['bugs']
    for x,y in [('n','candidates'),('n_test','test_count'),('n_retry','retry_count')]:assert sum(r[x] for r in v)==tab[y]
    for f in ['parts','compile_failed']:
        for i in range(6):same(sum(r[f][i] for r in v),tab[f][i])
    for kind in ['full','lower']:
        same(sum(r[kind] for r in v),tab[kind]['seconds'])
        bias=[r['pred']-r[kind] for r in v if r['n']]
        assert sum(x>0 for x in bias)==tab[kind]['over'] and len(bias)==tab['nonempty']
        if bias:same(mean(map(abs,bias)),tab[kind]['mae'])
for m,v in s['models'].items():
    f=D/(m+'.json');fp=D.parent/'d4'/f.name
    assert sha(f)==v['sha256'] and sha(fp)==prior['models'][m]['sha256']
    rows=read(f);old=read(fp)
    assert len(rows)==70 and rows.keys()==old.keys()
    for bug,r in rows.items():
        assert r['n']==old[bug]['n']
        same(sum(r['parts']),r['full']);same(sum(r['parts'][:3]),r['lower'])
        same(r['full'],old[bug]['actual']);same(r['pred'],old[bug]['raw'])
        same(sum(r['compile_failed']),old[bug]['compile'][2])
        for a,u in r['arms'].items():
            prev=old[bug]['orders'][a]
            assert u['lower'][0]==u['full'][0]==prev['rank']
            same(u['prep'],prev['prep'])
            for j,b in enumerate(['180','600'],1):
                assert u['lower'][j]>=u['full'][j]==prev['budgets'][b][2]
                assert u['lower'][j+2]<=u['full'][j+2]
                same(u['full'][j+2],prev['budgets'][b][4])
    verify_stats(list(rows.values()),v['all'])
    for proj,t in v['projects'].items():verify_stats([r for b,r in rows.items() if b.split('-')[0]==proj],t)
    for arm,t in v['arms'].items():
        vals=[r['arms'][arm] for r in rows.values()]
        ranks=[u['full'][0] for u in vals if u['full'][0]]
        assert len(ranks)==t['positive'] and ranks.count(1)==t['top1']
        same(mean(1/r for r in ranks),t['mrr']);same(mean(r['prep'] for r in vals)*1e3,t['prep_ms'])
        for kind in ['full','lower']:
            for j,b in enumerate([180,600]):
                assert sum(u[kind][j+1] for u in vals)==t[kind]['hits'][j]
                same(mean(u[kind][j+3] for u in vals),t[kind]['mean_capped'][j])
                assert sum(r[kind]+r['arms'][arm]['prep']>b for r in rows.values())==t[kind]['pools_exceeding'][j]
        miss=t['misses'];ids=prior['models'][m]['budgets'][arm]['180']['new_misses']
        assert sorted(ids)==sorted(miss['bugs'])
        for bug in ids:
            r=rows[bug];phase,share=miss['bugs'][bug]
            same(max(r['parts'][:3]),r['parts'][s['fields'].index(phase)])
            same(max(r['parts'][:3])/r['full'],share)
        verify_stats([rows[k] for k in ids],miss['stats'])
        if ids:
            assert miss['omit']==max(ids,key=lambda k:rows[k]['full'])
            verify_stats([rows[k] for k in ids if k!=miss['omit']],miss['robust'])
    print(m,'OK',len(rows),'defects',v['all']['candidates'],'candidates')
print(sha(D/'summary.json'))
