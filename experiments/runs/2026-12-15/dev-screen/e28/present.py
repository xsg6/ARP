"""Regenerate E28 tables and vector plots from the immutable summary. Stdlib."""
import json,csv,io,hashlib
from pathlib import Path
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
D=Path(__file__).resolve().parent
assert hashlib.sha256((D/'summary.json').read_bytes()).hexdigest()=='fc0198b1c2504a5bfa3fa6ae43b84b9f3fd33f7a029cb902addf296441bccaaf'
s=json.loads((D/'summary.json').read_bytes())
def save(name,data):
 p=D/name;b=data.encode()
 if p.exists():assert p.read_bytes()==b,name
 else:
  with p.open('xb') as f:f.write(b)
fmt=lambda v:f'{v:.2f}'
ci=lambda v:'['+', '.join(map(fmt,v))+']'
def tab(head,rows):
 return '|'+head+'|\n|'+'---|'*(head.count('|')+1)+'\n'+''.join('|'+'|'.join(map(str,r))+'|\n' for r in rows)
def rowsets():
 for g,name in [('qwen','Qwen'),('deepseek','DeepSeek')]:
  for k in ('10','20','50'):
   a=s['summary'][g]['levels'][k]
   yield g,name,k,a,a['B0'],a['B3'],[r[k] for r in s['rows'][g].values() if r[k]['n']]
rows=list(rowsets()); arms=('B0','B3')
raw,tot,new,quality,first,caps,checks,delta=[],[],[],[],[],[],[],[]
csvfile=io.StringIO(newline='');cw=csv.writer(csvfile,lineterminator='\n')
cw.writerow('generator,attempt_limit,bug,origin,arm,unique,wall_s,frozen_fee_s,full_starts,passed,known,unknown,wrong,first_with_fee_s,first_known_with_fee_s,issues'.split(','))
for g,name,k,a,b,t,r in rows:
 x=s['counts'][g][k];o=x['origins'];p=[name,k]
 raw.append(p+[x['draws'],x['parsed'],x['draws']-x['parsed'],x['parsed']-x['unique'],x['unique']]+[o.get(i,0) for i in ['empty','E28','share10','E27']])
 tot.append(p+list(map(fmt,[b['wall'],t['wall'],a['saved_seconds']]))+[ci(a['seconds_ci']),fmt(a['saved_pct']),ci(a['pct_ci']),f"{a['slower']}/{len(r)}"])
 if k!='50':
  z=a['new_only']
  new.append(p+[z['defects']]+list(map(fmt,[z['B0']['wall'],z['B3']['wall'],z['saved_seconds'],z['saved_pct']]))+[z['issues']])
 checks.append(p+[b['full_tests'],t['full_tests'],t['syntax']['reject'],t['syntax']['configuration'],t['terminal'].get('probe_failed',0),t['terminal'].get('tests_failed',0),b['terminal'].get('full_timeout',0)])
 quality.append(p+[f"{b[h]['candidates']}/{b[h]['defects']}" for h in ['passed','known','unknown','wrong']]+[f"{b['fee']:.4f}",fmt(b['total']),fmt(t['total'])])
 def pair(f):return ' → '.join(fmt(f(e)) for e in (b,t))
 for target,desc in [('first','首次通过'),('correct','首次已知正确')]:
  slow=sum(u['B3'][target]>u['B0'][target] for u in r if u['B0'][target]!=None)
  first.append(p+[desc,b[target]['n'],pair(lambda e:e[target+'_path']['mean']),pair(lambda e:e[target]['mean']),pair(lambda e:e[target]['cap600']),slow])
 for c in ('180','600'):
  vals=[]
  for field in ('passed','known'):
   vals+=[' → '.join(str(sum(len(u[m]['caps'][c][field]) for u in r)) for m in arms),' → '.join(str(a[m]['caps'][c][field]) for m in arms)]
  caps.append(p+[c]+vals)
 for bug,y in sorted(s['rows'][g].items()):
  v=y[k]
  for m in arms:
   u=v.get(m,{})
   cw.writerow([g,k,bug,v['origin'],m,v['n'],u.get('wall',0),u.get('fee',0),u.get('complete_tests',0)]+[len(u.get(h,[])) for h in ['passed','known','unknown','wrong']]+[u.get('first'),u.get('correct'),','.join(v['issues'])])
 if k=='10':
  h=s['summary'][g];delta.append([name,fmt(h['change_pp']),ci(h['change_ci']),h['fresh_n'],fmt(h['fresh_pp'])]+[fmt(h['drop_project'][b]) for b in ('Codec','Csv','Gson','JacksonCore')]+['满足' if h['supports'] else '未满足'])
