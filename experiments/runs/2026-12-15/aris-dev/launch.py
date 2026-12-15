"""Single active development runner. Each completed cohort is a restart point."""
from devloop import *
import sklearn
def main():
    p0=argparse.ArgumentParser()
    p0.add_argument('stage',choices=['sanity','all'])
    args=p0.parse_args()
    assert __debug__ and not os.environ.get('CUDA_VISIBLE_DEVICES')
    guard=(A/'driver.lock').open('a')
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    smoke=args.stage=='sanity'
    dest=A/('sanity' if smoke else 'round1')
    dest.mkdir(exist_ok=True)
    config=dict(run='run_20261215_fc5c5cac',seeds=list(c.SEEDS),fit_seed=20261213,bootstrap_seed=SEED,budgets=BUDGETS,arms=ARMS,
                version=dict(python=sys.version.split()[0],torch=str(p.torch.__version__),numpy=np.__version__,sklearn=sklearn.__version__),
                files={n:c.sha(A/n) for n in ('devloop.py','launch.py','refine-logs/EXPERIMENT_PLAN.md')},
                sources={n:c.sha(D/n) for n in ('policy.py','historical.jsonl','evaluate.py','light.joblib','frozen.json')})
    config=json.loads(json.dumps(config))
    if not smoke:
        assert c.read(A/'sanity'/'complete.json')['config']==config
    if (dest/'config.json').exists() and not smoke:
        assert c.read(dest/'config.json')==config, 'Use a new output directory for revised code'
    def status(stage,**kw):
        c.save(dest/'status.json',dict(stage=stage,utc=c.now(),pid=os.getpid(),**kw))
    try:
        c.save(dest/'config.json',config)
        status('preflight');sanity()
        engine=training();result={}
        for tag in TAGS:
            status('running',tag=tag,completed=list(result))
            if not smoke and (dest/(tag+'.json')).exists():
                r=c.read(dest/(tag+'.json'))
                assert len(c.lines(dest/(tag+'.trace.jsonl')))==r['n']*len(ARMS)*len(BUDGETS)
            else:r=evaluate(tag,engine,dest,smoke)
            result[tag]=r
        if not smoke:assert [v['known_repairable'] for v in result.values()]==[23,8,0]
        c.save(dest/'complete.json',dict(utc=c.now(),config=config,smoke=smoke,cohorts={k:{m:v[m] for m in ('n','candidates','known_repairable','fit_validation_window_matches')} for k,v in result.items()}))
        status('complete');print(c.now(),'complete',args.stage,flush=True)
    except Exception:
        status('failed',error=traceback.format_exc()[-1100:]);raise
if __name__=='__main__':main()
