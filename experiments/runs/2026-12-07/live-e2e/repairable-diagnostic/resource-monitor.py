import json,os,pathlib,subprocess,time
n=pathlib.Path('/home/keyan/TYY/thesis-experiments/live-e2e-repairable-20261207')
while True:
 r={'unix_time':time.time(),'load':os.getloadavg(),'gpu':subprocess.run(['nvidia-smi','-i','1','--query-gpu=index,memory.used,memory.free,utilization.gpu,utilization.memory,temperature.gpu','--format=csv,noheader'],capture_output=True,text=True).stdout.strip(),'completed_jobs':len(list((n/'jobs').glob('*.json')))}
 with (n/'resource-monitor.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
 if (n/'complete.json').exists():break
 time.sleep(15)
