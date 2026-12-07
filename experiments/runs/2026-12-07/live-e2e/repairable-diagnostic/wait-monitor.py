import pathlib,subprocess,time
n=pathlib.Path('/home/keyan/TYY/thesis-experiments/live-e2e-repairable-20261207')
while not (n/'main-launch.json').exists():time.sleep(15)
with (n/'resource-monitor.log').open('w') as log:
 subprocess.run(['/home/keyan/TYY/.venv/bin/python',str(n/'resource-monitor.py')],stdout=log,stderr=subprocess.STDOUT)
