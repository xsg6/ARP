"""Synthetic regression checks against the unchanged production parser.

These checks establish interface consistency, not LLM output compliance or APR
effectiveness. They do not generate proposals for development/test defects.
"""
from pathlib import Path
import datetime,hashlib,json,sys
ROOT=Path(__file__).resolve().parent
PRIOR=ROOT.parent/'generation-pilot-20261208'
sys.path.insert(0,str(PRIOR/'code'))
import pilot_common as prior
import interface_fix as fix

checks=[]
def check(name, predicate):
    assert predicate,name
    checks.append(name)

def item(n=1,insertion=False):
    return dict(id='synthetic',failure='Synthetic specification: replace broken expressions with valid ones.',regions=[
        dict(id=str(i+1),file=f'A{i}.java',start=1,stop=1 if insertion else 2,
             original='' if insertion else 'broken();',context='class A {\nbroken();\n}\n') for i in range(n)])

single=item();insert=item(insertion=True);multi=item(2);many=item(20)
cases=[
 ('single-replacement',single,'```java\nfixed();\n```','parsed'),
 ('single-deletion',single,'```java\n\n```','parsed'),
 ('single-insertion',insert,'{"1":"fixed();"}','parsed'),
 ('multi-replacement-deletion',multi,'{"1":"fixed();","2":""}','parsed'),
 ('twenty-region-map',many,json.dumps({str(i+1):'fixed();' for i in range(20)}),'parsed'),
 ('crlf-java-output',single,'```java\r\nfixed();\r\n```','parsed'),
 ('wrong-region-labels',multi,'{"Region 1":"fixed();","Region 2":""}','invalid_region_map'),
 ('missing-key',multi,'{"1":"fixed();"}','invalid_region_map'),
 ('extra-key',multi,'{"1":"fixed();","2":"","3":""}','invalid_region_map'),
 ('non-string-value',multi,'{"1":1,"2":""}','invalid_region_map'),
 ('non-object',multi,'["fixed();",""]','invalid_region_map'),
 ('invalid-json',multi,'{"1":','invalid_json'),
 ('unchanged-java',single,'```java\nbroken();\n```','no_change'),
 ('nul-java',single,'```java\nfixed();\x00\n```','invalid_nul'),
]
for name,it,raw,expected in cases:
    check(name,prior.full_suite.parse_output(raw,it)[1]==expected)
for name,it in [('single',single),('insertion',insert),('multi',multi),('twenty',many)]:
    base=fix.base_prompt(it,'legacy_resample',prior)
    check(name+'-legacy-unchanged',base==prior.full_suite.repair_prompt(it))
    a=fix.build_prompt(it,'marked_schema_resample',None,prior)
    b=fix.build_prompt(it,'marked_schema_feedback',None,prior)
    check(name+'-common-initial-prompt',a==b)
    if name!='single':
        contract=fix.json_contract(it)
        template=json.loads(contract.split('Output template (placeholders are not Java code):\n')[1])
        check(name+'-exact-template-keys',list(template)==fix.expected_keys(it))
check('single-format-unmodified',fix.json_contract(single)=='')
diagnostic=json.loads(fix.parse_diagnostic(cases[6][2],multi,'invalid_region_map'))
check('explicit-missing-keys',diagnostic['missing_keys']==['1','2'])
check('explicit-extra-keys',diagnostic['extra_keys']==['Region 1','Region 2'])
check('explicit-value-types',json.loads(fix.parse_diagnostic(cases[9][2],multi,'invalid_region_map'))['non_string_value_keys']==['1'])
check('explicit-json-location','column' in json.loads(fix.parse_diagnostic('{',multi,'invalid_json')))
previous=dict(draw=0,raw=cases[6][2],parse_status='invalid_region_map',validation_status=None)
prompt,provenance=fix.build_prompt(multi,'marked_schema_feedback',previous,prior)
check('observed-format-feedback',provenance['feedback_used'] and '"missing_keys": ["1", "2"]' in prompt)
check('resampling-ignores-previous',not fix.build_prompt(multi,'marked_schema_resample',previous,prior)[1]['feedback_used'])
for status in ['passed','candidate_timeout','validation_budget_exhausted','checkout_failed']:
    row=dict(previous,validation_status=status)
    check(status+'-does-not-trigger-feedback',not fix.build_prompt(multi,'marked_schema_feedback',row,prior)[1]['feedback_used'])
compiler=dict(previous,validation_status='compile_failed',diagnostic='actual compiler message')
check('actual-compiler-feedback', 'actual compiler message' in fix.build_prompt(multi,'marked_schema_feedback',compiler,prior)[0])
frozen=json.loads((PRIOR/'frozen-files.json').read_bytes())['files']
available={n:h for n,h in frozen.items() if (PRIOR/n).is_file()}
check('available-prior-frozen-files-unchanged',all(hashlib.sha256((PRIOR/n).read_bytes()).hexdigest()==h for n,h in available.items()))
result=dict(passed=True,checks=len(checks),names=checks,prior_frozen_files_checked=len(available),
    utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    scope='Synthetic parser/contract/provenance checks only; no new model generation or repair-effectiveness result.')
(ROOT/'interface-checks.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
