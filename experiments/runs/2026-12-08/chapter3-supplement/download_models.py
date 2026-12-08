from common import *
import concurrent.futures,urllib.request,urllib.parse,time,shutil
MODELS=Path('/home/keyan/TYY/models')
def download(repo):
 name=repo.split('/')[-1];metadata=read(ROOT/'source'/(name+'-modelscope.json'))
 assert metadata['Code']==200
 root=MODELS/name;root.mkdir(exist_ok=True);records=[]
 files=[r for r in metadata['Data']['Files'] if (r['Path'].endswith(('.safetensors','.json','.txt')) or r['Path']=='LICENSE') and not r['Path'].startswith('pytorch_model')]
 for row in files:
  relative=Path(row['Path']);target=(root/relative).resolve();assert target.is_relative_to(root.resolve())
  target.parent.mkdir(parents=True,exist_ok=True);expected=row['Sha256'];size=row['Size'];start=time.monotonic()
  if target.exists() and target.stat().st_size==size and sha(target)==expected:
   records.append(dict(name=row['Path'],bytes=size,sha256=expected,cached=True));continue
  temp=target.with_suffix(target.suffix+'.partial');url='https://modelscope.cn/models/'+repo+'/resolve/master/'+urllib.parse.quote(row['Path'])
  for attempt in range(4):
   try:
    offset=temp.stat().st_size if temp.exists() else 0
    if offset==size and sha(temp)==expected:
     temp.replace(target);break
    request=urllib.request.Request(url,headers={'Range':f'bytes={offset}-'} if offset else {})
    with urllib.request.urlopen(request,timeout=60) as response:
     mode='ab' if offset and response.status==206 else 'wb'
     with temp.open(mode) as stream:
      total=offset if mode=='ab' else 0;last=0
      while True:
       chunk=response.read(8*1024**2)
       if not chunk:break
       stream.write(chunk);total+=len(chunk)
       if total-last>=128*1024**2:
        save(ROOT/'logs'/(name+'-download-progress.json'),dict(file=row['Path'],bytes=total,expected_bytes=size,attempt=attempt,utc=utc()));last=total
    assert temp.stat().st_size==size,'download size mismatch'
    if sha(temp)!=expected:
     temp.replace(temp.with_suffix('.hash_mismatch_'+str(attempt)));raise ValueError('download checksum mismatch')
    temp.replace(target);break
   except Exception as e:
    save(ROOT/'logs'/(name+'-download-incident.json'),dict(file=row['Path'],attempt=attempt,error=repr(e),utc=utc()))
    if attempt==3:raise
  records.append(dict(name=row['Path'],bytes=size,sha256=expected,seconds=time.monotonic()-start,source_file_revision=row.get('Revision')))
  print(json.dumps(dict(model=name,file=row['Path'],verified=True)),flush=True)
 save(root/'download-manifest.json',dict(endpoint='https://modelscope.cn/models/'+repo+'/resolve/master',files=[[r['name'],r['bytes'],r['sha256']] for r in records],source='Content pinned by the frozen per-file ModelScope SHA256 manifest'))
 save(ROOT/'logs'/(name+'-download-complete.json'),dict(passed=True,model=str(root),files=records,utc=utc()))
 return name
verify_frozen()
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
 result=list(executor.map(download,['Qwen/Qwen2.5-Coder-1.5B-Instruct','deepseek-ai/deepseek-coder-6.7b-instruct']))
save(ROOT/'downloads-complete.json',dict(models=result,verified=True,utc=utc()))