save('pools.csv',csvfile.getvalue())
K='#182B3C';B='#175993';T='#006D62';R='#99401E';G='#536775';L='#CDDBE4'
def plot(file,title,desc,height):
 global svg
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 {height}" width="1060" height="{height}"><title>{title}</title><desc>{desc}</desc><rect width="100%" height="100%" fill="white"/><g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="{K}">']
 def finish():
  v='\n'.join(svg+['</g></svg>'])+'\n';ET.fromstring(v);save(file,v)
 return finish
def tx(x,y,t,sz=19,col=K,anch='start',wt='normal'):
 svg.append(f'<text x="{x}" y="{y}" font-size="{sz}" fill="{col}" text-anchor="{anch}" font-weight="{wt}">{escape(str(t))}</text>')
def ln(x,y,z,h,col=L,w=1):
 svg.append(f'<path d="M{x} {y} L{z} {h}" stroke="{col}" stroke-width="{w}" fill="none"/>')
def pt(x,y,col,hollow=False,r=6):
 svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" stroke="{col}" stroke-width="2.5" fill="{"white" if hollow else col}"/>')
def whisker(x,y,ci,col):
 lo,hi=map(x,ci);ln(lo,y,hi,y,col,2.5)
 for val in [lo,hi]:ln(val,y-6,val,y+6,col,2)
end=plot('savings.svg','各生成档的节时率与跨档差值','点为整批总量之比，线段为配对 95% 区间。50 次为历史参照。',671)
tx(24,36,'(a)  双预检相对标准验证的整批节时率（%）',23,K,wt='bold')
tx(1024,36,'每个来源 70 个开发缺陷',18,G,'end')
x=lambda a:235+a*8.5
for a in range(0,61,10):
 ln(x(a),61,x(a),354);tx(x(a),381,a,17,G,'middle')
