"""Rebuild the development-only summary from public files."""
from pathlib import Path
import json,sys,hashlib
D=Path(__file__).resolve().parent
Q=Path(sys.argv[1])
read=lambda f:json.loads(f.read_bytes())
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
trial=read(Q/'paired.json')
end=read(Q/'end.json')
audit=read(D/'checks.json')
assert audit['seal']==end and end['paired']==sha(Q/'paired.json')
assert end['seal']==sha(Q/'manifest.json') and end['jobs']==505
assert sum(audit['source_status'].values())==505
checks=audit['coverage']
lines=['# 生成结果格式修正的开发集对照','',
 '2026 年 12 月 24 日。固定 70 个开发缺陷。Qwen2.5-Coder-7B-Instruct 与 DeepSeek-Coder-6.7B-Instruct 分别沿用原先 3,400 和 3,250 次生成，保留未生成的缺陷。原始候选共 2,773 项。对 540 项修改进行单层转义处理或移除上下文回显，复用相同修改的验证记录，将其中 505 个新版本重新编译并验证。修正后在每个缺陷和模型内部重新去重。全测通过且匹配参考修复的缺陷覆盖为预先指定的主要观察值。','',
 '|生成来源|处理|去重候选|编译失败|编译失败率|全测通过|全测通过且参考匹配|',
 '|---|---|---:|---:|---:|---:|---:|']
for name in ['Qwen','DeepSeek']:
 for attr,title in [('before','原始'),('after','修正')]:
  a=trial[name][attr]
  assert sum(v for k,v in a.items() if k.startswith('status_'))==a['n']
  lines.append('|{}|{}|{}|{}|{:.2%}|{}|{}|'.format(name,title,a['n'],a['status_compile_failed'],a['status_compile_failed']/a['n'],a['passing'],a['reference_match']))
lines+=['','|生成来源|按缺陷统计|修正前|修正后|新增|丢失|未变|','|---|---|---:|---:|---:|---:|---:|']
for name,display in [('Qwen','Qwen'),('DeepSeek','DeepSeek'),('union','两来源并集')]:
 for k,title in [('compiled','至少一项编译成功'),('passing','至少一项全测通过'),('reference_match','至少一项通过且参考匹配')]:
  v=checks[name][k]
  assert v['before']+v['gained']-v['lost']==v['after'] and v['gained']+v['lost']+v['same']==70
  lines.append('|'+display+'|'+title+'|{before}|{after}|{gained}|{lost}|{same}|'.format(**v))
a=checks['union']['reference_match']
lines+=['','两个来源按缺陷取并集，参考匹配覆盖从 {before}/70 变为 {after}/70，新增 {gained} 个，丢失 {lost} 个。'.format(**a),
 '','全测通过但没有正确性证据的修改仍为未知。原始解析失败保留在生成分母内，本轮处理针对成功解析出的候选。开发实验不改变原留出组的统计检验。','',
 '[事先登记](../ch3-quality/PLAN.md) · [原始汇总](../ch3-quality/paired.json) · [独立核验](checks.json) · [核验程序](postcheck.py)']
text='\n'.join(lines)+'\n'
p=D/'FORMAT.md'
if not p.exists():p.write_bytes(text.encode())
assert p.read_bytes()==text.encode()
print(text)
