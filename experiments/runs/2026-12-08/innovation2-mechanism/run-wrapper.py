from pathlib import Path
import subprocess,json,os,time
r=Path('/home/keyan/TYY/thesis-experiments/innovation2-mechanism-20261208')
env=dict(os.environ,OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',PYTHONPATH=str(r/'code')+':/home/keyan/TYY/thesis-experiments/optimization-20261207/code')
with (r/'run.log').open('w') as log:
 result=subprocess.run(['/home/keyan/TYY/.venv/bin/python','-u',str(r/'code/innovation2_mechanism.py'),str(r.parent),str(r)],env=env,stdout=log,stderr=subprocess.STDOUT)
(r/'exit.json').write_text(json.dumps({'returncode':result.returncode,'unix_time':time.time()})+'\n')
