"""E34. Original E32 worker and records remain untouched. No prior outcomes used."""
import sys,os,json,hashlib,collections,itertools,time,shutil,re,fcntl,traceback,subprocess
from pathlib import Path
D=Path(__file__).resolve().parent
E=D.parent/'dev-screen-20261215'
Z=E/'e32'
READ=lambda f:json.loads(f.read_bytes())
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
H='69e6b4eef45cc4a98627688e0f6754626db0520258b0b81eeb890ed8b917edec'
CORES=(38,46,44,37)
ARMS=('B0','B3','A')
RUN='e34_20261224_9151ef4a'
def check(x):
 if not x:raise RuntimeError('integrity violation')
check(__debug__ and os.environ['CUDA_VISIBLE_DEVICES']=='' and os.nice(0)==19 and sha(Z/'sealed.json')==H)
base=READ(Z/'sealed.json')
check(all(sha(Z/k)==v for k,v in base['program'].items()))
check(all(sha(Z/k)==v for k,v in base['pins'].items()))
sys.path.insert(0,str(Z))
import run as u
check(u.D==Z)
save=u.save
def pressure():
 if not u.permits():return 'original'
 if (D/'HOLD').exists():return 'operator'
 if shutil.disk_usage(D).free<80*1024**3:return 'storage'
 if int(re.search(r'MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text())[1])<32*1024**2:return 'memory'
 if os.getloadavg()[0]>73:return 'load'
 for name,threshold in [('cpu',20),('io',9),('memory',1)]:
  f=Path('/proc/pressure')/name
  if f.exists() and float(re.search('avg60=([0-9.]+)',f.read_text())[1])>threshold:return name
 return ''
def prep():
 data,seal=u.setup()
 seal['preflight']=sha(Z/'preflight.json')
 check(seal==base)
 lanes={str(k):[] for k in CORES}
 load={str(k):0 for k in CORES}
 order={};groups=collections.defaultdict(list);cnt=collections.Counter();trigger={}
 for b in seal['plan']:
  i=b['index'];bug=b['bug'];project,num=bug.split('-')
  groups[bug].append(i)
  f=u.S.TOOLS/'projects'/project/'trigger_tests'/num
  check(sha(f)==seal['metadata'][bug]['trigger_sha'])
  raw=f.read_text(encoding='utf8',errors='replace')
  names=sorted(set(re.findall(r'^--- ([A-Za-z0-9_.$]+::[A-Za-z0-9_$]+)\s*$',raw,re.M)))
  check(names and names[:1]==data[i][2] and set(names)==set(re.findall(r'^--- (.+)$',raw,re.M)))
  trigger[bug]=len(names)
  data[i]=(data[i][0],data[i][1],names)
  tag=(b['gen'],project)
  order[str(i)]=list(itertools.permutations(ARMS))[cnt[tag]%6]
  cnt[tag]+=1
 cost=lambda ids:sum(seal['plan'][i]['n'] for i in ids)
 for ids in sorted(groups.values(),key=lambda ids:(-cost(ids),ids[0])):
  lane=min(load,key=load.get);lanes[lane].append(ids);load[lane]+=cost(ids)
 for lane in lanes:
  lanes[lane]=[i for seq in sorted(lanes[lane],reverse=True) for i in seq]
  check(len(set(lanes[lane]))==len(lanes[lane]))
 check(sorted(sum(lanes.values(),[]))==list(range(659)) and sum(load.values())==13516)
 check(len({(Path('/sys/devices/system/cpu')/('cpu%d'%i)/'topology/thread_siblings_list').read_text() for i in CORES+(34,35)})==6)
 out=dict(run=RUN,parent=H,lanes=lanes,loads=load,arms={k:list(v) for k,v in order.items()},triggers=trigger,
          files={k:sha(D/k) for k in ['PLAN.md','batch.py','launch.sh']},gpu=False,nice=19,threads=1,
          pools=659,empty=len(seal['empty']),candidate_visits=40548,timings=1977)
 return data,out
def sequence(w,cpu):
 return [(i,m,pos,f'{i:03}_{m}') for i in w['lanes'][str(cpu)] for pos,m in enumerate(w['arms'][str(i)])]
def folder(cpu):return D/'lanes'/str(cpu)
def prefix(w,cpu):
 j=folder(cpu)/'jobs';files=list(j.glob('*.json'))
 seq=sequence(w,cpu)
 check({f.name for f in files}=={k+'.json' for _,_,_,k in seq[:len(files)]})
 check(not any(p.is_symlink() for p in files))
 return len(files)
def task(cpu,data,w):
 os.sched_setaffinity(0,{cpu})
 check(os.sched_getaffinity(0)=={cpu})
 t=folder(cpu);t.mkdir(mode=0o700,parents=True,exist_ok=True)
 lock=(t/'worker.lock').open('a')
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 j=t/'jobs';tmp=t/'scratch';prog=t/'progress.json'
 for p in [j,tmp,t/'incidents']:
  p.mkdir(exist_ok=True,mode=0o700);check(p.resolve()==p)
 check(not any(tmp.iterdir()))
 u.S.SCRATCH=u.T.TMP=tmp
 if prog.exists():
  old=READ(prog)
  if old['phase']=='running' and not (j/(old['key']+'.json')).exists():
   accident=t/'incidents'/(old['key']+'_'+old['session'].replace(':','-')+'.json')
   if not accident.exists():save(accident,dict(old,reason='uncommitted'))
 for f in (t/'incidents').glob('*.json'):
  note=f.with_suffix('.reviewed')
  check(note.exists() and note.read_text().strip()==sha(f))
 session=u.stamp()
 def record(phase,key):
  z=dict(run=RUN,cpu=cpu,session=session,key=key,phase=phase,utc=u.stamp(),pid=os.getpid())
  save(prog,z,True);return z
 seq=sequence(w,cpu)
 done=prefix(w,cpu)
 if (t/'finished.json').exists():
  check(done==len(seq));return
 print('LANE',cpu,os.getpid(),done,len(seq))
 for i,m,pos,key in seq[done:]:
  waited=False
  while True:
   status=pressure()
   if not status:break
   record('wait_'+status,key)
   waited=True;time.sleep(90)
  if waited:session=u.stamp()
  z=record('running',key)
  b=base['plan'][i]
  try:
   check(os.sched_getaffinity(0)=={cpu} and u.T.rank(m)=='light' and u.T.TMP==tmp and u.S.SCRATCH==tmp)
   x=u.T.measure(b,data[i],m)
   check([a['i'] for a in x['rows']]==b['orders']['light'] and x['fee']==b['fee']['light'])
   check(0<x['rows'][-1]['finish_ns']<=x['wall_ns'] and not any(tmp.iterdir()))
   save(j/(key+'.json'),dict(run=RUN,bug=b['bug'],gen=b['gen'],index=i,arm=m,order=pos,cpu=cpu,session=session,**x))
   print('COMMIT',cpu,key,u.stamp())
  except BaseException as ex:
   save(t/'incidents'/(key+'_'+str(time.time_ns())+'.json'),dict(z,reason=type(ex).__name__,frames=[[Path(a.filename).name,a.lineno] for a in traceback.extract_tb(ex.__traceback__)]))
   raise
 check(prefix(w,cpu)==len(seq))
 save(t/'finished.json',dict(cpu=cpu,utc=u.stamp(),seal=sha(D/'sealed.json'),files={f.name:sha(f) for f in sorted(j.glob('*.json'))}))
 record('measured','')
def start(mode):
 check(mode in ('prepare','verify','run'))
 if mode=='prepare':check(not (D/'sealed.json').exists() and not (D/'lanes').exists())
 if mode=='run':check(not (D/'finished.json').exists())
 data,w=prep()
 os.sched_setaffinity(0,{CORES[0]})
 if mode=='prepare':
  import smoke
  check(Path(smoke.__file__).resolve()==Z/'smoke.py')
  result=smoke.check()
  check(u.T.tests('A',['t','u'])==['t','u'] and u.T.tests('B3',['t','u'])==['t'] and u.T.tests('B0',['t','u'])==[])
  check(len({k for cpu in CORES for _,_,_,k in sequence(w,cpu)})==1977)
  check(sum(len(v) for v in w['lanes'].values())==659)
  save(D/'preflight.json',dict(check=result,slots={str(k):len(sequence(w,k)) for k in CORES},loads=w['loads'],visits=40548,
        controls=len(w['triggers']),multi_trigger=sum(n>1 for n in w['triggers'].values()),parent=H,plans=w['files'],utc=u.stamp()))
  w['preflight']=sha(D/'preflight.json')
  save(D/'sealed.json',w)
  print('SEALED',sha(D/'sealed.json'),w['loads'],result)
  return
 w['preflight']=sha(D/'preflight.json')
 check(w==READ(D/'sealed.json'))
 if mode=='verify':
  print('VERIFIED',sha(D/'sealed.json'),[prefix(w,k) for k in CORES]);return
 children={}
 print('START',u.stamp(),sha(D/'sealed.json'),os.getpid())
 for cpu in CORES:
  pid=os.fork()
  if pid==0:
   try:
    task(cpu,data,w);os._exit(0)
   except BaseException:
    traceback.print_exc();os._exit(1)
  children[pid]=cpu
  time.sleep(1.5)
 errors=[]
 while children:
  p,status=os.wait()
  core=children.pop(p)
  if status:errors.append(core);print('INCOMPLETE',core,status)
 check(not errors)
 check(sum(prefix(w,cpu) for cpu in CORES)==1977)
 save(D/'finished.json',dict(seal=sha(D/'sealed.json'),run=RUN,utc=u.stamp(),timings=1977,
      files={str(k):sha(folder(k)/'finished.json') for k in CORES}))
 print('MEASURED',u.stamp())
if __name__=='__main__':
 start(sys.argv[1])
