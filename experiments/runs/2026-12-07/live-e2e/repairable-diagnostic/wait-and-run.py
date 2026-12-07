import json,pathlib,subprocess,time
main=pathlib.Path('/home/keyan/TYY/thesis-experiments/live-e2e-20261207')
n=pathlib.Path('/home/keyan/TYY/thesis-experiments/live-e2e-repairable-20261207')
while not (main/'complete.json').exists():
 time.sleep(15)
with (n/'main.log').open('w') as log:
 p=subprocess.Popen(['bash',str(n/'run-main.sh')],stdout=log,stderr=subprocess.STDOUT)
 (n/'main-launch.json').write_text(json.dumps({'pid':p.pid,'started_unix':time.time(),'expected_jobs':180},indent=2)+'\n')
 rc=p.wait()
(n/'launcher-exit.json').write_text(json.dumps({'returncode':rc,'ended_unix':time.time()})+'\n')
