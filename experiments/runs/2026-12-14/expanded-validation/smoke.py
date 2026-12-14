"""End-to-end replay smoke test, confined to prior development canaries."""
from shared import *
import shutil
import validate_pool as v,score as s,analysis14 as a
def main():
    root=X/'smoke';root.mkdir(exist_ok=True)
    name=GEN[1]
    b='Gson-2';g=read(X/'canary'/name/'generation'/(b+'.json'))
    assert g['unique']>0
    save(root/'blocks.json',[[b]])
    z=next(r for r in subjects() if r['id']==b)
    def d(n):return root/n
    for mod in [v,s,a]:
        mod.data=d;mod.X=root;mod.subjects=lambda:[z]
    save(d(name)/'generation'/(b+'.json'),g)
    for i in g['ids']:save(d(name)/'spool'/(i+'.json'),read(X/'canary'/name/'spool'/(i+'.json')))
    v.run(name,0);s.run(name,0);a.main(name,'development','validated')
    res=read(root/'results/development'/name/'validated/metrics.json')
    assert len(res['metrics'])==11 and res['n']==g['unique']
    save(X/'smoke-result.json',dict(utc=now(),bug=b,ok=True,candidates=res['n'],arms=len(res['metrics']),status=res['candidate_statuses']))
if __name__=='__main__':main()
