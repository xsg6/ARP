import pathlib,subprocess,time
base=pathlib.Path('/home/keyan/TYY/thesis-experiments')
roots=[base/'live-e2e-20261207',base/'live-e2e-repairable-20261207']
previous={};last={}
while True:
 for n in roots:
  count=len(list((n/'jobs').glob('*.json')))
  done=(n/'complete.json').exists()
  if count and (count-previous.get(n,0)>=10 or done and previous.get(n,0)!=count):
   with (n/'analysis-progress.log').open('a') as log:
    p=subprocess.run(['/home/keyan/TYY/.venv/bin/python',str(roots[0]/'analysis-code/live_e2e_analyze.py'),str(n),str(base/'redesign-20261207')],stdout=log,stderr=subprocess.STDOUT)
   if p.returncode==0:previous[n]=count
 if all((n/'complete.json').exists() for n in roots):break
 time.sleep(30)
