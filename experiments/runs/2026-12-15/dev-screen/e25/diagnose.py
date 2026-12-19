"""E25 post-run checkout diagnostic. No candidate reads or testing."""
from pathlib import Path
import os,sys,stat,shutil,json,tempfile,hashlib,time
from collections import Counter
if not __debug__:raise SystemExit('assertions required')
D=Path(__file__).resolve().parent
assert os.nice(0)>=15 and len(os.sched_getaffinity(0))==1 and os.environ['CUDA_VISIBLE_DEVICES']==''
assert hashlib.sha256((D/'sealed.json').read_bytes()).hexdigest()=='a45f30ede22f116275f69b06b20751692d2826b724f2c623ac6eb5eb877a32ab'
assert hashlib.sha256((D/'finished.json').read_bytes()).hexdigest()=='4945c6b2d65c4d11eaea95c8f467b845d85889f7f353cff6045837b1e7d30850'
sys.path.insert(0,str(D.parent/'e21'))
import stages as S
def counts(repo):
    out=Counter()
    for folder,dirs,files in os.walk(repo,followlinks=False):
        base=Path(folder)
        for name in dirs+files:
            p=base/name;a=p.lstat()
            if stat.S_ISLNK(a.st_mode):out['symlink']+=1
            if stat.S_ISREG(a.st_mode) and a.st_nlink>1:
                parts=p.relative_to(repo).parts
                if parts[:2]==('.git','objects'):out['git_objects']+=1
                elif '.git' in parts:out['git_other']+=1
                else:out['outside_git']+=1
    return dict(out)
def main():
    chosen={}
    for b in S.read(D/'sealed.json')['plan']:
        n=b['bug'];chosen.setdefault(n.split('-')[0],n)
    assert set(chosen)=={'Codec','Csv','Gson','JacksonCore'}
    results={}
    with tempfile.TemporaryDirectory(dir=D,prefix='diag-') as tmp:
        S.SCRATCH=Path(tmp)
        for project,n in chosen.items():
            assert n.split('-')[1].isdigit()
            c=S.read(S.C.NEW/'roster'/(n+'.json'))
            assert c['project']+'-'+c['bug']==n and c['harness']=='2.0.1/java8'
            assert Path(shutil.which(c['executable'],path=S.F.ENV['PATH'])).resolve()==S.exe.resolve()
            with tempfile.TemporaryDirectory(dir=tmp) as work:
                a=S.checkout(c,Path(work),{},time.perf_counter_ns()+120*10**9)
                assert S.normal(a)
                results[n]=counts(Path(work)/'repo')
    print(json.dumps(results,sort_keys=True))
if __name__=='__main__':main()
