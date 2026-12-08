"""Fixed, bounded feedback controls using only completed selected validations.

This is a mechanism study, not a novel or theoretically safe repair algorithm.
"""
import json,math,re
import numpy as np

POLICIES={
    'mean':{},'format':{'format':True},'feedback':{'feedback':True},
    'format_feedback':{'format':True,'feedback':True},
    'format_localcompile':{'format':True,'feedback':True,'local_compile':True},
    'format_testprogress':{'format':True,'feedback':True,'test_progress':True},
    'format_typed':{'format':True,'feedback':True,'local_compile':True,'test_progress':True},
}
def format_flags(patch):
    flags=[]
    if '```' in patch:flags.append('markdown_fence')
    try:
        obj=json.loads(patch)
        if isinstance(obj,dict) and {'file','replacement'}<=set(obj):flags.append('json_patch_wrapper')
    except (ValueError,TypeError):pass
    return flags
def normal_line(line):return re.sub(r'\s+',' ',line.strip())
def patch_lines(patch):return {normal_line(s) for s in patch.splitlines() if normal_line(s)}
def parse_tests(text):
    counts=re.findall(r'Failing tests:\s*(\d+)',text)
    # Class-level initialization failures may have no ::method suffix.
    names=re.findall(r'^\s*-\s+([^\r\n]+)\s*$',text,re.M)
    names=[s.strip() for s in names];count=int(counts[-1]) if counts else None
    complete=count is not None and count==len(names) and len(set(names))==len(names)
    return dict(failure_count=count,failed_test_ids=names,complete=complete,
        method_level=complete and all('::' in n for n in names))
def parse_compile(text,patch):
    lines=text.splitlines();messages=[];anchors=[];own=patch_lines(patch)
    for i,line in enumerate(lines):
        m=re.search(r':\d+: error: (.+)',line)
        if not m:continue
        messages.append(m.group(1))
        if i+2>=len(lines):continue
        source=re.sub(r'^\s*\[javac\]\s?', '',lines[i+1])
        caret=re.sub(r'^\s*\[javac\]\s?', '',lines[i+2]).strip()
        anchor=normal_line(source)
        if caret.startswith('^') and anchor in own and len(anchor)>=8 and re.search(r'[A-Za-z_]',anchor):anchors.append(anchor)
    return dict(compiler_messages=messages,local_error_lines=sorted(set(anchors)))
def test_progress(baseline,observed):
    if not baseline.get('complete') or not baseline.get('method_level') or not observed.get('complete') or not observed.get('method_level'):
        return None
    original=set(baseline['failed_test_ids'])
    if not original:return None
    return bool(original-set(observed['failed_test_ids']))

class FailureScheduler:
    def __init__(self,ids,p,patches,kernel,baseline,policy):
        self.ids=list(map(str,ids));self.index={s:i for i,s in enumerate(self.ids)};self.p=np.asarray(p,dtype=float)
        self.patches=list(patches);self.lines=[patch_lines(s) for s in patches];self.kernel=kernel;self.baseline=baseline
        self.spec=POLICIES[policy];self.available=np.ones(len(ids),dtype=bool);self.last=None
        self.format=np.asarray([bool(format_flags(s)) for s in patches],dtype=float)
        self.compile_penalty=np.zeros(len(ids));self.low_test=np.zeros(len(ids));self.high_test=np.zeros(len(ids))
        self.observations=[]
    def priorities(self):
        score=np.log(np.maximum(self.p,1e-30))
        if self.spec.get('format'):score-=math.log(2)*self.format
        if self.spec.get('feedback'):score+=math.log(2)*(self.high_test-self.low_test-self.compile_penalty)
        return score
    def select(self):
        ids=np.flatnonzero(self.available);scores=self.priorities();i=int(ids[np.argmax(scores[ids])])
        self.available[i]=False;self.last=i
        return self.ids[i],dict(priority=float(scores[i]),format_flag=bool(self.format[i]),
            compile_penalty=float(self.compile_penalty[i]),low_test_penalty=float(self.low_test[i]),high_test_bonus=float(self.high_test[i]),observations=len(self.observations))
    def observe(self,candidate,status,detail):
        i=self.index[candidate];assert i==self.last,'Only the most recently selected completed candidate may be observed'
        record=dict(id=candidate,status=status,quality=None,local_error_lines=[],affected_candidates=0)
        if not self.spec.get('feedback'):return record
        if status=='compile_failed':
            if self.spec.get('local_compile'):
                anchors=set(detail.get('local_error_lines',[]));assert anchors<=self.lines[i]
                vector=np.asarray([bool(anchors&lines) for lines in self.lines],dtype=float)
                record['local_error_lines']=sorted(anchors)
            else:vector=self.kernel[:,i]
            self.compile_penalty=np.maximum(self.compile_penalty,vector);record['affected_candidates']=int(np.sum((vector>0)&self.available))
        elif status=='tests_failed':
            quality=test_progress(self.baseline,detail) if self.spec.get('test_progress') else False
            record['quality']='progress' if quality else ('unknown' if quality is None else 'no_progress')
            if quality:self.high_test=np.maximum(self.high_test,self.kernel[:,i])
            else:self.low_test=np.maximum(self.low_test,self.kernel[:,i])
            record['affected_candidates']=int(np.sum((self.kernel[:,i]>0)&self.available))
        self.observations.append(record);return record

def implementation_checks():
    baseline=parse_tests('Failing tests: 2\n  - A::a\n  - B::b\n')
    assert test_progress(baseline,parse_tests('Failing tests: 1\n  - B::b\n')) is True
    assert test_progress(baseline,parse_tests('Failing tests: 2\n  - A::a\n  - B::b\n')) is False
    assert test_progress(baseline,parse_tests('Failing tests: 1\n  - A\n')) is None
    assert test_progress(baseline,parse_tests('Failing tests: 2\n  - B::b\n')) is None
    patch='return missingName;'
    detail=parse_compile('[javac] /tmp/A.java:9: error: cannot find symbol\n[javac] return missingName;\n[javac]        ^\n',patch)
    assert detail['local_error_lines']==[patch]
    assert not parse_compile('[javac] /tmp/A.java:9: error: cannot find symbol\n[javac] return missingName;\n[javac]        ^\n','return validName;')['local_error_lines']
    s=FailureScheduler(['a','b','c'],[.6,.5,.4],[patch,patch,'return validName;'],np.ones((3,3)),baseline,'format_typed')
    chosen,_=s.select();assert chosen=='a';s.observe(chosen,'compile_failed',detail);assert s.select()[0]=='c'
    try:s.observe('b','compile_failed',detail)
    except AssertionError:pass
    else:raise AssertionError('Unselected observation accepted')
    f=FailureScheduler(['a','b'],[.6,.5],['```java\nx\n```','x'],np.eye(2),baseline,'format')
    assert f.select()[0]=='b' and f.select()[0]=='a','Format handling must reorder without hard pruning'
    return dict(passed=True,checks=['test-progress','unchanged-failures','class-level-unknown','incomplete-list-unknown','diagnostic-locality','observable-only-update','soft-format-demotion'])
