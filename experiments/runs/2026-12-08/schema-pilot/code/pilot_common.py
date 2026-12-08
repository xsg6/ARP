"""Shared immutable input, prompt, and logging helpers for the generation pilot."""
from pathlib import Path
import hashlib, json, os, re, sys, time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'dependencies'))
import full_suite

ARMS=('legacy_resample','marked_schema_resample','marked_schema_feedback')
SEEDS=(11,23)

def read(path):return json.loads(Path(path).read_text())
def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.partial')
    tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n');tmp.replace(path)
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def append(path,value):
    with Path(path).open('a') as f:f.write(json.dumps(value,ensure_ascii=False)+'\n');f.flush()
def utc():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def candidate_id(item,replacements):
    # Preserve the original candidate identity convention for offline label linkage.
    return full_suite.digest(json.dumps([item['id'],replacements],ensure_ascii=True))
def draw_seed(bug,seed,draw):
    return int(digest(f'generation-draw-v1:{bug}:{seed}:{draw}')[:8],16)%2147483647

def context_parts(region):
    context=region['context'];lines=context.splitlines(keepends=True)
    first=min(16,region['start']);last=first+region['stop']-region['start']
    assert '\n'.join(s.rstrip('\r\n') for s in lines[first:last])==region['original']
    start=sum(map(len,lines[:first]));end=sum(map(len,lines[:last]))
    return context[:start],context[start:end],context[end:]

def marked_prompt(item):
    one=len(item['regions'])==1 and bool(item['regions'][0]['original'])
    output=('Return exactly one fenced Java code block containing only the replacement.' if one else
        'Return exactly one JSON object with exactly the listed region-number keys and Java replacement strings as values. Encode newlines within JSON strings as \\n.')
    text=('Repair the localized buggy Java code. '+output+
        ' Do not return the surrounding read-only context. Regions may be partial statements: their replacements must fit the unchanged prefix and suffix. '
        'For a deletion return an empty replacement. For an insertion supply only the code to add at the marked gap. Supply every region.\n')
    for r in item['regions']:
        before,original,after=context_parts(r)
        location=(f'insert between original lines {r["start"]} and {r["start"]+1}' if r['start']==r['stop'] else
                  f'replace original lines {r["start"]+1} through {r["stop"]}')
        text+=f'\nRegion {r["id"]}; file {r["file"]}; {location}.\nRead-only prefix:\n{before}'
        if r['original']:
            text+=f'\n<REPLACE_REGION_{r["id"]}>\n{r["original"]}\n</REPLACE_REGION_{r["id"]}>\n'
        else:text+=f'\n<INSERT_REGION_{r["id"]}_HERE/>\n'
        text+='Read-only suffix:\n'+after+'\n'
    return text+'\nFailing test and diagnostic:\n'+item['failure']

def base_prompt(item,arm):
    return full_suite.repair_prompt(item) if arm=='legacy_resample' else marked_prompt(item)

def build_prompt(item,arm,previous=None):
    base=base_prompt(item,arm)
    if arm!='marked_schema_feedback' or previous is None or previous.get('validation_status')=='passed':
        return base,dict(feedback_used=False)
    status=previous.get('validation_status') or previous['parse_status']
    allowed={'compile_failed','tests_failed','invalid_json','invalid_region_map','expected_complete_java_fence','invalid_nul','no_change'}
    if status not in allowed:return base,dict(feedback_used=False,reason='No completed actionable feedback')
    raw=previous['raw'];diagnostic=previous.get('diagnostic','')
    # Both bounds are fixed before generation; no correct reference or future outcome is available here.
    section=('\n\nPrevious proposal, which did not yield an accepted test-passing repair:\n'+raw[:6000]+
        '\nObserved result: '+status+'\nObserved diagnostic:\n'+diagnostic[:4000]+
        '\nRevise this proposal using the observed error. Keep the same editable regions and output format; do not modify read-only context. Avoid repeating the identical unsuccessful proposal.\n')
    return base+section,dict(feedback_used=True,previous_draw=previous['draw'],previous_status=status,
        previous_candidate_id=previous.get('candidate_id'),raw_feedback_chars=min(len(raw),6000),diagnostic_chars=min(len(diagnostic),4000),
        diagnostic_sha256=digest(diagnostic))

def extract_diagnostic(status,folder):
    folder=Path(folder)
    if status=='compile_failed':
        lines=(folder/'compile.log').read_text(errors='replace').splitlines();indices=[i for i,s in enumerate(lines) if re.search(r':\d+: error:',s)]
        blocks=['\n'.join(lines[max(0,i):i+6]) for i in indices[:6]]
        return '\n\n'.join(blocks)[:4000] if blocks else '\n'.join(lines[-35:])[:4000]
    if status=='tests_failed':
        test=(folder/'test.log').read_text(errors='replace')
        failure=folder/'failing_tests.txt'
        return (test[:1200]+'\n'+(failure.read_text(errors='replace')[:2800] if failure.exists() else ''))[:4000]
    return ''

def implementation_checks():
    region=dict(id='1',file='A.java',start=1,stop=2,original='broken();',context='class A {\nbroken();\n}\n')
    item=dict(id='synthetic',regions=[region],failure='test failure')
    before,original,after=context_parts(region)
    assert before+original+after==region['context']
    marked=marked_prompt(item)
    assert '<REPLACE_REGION_1>' in marked and 'broken();' in marked
    insertion=dict(region,start=1,stop=1,original='')
    # Insertion context includes all original lines and no removed span.
    test=marked_prompt(dict(item,regions=[insertion]))
    assert 'insert between original lines 1 and 2' in test and '<INSERT_REGION_1_HERE/>' in test
    assert build_prompt(item,'marked_schema_feedback')[0]==build_prompt(item,'marked_schema_resample')[0]
    bad=dict(draw=0,raw='bad',parse_status='invalid_json',diagnostic='invalid_json')
    assert build_prompt(item,'marked_schema_feedback',bad)[1]['feedback_used']
    assert not build_prompt(item,'marked_schema_resample',bad)[1]['feedback_used']
    assert full_suite.parse_output('```java\nfixed();\n```',item)==(['fixed();'],'parsed')
    return dict(passed=True,checks=['exact-context-reconstruction','explicit-insertion-gap','common-initial-prompt',
        'selected-previous-only-feedback','independent-resampling-control','unchanged-parser'])

# Prospective four-arm interface module, frozen with this run.
import interface_fix
ARMS=interface_fix.ARMS
def base_prompt(item,arm):
    return interface_fix.base_prompt(item,arm,sys.modules[__name__])
def build_prompt(item,arm,previous=None):
    return interface_fix.build_prompt(item,arm,previous,sys.modules[__name__])
