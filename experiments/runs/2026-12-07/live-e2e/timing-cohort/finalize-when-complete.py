import pathlib,json,os,signal,subprocess,time
base=pathlib.Path('/home/keyan/TYY/thesis-experiments');roots=[base/'live-e2e-20261207',base/'live-e2e-repairable-20261207']
while not all((r/'complete.json').exists() for r in roots):time.sleep(15)
for r in roots:
 subprocess.run(['/home/keyan/TYY/.venv/bin/python',str(roots[0]/'analysis-code/live_e2e_analyze.py'),str(r),str(base/'redesign-20261207')],check=True)
ready=json.loads((roots[0]/'gpu-1-ready.json').read_text());pid=ready['pid'];p=pathlib.Path(f'/proc/{pid}/cmdline')
status='already_stopped'
if p.exists():
 command=p.read_bytes().replace(b'\x00',b' ').decode(errors='replace')
 if str(roots[0]/'code/live_e2e_features.py') not in command:raise RuntimeError('GPU process identity mismatch; not signaling')
 os.kill(pid,signal.SIGTERM);status='sent_SIGTERM_to_owned_service'
(roots[0]/'gpu-release.json').write_text(json.dumps({'pid':pid,'status':status,'unix_time':time.time()})+'\n')
subprocess.run(['/home/keyan/TYY/.venv/bin/python',str(roots[0]/'analysis-code/live_e2e_package.py'),str(base)],check=True)
(roots[0]/'server-finalization-complete.json').write_text(json.dumps({'completed':time.time(),'github_final_sync_pending':True})+'\n')
