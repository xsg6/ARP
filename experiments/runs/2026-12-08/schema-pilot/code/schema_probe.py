"""Execution/length and descriptive synthetic format checks before the cohort."""
from pilot_run import *
def run():
    p=read(ROOT/'protocol.json');g=Generator(p,'probe');records=[]
    try:
        short=g.generate('probe-short','Return exactly one fenced Java block containing a method that returns its integer argument.',17,32)
        long=g.generate('probe-long','Review the following read-only Java comments.\n'+('// context marker example\n'*2500)+'\nReturn only the Java expression 1 + 1.',17,16)
        for name,n,insertion in [('replace',1,False),('insert',1,True),('multi',2,False),('twenty',20,False)]:
            item=dict(id='synthetic-'+name,failure='Synthetic format task: each proposed replacement must be the Java statement ok();.',regions=[
                dict(id=str(i+1),file=f'A{i}.java',start=1,stop=1 if insertion else 2,original='' if insertion else 'bad();',context='class A {\nbad();\n}\n') for i in range(n)])
            prompt=base_prompt(item,'marked_schema_resample');r=g.generate('probe-format-'+name,prompt,17,512)
            replacements,status=full_suite.parse_output(r['raw'],item)
            records.append(dict(name=name,execution_ok=r['ok'],parse_status=status,input_tokens=r.get('input_tokens'),generated_tokens=r.get('generated_tokens')))
        passed=short['ok'] and long['ok'] and all(r['execution_ok'] for r in records)
        save(ROOT/'model-format-probe.json',dict(execution_passed=passed,records=records,accepted=sum(r['parse_status']=='parsed' for r in records),scope='Synthetic format compliance only, not selected-defect generation or repair efficacy; no prompt tuning from outcomes.'))
        save(ROOT/'model-probe.json',dict(passed=passed,short_input_tokens=short['input_tokens'],long_input_tokens=long['input_tokens'],long_peak_allocated_bytes=long.get('peak_allocated_bytes'),scope='Synthetic execution/format probes before main; outputs retained.'))
        assert passed
    finally:g.release()
if __name__=='__main__':run()
