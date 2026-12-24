"""Second pass on local public archives and the preregistered fitting partition only."""
from external import D,archive,hash256,source
from fit_scope import A,load,sha
from collections import Counter
import csv,json,base64,re
def main():
 out=load(D/'fit-scope.json')
 assert out['program']==sha(D/'fit_scope.py')
 assert out['pins']['ranking']['splits.json']==sha(A/'splits.json')
 fit=load(A/'splits.json')['primary']['fit_defects']
 assert len(fit)==len(set(fit))==out['fit_defects']
 s,root=archive('shib.local','Shibboleth')
 assert out['shibboleth_head']==source['Shibboleth'][1]
 shib=[]
 for name in ['info.csv','info-ext.csv']:
  buf=s.read(root+'Data Set/'+name);assert hash256(buf)==out['tables'][name]
  shib.extend([v[1]+'-'+str(int(v[2])) for v in csv.reader(buf.decode().splitlines())])
 assert len(shib)==out['shibboleth_index']['rows']
 n=sum(shib.count(x) for x in fit)
 assert n==out['shibboleth_index']['inside_fit']
 buf=base64.b64decode(load(D/'ccblob.local')['content'])
 assert hash256(buf)==out['compass']==source['ComPass'][2]
 by=[]
 for x in map(json.loads,buf.splitlines()):
  v=x['patch_info'];by.append('%s-%d'%(v['project'],int(v['bug_id'])))
 assert len(by)==out['compass_rows']==2274
 assert sum(by.count(x) for x in fit)==out['compass_fit']
 assert len(set(by)&set(fit))==out['compass_fit_unique_defects']
 z,root=archive('poracle.local','Poracle')
 patchdefects=[]
 for k in z.namelist():
  if re.fullmatch(re.escape(root)+r'configs/[^/]+\.json',k):
   v=json.loads(z.read(k))
   if v['tool'].casefold()!='developer':patchdefects.append(v['project']+'-'+str(int(v['bug_id'])))
 assert len(patchdefects)==458 and len(set(patchdefects))==77
 prior=load(D/'source-audit.json')
 assert len(set(patchdefects)&set(fit))==prior['defects_in_old_split']['fit_defects']==8
 assert out['retained_compass']==out['fit_origins']['public_tool']+out['fit_origins']['public_developer']
 assert out['rows']==sum(out['fit_origins'].values())
 assert all(out['ranking_eligible'][k]==v['candidates'] for k,v in load(A/'training-domain-audit.json')['primary'].items())
 assert sum(out['ranking_primary_head_sizes'].values())==160
 result=dict(program=sha(D/'fit_scope_check.py'),summary=sha(D/'fit-scope.json'),
   comparison='primary fitting partition membership, before tool or candidate deduplication',
   source_totals=[dict(source=k,records=len(v),defects=len(set(v)),fit_records=sum(b in fit for b in v),
       fit_defects=len(set(v)&set(fit))) for k,v in [('Shibboleth',shib),('ComPass',by),('Poracle tools',patchdefects)]],
   new_independent_units=0,new_labels=0)
 f=D/'fit-scope-check.json'
 data=(json.dumps(result,sort_keys=True,indent=2)+'\n').encode()
 if not f.exists():
  with f.open('xb') as out:out.write(data)
 assert f.read_bytes()==data
 print(result['source_totals'])
if __name__=='__main__':main()
