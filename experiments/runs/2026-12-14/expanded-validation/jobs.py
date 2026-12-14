from shared import *
def placement(large,attempt):
    cards=gpu();reserve=[2700,3500,4500,5000][min(attempt,3)]
    chosen=[]
    if attempt<3:
        visible=[c for c in cards if c['free']>=reserve+1850]
        if attempt>0 and len(visible)>1:visible=visible[1:]+visible[:1]
        for c in visible:
            chosen.append(c)
            if sum(z['free']-reserve for z in chosen)>=(15300 if large else 4500):break
    return dict(cards=cards,chosen=chosen,cuda=','.join(x['uuid'] for x in chosen),reserve=reserve,batch=2 if attempt==0 and chosen else 1)
def task(key,args,large=False,host=False):
    root=X/'logs';root.mkdir(exist_ok=True)
    done=root/(key+'.done.json')
    guard=lock('task-'+key)
    if done.exists():return read(done)
    for attempt in range(4):
        choice=placement(large,attempt) if not host else dict(cuda='',reserve=3000,batch=1)
        env=dict(os.environ,CUDA_VISIBLE_DEVICES=choice['cuda'],DRAW_BATCH=str(choice['batch']),RESERVE_MIB=str(choice['reserve']),BUDGET_RESERVE='3',TOKENIZERS_PARALLELISM='false')
        filename=root/f'{key}-{time.time_ns()}.log'
        t=time.monotonic()
        with filename.open('w') as f:
            p=subprocess.Popen([sys.executable,'-u']+args,cwd=X,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,env=env)
            info=dict(utc=now(),pid=p.pid,attempt=attempt,job=key,log=filename.name,args=args,resource=choice)
            save(root/(key+'.json'),info);log('task_start',job=key,pid=p.pid,gpu=[x['index'] for x in choice.get('chosen',[])])
            rc=p.wait()
        info.update(rc=rc,end=now(),duration=time.monotonic()-t)
        save(filename.with_suffix('.json'),info);save(root/(key+'.json'),info)
        if rc==0:
            save(done,info);log('task_done',job=key,duration=info['duration']);return info
        tail=filename.read_text(errors='replace')[-2300:]
        retry=rc in (-9,137) or any(s in tail.lower() for s in ['cuda','out of memory','cublas','cannot allocate','temporarily unavailable','connection reset'])
        log('task_error',job=key,attempt=attempt,rc=rc,retry=retry,tail=tail[-500:])
        if not retry:break
    raise RuntimeError('Failed: '+key+' see '+str(filename))
if __name__=='__main__':
    for i in [1,0]:task('canary-'+str(i),['generate.py',GEN[i],'canary'],large=True)
