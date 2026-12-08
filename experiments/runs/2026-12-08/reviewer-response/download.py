from common import *
import urllib.request,urllib.parse
verify()
metadata=read(ROOT/'source/bert-base-uncased-modelscope.json')
folder=MODELS/'bert-base-uncased';folder.mkdir(exist_ok=True)
records=[]
for item in metadata['Data']['Files']:
    name=item['Path']
    if '/' in name or name not in ['config.json','model.safetensors','tokenizer.json','tokenizer_config.json','vocab.txt']:continue
    path=folder/name;size=item['Size'];expected=item['Sha256']
    if path.exists() and path.stat().st_size==size and sha(path)==expected:
        records.append(item);continue
    partial=path.with_suffix(path.suffix+'.partial')
    for attempt in range(4):
        try:
            offset=partial.stat().st_size if partial.exists() else 0
            if offset==size and sha(partial)==expected:partial.replace(path);break
            request=urllib.request.Request('https://modelscope.cn/models/google-bert/bert-base-uncased/resolve/master/'+name,headers={'Range':f'bytes={offset}-'} if offset else {})
            with urllib.request.urlopen(request,timeout=60) as response:
                with partial.open('ab' if offset and response.status==206 else 'wb') as out:
                    while True:
                        data=response.read(8*1024**2)
                        if not data:break
                        out.write(data)
            assert partial.stat().st_size==size and sha(partial)==expected,'Model content does not match frozen manifest'
            partial.replace(path);break
        except Exception as e:
            save(ROOT/'logs/download-incident.json',dict(file=name,attempt=attempt,error=repr(e)))
            if attempt==3:raise
    records.append(item);print(json.dumps(dict(file=name,verified=True)),flush=True)
save(folder/'download-manifest.json',dict(records=records,verified=True))
save(ROOT/'external/bert-download-complete.json',dict(utc=utc(),verified=True))
