"""Independent serial cold replay by actual checkout, compilation and testing."""
from shared import *
import live
from analysis14 import paired
def main(name):
    verify()
    ids=read(X/'timing-cohort.json')
    assert set(ids)<={r['id'] for r in subjects() if r['phase']=='independent'}
    records=[]
    for k,items in enumerate(read(X/'blocks.json')):
        if set(items)&set(ids):
            records += [r for r in lines(data(name)/'validated'/f'{k}.jsonl') if r['defect'] in ids]
    actual=X/'timing';dirs(actual,'live-work')
    f=actual/'light.joblib'
    if not f.exists():f.symlink_to(D/'light.joblib')
    assert sha(f)==sha(D/'light.joblib')
    live.NEW=X/'pools';live.ROOT=actual;live.ARMS=['generation','light_cost','gate_multi','gate_cost']
    live.cohort=lambda tag:(records,ids)
    live.run(name,'cold')
    path=actual/'live'/name/'cold';rows=[read(f) for f in (path/'jobs').glob('*.json')]
    assert len(rows)==len(live.ARMS)*len(ids)
    by={m:{r['defect']:r for r in rows if r['arm']==m} for m in live.ARMS}
    comparison={}
    for m in ['generation','light_cost','gate_multi']:
        a=by['gate_cost'];b=by[m]
        comparison['gate_cost-vs-'+m]=dict(all_defects_hit=paired(a,b,'hit'),wall_seconds=paired(a,b,'seconds'),incomplete=sum(a[k]['state']=='incomplete_validation' or b[k]['state']=='incomplete_validation' for k in a))
    save(path/'paired.json',comparison)
    log('wall_complete',model=name,defects=len(ids))
if __name__=='__main__':main(sys.argv[1])