for i,(_,name,k,v,b,t,r) in enumerate(rows):
 y=86+45*i+14*(i//3);col=[B,T][i//3]
 if i%3==0:tx(24,y+51,name,20,col,wt='bold')
 tx(201,y+6,k+' 次',18,K,'end')
 whisker(x,y,v['pct_ci'],col);pt(x(v['saved_pct']),y,col,k=='50')
 tx(1027,y+6,fmt(v['saved_pct'])+'  '+ci(v['pct_ci']),18,K,'end')
ln(24,205,1030,205);ln(24,403,1030,403,K)
tx(24,444,'(b)  20 次减 10 次的节时率差（百分点）',23,K,wt='bold')
x=lambda a:235+a*25.5
for a in range(0,21,5):
 ln(x(a),464,x(a),562);tx(x(a),588,a,17,G,'middle')
for j,(g,name) in enumerate([('qwen','Qwen'),('deepseek','DeepSeek')]):
 q=s['summary'][g];y=486+j*51;col=[B,T][j]
 tx(24,y+6,name,20,col,wt='bold');whisker(x,y,q['change_ci'],col);pt(x(q['change_pp']),y,col)
 tx(1027,y+6,fmt(q['change_pp'])+'  '+ci(q['change_ci']),18,K,'end')
tx(24,621,'横线为分项目配对重采样的 95% 区间。空心点为 E27 历史参照，10、20 次含相同清单复用。',17,G)
tx(24,652,'DeepSeek 在 20 次档出现一次标准全测超时，未满足预登记的逐项核验要求。',17,R)
end()
end=plot('wait.svg','首次已知正确补丁的等待','均值按命中缺陷计算，变慢数按逐缺陷差值统计。',442)
tx(24,36,'首次已知正确补丁的平均等待（秒）',23,K,wt='bold')
for a,t,h in [(643,'标准验证',True),(829,'双预检',False)]:pt(a,29,B,h);tx(a+15,36,t,18)
tx(24,83,'来源与档位',18,G);tx(879,83,'标准 → 双预检',18,G,'end');tx(1029,83,'变慢 / 命中',18,G,'end')
x=lambda a:231+25.3*(a-15)
for a in [15,18,21,24,27,30]:
 ln(x(a),96,x(a),326);tx(x(a),354,a,17,G,'middle')
for i,(_,name,k,v,b,t,r) in enumerate([u for u in rows if u[2]!='50']):
 y=123+56*i
 a,c=[o['correct']['mean'] for o in (b,t)]
 tx(24,y+7,name,19,K);tx(192,y+7,k+' 次',18,K,'end')
 ln(x(a),y,x(c),y,B,2.5);pt(x(a),y,B,True);pt(x(c),y,B)
 tx(879,y+7,fmt(a)+' → '+fmt(c),18,K,'end')
 tx(1006,y+7,str(sum(u['B3']['correct']>u['B0']['correct'] for u in r if u['B0']['correct']!=None))+' / '+str(b['correct']['n']),19,R,'end')
ln(24,208,1030,208);tx(24,395,'每次计入冻结评分费，均值仅覆盖命中缺陷。变慢数按同一缺陷的配对差值统计。',17,G)
tx(24,426,'Qwen 20 次档的条件均值略降，但 7 个命中缺陷中有 6 个等待更久。',17,G)
end()
text=f"""# E28　生成规模与多阶段验证的实测结果

2026 年 12 月 23 日 10 时 28 分 16 秒至 15 时 48 分 44 秒（北京时间）。单会话、246 对、492 份新计时、4,080 次处理，运行中断 0 次。四个开发项目共 70 个缺陷，两种生成器在相同缺陷上评价。无独立测试，未改正式实验与论文。

**从 10 次增加到 20 次，Qwen 的节时率提高 10.40 个百分点，DeepSeek 提高 5.60 个百分点。只有 Qwen 满足预登记的全部条件。** DeepSeek 在一次标准全测中超时，无法确认对应的触发测试拒绝与标准流程的判定相符。两来源联合假设未通过。两种规模下的累计验证时间随规模增加，节时率提高指相对同档标准验证的用时降幅扩大。

![节时率及配对差](savings.svg)

## 1　候选覆盖与计时来源

按原始生成序号取前缀再解析去重。每个档位各含 70 个缺陷。相同缺陷、来源、档位的两个验证流程使用相同的完整清单和顺序。50 次档为 E27 历史参照。100 次档缺少同协议真实生成记录。

{tab('来源|次数|实际生成|解析成功|未解析|重复|去重|空池|新计时对|共用10次|沿用E27',raw)}
前两档共 280 个来源、缺陷和档位组合。21 个空池记零验证时间，保留在覆盖和截尾分母中。7 个组合复用 E27，6 个复用本轮 10 次档。供方和接收方的匿名编号按顺序映射，采用接收方的标签与冻结评分费。Csv-12 的 Qwen 两档均使用 DeepSeek 历史清单，供方 [1, 0] 映射到 [3, 2]。原始内容一致性由服务器封存前检查，匿名包可核对映射及汇总摘要。复用路径不构成独立重复。

## 2　完整清单的验证用时

B0 逐项检出、编译并全测。B3 增加整批语法预检，编译成功后先运行首个触发测试。触发测试通过的候选仍需全测。两臂均含清理及失败开销。节时率为合计节约秒数除以 B0 合计秒数。主表仅含验证路径实测，不计生成、评分及落盘。变慢分母为非空池。

{tab('来源|次数|B0 秒|B3 秒|节约秒|95% 区间（秒）|节时率 %|95% 区间（%）|变慢池',tot)}
历史 DeepSeek 50 次档按纯验证路径计算为 47.89%。按 E27 的口径给两臂各加相同的冻结评分费后为 47.88%。两者使用同一批原始计时。

### 10 次与 20 次的配对比较

按项目分层，以缺陷为单位配对重采样 5,000 次，种子 20261223，区间取第 125 和 4,875 个有序值。先计算每档的总量之比，再在同一抽样内相减。下表除样本数外均为百分点。纯新配对要求同一缺陷两档四臂均为本轮同会话新计时。去掉项目仅按预登记作稳定性检查。

{tab('来源|差值|95% 区间|纯新对数|纯新差值|去 Codec|去 Csv|去 Gson|去 JacksonCore|判据',delta)}
DeepSeek 的区间下限接近零。去掉 JacksonCore 后增幅降到 0.82 个百分点。每对只测一次，跨会话的 50 次结果单列。上述统计无法确定其他模型、项目或更大规模的变化。

### 各档只计新实测的子集

{tab('来源|次数|新对数|B0 秒|B3 秒|节约秒|节时率 %|异常池',new)}
## 3　验证阶段与未通过的判据

{tab('来源|次数|B0 全测启动|B3 全测启动|语法拒绝|配置回退|触发拒绝|触发通过后全测失败|B0 全测超时',checks)}
配置不适用的候选回退到常规编译，保留全部开销。全测启动次数包含超时。DeepSeek 的 JacksonCore-3 候选 3 在本轮 20 次档的 [B0](jobs/134_B0.json) 总处理 180.006 秒，其中全测 172.926 秒，超过单候选期限。[B3](jobs/134_B3.json) 在首个触发测试确认失败。历史 50 次档 [E27 B0](../e27/jobs/097_B0.json) 的同一候选另有一次超时。两个会话各一次，全测超时与触发失败不能视为等价。汇总中的状态、期限、超时和不一致四条诊断在每档各指向一次事件。无删除、补测或替换。

## 4　完整清单的命中与等待

两臂的通过及已知正确候选身份逐项一致。表中身份计数为候选数 / 相应缺陷数，仅统计当前全测通过项。已知正确另需 E1 已确认，未知单列。下表时间在主表基础上加冻结评分费，非空池计一次，同对同价。50 次采用 E27 的历史费用。

{tab('来源|次数|通过|已知正确|未知|已知错误|每臂冻结费合计秒|B0 加费秒|B3 加费秒',quality)}
![首次已知正确的条件均值和变慢数](wait.svg)

以下箭头均由 B0 指向 B3。条件均值只含命中缺陷。600 秒截尾均值以全部 70 个缺陷为分母，计入冻结费，未命中和超出期限均记 600 秒。变慢列是逐缺陷比较后等待更长的个数。两个新档中，Qwen 每档各有 6/7 个命中缺陷的首次已知正确等待增加，DeepSeek 各有 4/4 个。整批节时与首次等待的方向可以不同。

{tab('来源|次数|事件|命中缺陷|纯路径条件均秒|加费条件均秒|加费截尾均秒|变慢数',first)}
## 5　计时前缀

按评分费加候选返回时间截取完整执行轨迹。180、600 秒均为回放前缀，未实际提前停止。两档预算下通过和已知正确缺陷均未丢失。候选数量仍会变化，例如 Qwen 10 次档 180 秒内的通过候选由 29 项降至 28 项，覆盖仍为 15 个缺陷。

{tab('来源|次数|秒|通过候选|通过缺陷|已知正确候选|已知正确缺陷',caps)}
[逐池数据](pools.csv)保留所有空池。逐候选身份、异常及阶段用时见 [summary.json](summary.json) 和 [独立复算](audit.json)。本轮固定轻量排序，仅检验验证流程与生成规模的关系。没有比较语义自适应、反馈调度或传统生成器。
"""
save('RESULTS.md',text)
print('verified tables, 840 pool-arm rows and 2 figures')

