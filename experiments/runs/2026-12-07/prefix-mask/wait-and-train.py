import pathlib,subprocess,json,os,time
n=pathlib.Path('/home/keyan/TYY/thesis-experiments/prefix-mask-20261207');live=pathlib.Path('/home/keyan/TYY/thesis-experiments/live-e2e-20261207')
while not (live/'server-finalization-complete.json').exists():time.sleep(15)
raw=subprocess.run(['nvidia-smi','--query-gpu=index,memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout
available=[tuple(map(int,line.split(','))) for line in raw.strip().splitlines()]
gpu,free=max(available,key=lambda pair:pair[1])
if free<1536:raise RuntimeError('No GPU currently has the small-head memory margin; recover before training')
(n/'launch.json').write_text(json.dumps({'gpu':gpu,'free_mib':free,'started_unix':time.time()},indent=2)+'\n')
with (n/'training.log').open('w') as log:
 p=subprocess.Popen(['bash',str(n/'train.sh')],stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,CUDA_VISIBLE_DEVICES=str(gpu)))
 (n/'training-pid.json').write_text(json.dumps({'pid':p.pid})+'\n')
 rc=p.wait()
(n/'training-exit.json').write_text(json.dumps({'returncode':rc,'ended_unix':time.time()})+'\n')
