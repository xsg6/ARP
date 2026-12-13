from launch import *
def adopt(key,output):
    folder=HERE/'logs'
    running=folder/(key+'.status.json')
    if (folder/(key+'.done.json')).exists():return
    if running.exists():
        d=read(running);process=Path('/proc')/str(d['pid'])
        while True:
            try:
                if (process/'cwd').resolve()!=HERE or d['command'][0] not in (process/'cmdline').read_bytes().decode():break
            except OSError:break
            time.sleep(5)
        if output.exists() and len(read(output))==5484:
            d.update(verified_at=now(),success_by_artifact=True)
            save(folder/(key+'.done.json'),d)
            record('recovered_artifacts',job=key,initial_pid=d['pid'])
            return
    if key=='retrieve':task(key,['retrieve.py'],3500)
    else:task(key,['entropy.py','historical'],6500)
if __name__=='__main__':
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as pool:
        jobs=[pool.submit(adopt,'retrieve',HERE/'historical/apostle_top5.json'),
              pool.submit(adopt,'entropy-historical',HERE/'historical/entropy.json'),
              pool.submit(task,'validation',['validation.py'],6600)]
        for job in jobs:job.result()
