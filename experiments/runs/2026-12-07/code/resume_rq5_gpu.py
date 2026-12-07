"""Resume archived RQ5 checkpoints with recorded CUDA placement and OOM retries."""
import argparse,datetime,hashlib,json,os,pathlib,shutil,subprocess,time
def sha(path):
    return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
def write(path,value):
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,indent=2)+'\n')
    os.replace(temp,path)
def prepare(source,target,kind,gpu,layers):
    target.mkdir(exist_ok=False)
    for name in ('draws','generation-audit','candidate-spool','jobs'):
        if (source/name).exists():
            shutil.copytree(source/name,target/name)
    for name in ('roster.jsonl','controls','references'):
        (target/name).symlink_to((source/name).resolve())
    (target/'work').mkdir()
    for name in ('generation-settings.json','placement-baseline-check.json'):
        if (source/name).exists(): shutil.copy2(source/name,target/('source-'+name))
    write(target/'migration.json',dict(source=str(source),created=datetime.datetime.now().astimezone().isoformat(),
        source_settings_sha256=sha(source/'generation-settings.json'),placement=kind,gpu=gpu,resident_layers=layers,
        inherited_batches=sum(1 for _ in (target/'draws').glob('*/*.jsonl')),
        inherited_draws=sum(len(f.read_text().splitlines()) for f in (target/'draws').glob('*/*.jsonl'))))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('source',type=pathlib.Path);args=parser.parse_args()
    base=pathlib.Path('/home/keyan/TYY');root=base/'thesis-experiments/rq5-full-injection'
    record=base/'thesis-experiments/revised-experiments-20261207'
    code=record/'code';python=base/'.venv/bin/python';source=args.source
    baseline=root/'baseline';model=base/'models/Qwen2.5-Coder-7B-Instruct'
    env=dict(os.environ,HF_HUB_OFFLINE='1',PYTHONPATH=str(base/'thesis-experiments/full-analysis-code'),
        OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',PYTHONUNBUFFERED='1')
    import fcntl
    with (root/'.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for attempt in range(5):
            if attempt==0:
                gpu,kind,layers='0','cuda-single',0
            else:
                gpus=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free','--format=csv,noheader,nounits'],text=True)
                available=sorted((int(v.split(',')[1]),v.split(',')[0].strip()) for v in gpus.strip().splitlines())
                free,gpu=available[-1]
                kind='cuda-offload' if free>=4000 else 'cpu'
                layers=max(0,4-2*(attempt-1)) if free>=7000 else 0
            target=root/'recovery'/f'injected-gpu0-resume-20261207-{attempt}'
            prepare(source,target,kind,gpu,layers)
            env['CUDA_VISIBLE_DEVICES']=gpu if kind!='cpu' else ''
            write(record/'active-rq5.json',dict(arm=str(target),gpu=env['CUDA_VISIBLE_DEVICES'],placement=kind,attempt=attempt))
            print('Starting',target,kind,'GPU',gpu,'layers',layers,flush=True)
            command=[str(python),'-u',str(code/'full_suite.py'),str(target),'generate',str(model),'--draws','50','--batch-size','5',
                '--max-input-tokens','8192','--seed','11','--adapter',str(root/'adapter.pt'),'--inference-placement',kind,
                '--resident-layers',str(layers),'--verify-baseline',str(baseline)]
            log=target/'generation.log'
            with log.open('x') as stream: status=subprocess.run(command,env=env,stdout=stream,stderr=subprocess.STDOUT).returncode
            if status==0: break
            if not any(s in log.read_text().lower() for s in ('out of memory','cudaerrormemoryallocation')):
                raise RuntimeError(f'Generation exited {status}; see {log}')
            print('OOM recorded. Selecting available GPU and reducing resident weights.',flush=True)
            source=target
        else: raise RuntimeError('All recorded immediate recovery attempts exhausted')
        subprocess.run([str(python),str(code/'full_suite.py'),str(target),'validate','--follow','--workers','8'],env=env,check=True)
        subprocess.run([str(python),str(base/'thesis-experiments/full-analysis-code/full_analysis.py'),str(target),
            str(target/'analysis'),'manifest','--split-seed','57'],env=env,check=True)
        (root/'recovery/fully-validated-arm.txt').write_text(str(target)+'\n')
        (target/'validation-complete.txt').write_text(datetime.datetime.now().astimezone().isoformat()+'\n')
if __name__=='__main__': main()

