"""Exercise the actual validation supervisor with a sleeping Java descendant."""
from pilot_validation import *

folder=ROOT/'deadline-probe';folder.mkdir(exist_ok=True)
(folder/'DeadlineProbe.java').write_text('public class DeadlineProbe { public static void main(String[] args) throws Exception { Thread.sleep(10000); } }\n')
subprocess.run(['javac',str(folder/'DeadlineProbe.java')],check=True)
launcher=folder/'probe.sh'
launcher.write_text('#!/bin/bash\necho $$ > '+str(folder/'child.pid')+'\nexec java -cp '+str(folder)+' DeadlineProbe\n')
launcher.chmod(0o700)
item=dict(id='probe',project='probe',bug='1',regions=[],executable=str(launcher),harness='deadline_probe')
result=supervise(item,'deadline-probe',1.,variant='b')
child=int((folder/'child.pid').read_text())
path=Path(f'/proc/{child}/stat')
state=path.read_text().split(') ',1)[1].split()[0] if path.exists() else 'gone'
passed=result['status']=='budget_timeout' and result['supervisor_seconds']<1.5 and state in ('gone','Z')
save(ROOT/'deadline-probe.json',dict(passed=passed,java_child_pid=child,java_child_state=state,result=result))
assert passed
print(json.dumps(dict(deadline_probe_passed=True,seconds=result['supervisor_seconds'],child_state=state)))
