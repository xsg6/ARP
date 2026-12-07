import json,pathlib,subprocess,time,os
root=pathlib.Path('/home/keyan/TYY/thesis-experiments/prefix-mask-20261207')
while not (root/'training-exit.json').exists():time.sleep(15)
if json.loads((root/'training-exit.json').read_text())['returncode']!=0:raise RuntimeError('Training failed; evaluation withheld')
env=dict(os.environ,PYTHONPATH=str(root/'code')+':/home/keyan/TYY/thesis-experiments/optimization-20261207/code',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
with (root/'evaluation.log').open('w') as log:
 result=subprocess.run(['/home/keyan/TYY/.venv/bin/python',str(root/'code/prefix_mask_evaluate.py'),str(root.parent)],env=env,stdout=log,stderr=subprocess.STDOUT)
(root/'evaluation-exit.json').write_text(json.dumps({'returncode':result.returncode,'ended_unix':time.time()})+'\n')
