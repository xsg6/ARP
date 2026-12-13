"""Recompute headline results from exported defect-level records. Standard library only."""
import argparse,collections,csv,json,math
from pathlib import Path

def check(directory):
    def table(file):
        with (directory/file).open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
    scope=json.loads((directory/'scope.json').read_text(encoding='utf-8'))['full']
    per=collections.defaultdict(dict)
    for row in table('defects.csv'):
        name,b=row['method'],row['defect']
        assert b not in per[name]
        r=list(map(int,row['ranks'].split()))
        assert r==sorted(set(r)) and all(1<=v<=int(row['n']) for v in r)
        row['ranks']=r
        row['rr']=1/r[0] if r else 0.
        assert int(row['hit180'])<=int(row['hit600'])<=int(row['hit1800'])
        per[name][b]=row
    assert set(per)=={k for k,v in scope['arms'].items() if v['valid']}
    base=per['generation']
    assert len(base)==scope['target_defects']
    eligible=[b for b,r in base.items() if r['ranks']]
    assert len(eligible)==scope['repairable']
    assert sum(len(r['ranks']) for r in base.values())==scope['known_positive']
    for row in table('ranking.csv'):
        name=row['method'];g=per[name]
        assert set(g)==set(base)
        assert all(g[k]['n']==base[k]['n'] and len(g[k]['ranks'])==len(base[k]['ranks']) for k in base)
        assert sum(int(r['n']) for r in g.values())==scope['candidates']
        assert sum(int(r['support']) for r in g.values())==int(row['support'])
        if eligible:assert math.isclose(sum(g[b]['rr'] for b in eligible)/len(eligible),float(row['MRR']))
        for k in [1,5,10,20]:
            assert sum(g[b]['ranks'][0]<=k for b in eligible)==int(row['Top'+str(k)])
        for t in ['180','600','1800']:
            assert sum(int(r['hit'+t]) for r in g.values())==int(row['replay'+t])
        if row['dev95_K']:
            k=int(row['dev95_K'])
            assert int(row['dev95_test_kept'])==sum(v<=k for r in g.values() for v in r['ranks'])
            assert int(row['dev95_test_selected'])==sum(min(k,int(r['n'])) for r in g.values())
    for row in table('paired.csv'):
        a,b=row['comparison'].split('__minus__')
        diff=[per[a][i]['rr']-per[b][i]['rr'] for i in eligible]
        assert math.isclose(sum(diff)/len(diff),float(row['delta_mrr']),abs_tol=1e-12)
        assert sum(v>0 for v in diff)==int(row['wins'])
        assert sum(v<0 for v in diff)==int(row['losses'])
    print('Verified',len(per),'valid methods across',len(base),'defects including',len(eligible),'with known correct patches.')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path,default=Path(__file__).parent/'results',nargs='?')
    check(parser.parse_args().directory)
