"""Generate E31 archive tables and interval plot directly from sealed output."""
from pathlib import Path
import csv,io,hashlib,json
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from collections import Counter
D=Path(__file__).resolve().parent
def write(name,text):
 p=D/name
 if not p.exists():
  with p.open('xb') as file:file.write(text.encode('utf8'))
 assert p.read_bytes()==text.encode('utf8')
assert hashlib.sha256((D/'summary.json').read_bytes()).hexdigest()=='3ba0f15c8cf02e3b034a6f299df0fe6814faabc70eb13751d36c6452ebd220f1'
s=json.loads((D/'summary.json').read_bytes());a=s['models'];rows=s['rows']
def num(v):return '不可估' if v is None else f'{v:.2f}'.replace('-','−')
def est(tag,k='compile'):
 z=a[tag];ci=z.get('ci',{}).get(k)
 return num(z['point'][k])+(' ['+', '.join(map(num,ci))+']' if ci else '')
def table(head,rr):
 return '|'+head+'|\n|'+'---|'*(head.count('|')+1)+'\n'+''.join('|'+'|'.join(map(str,r))+'|\n' for r in rr)
fields=['bug','gen','k','origin','n','draws','valid','duplicates','b0_ns','b3_ns','saved','fee','current_pass','known','wrong','unknown','timeout','config_fallback','retained']
items={'compile':'编译失败占比','tests':'测试失败占比','passed':'通过占比','parsed':'解析成功率','duplicate':'重复率'}
e1=['compile_failed','tests_failed','passed','test_timeout']
buf=io.StringIO(newline='');writer=csv.writer(buf,lineterminator='\n')
writer.writerow(fields+['e1_'+k for k in e1]+['fraction_'+k for k in items]+['issues'])
for r in rows:writer.writerow([r[h] for h in fields]+[r['e1'].get(h,0) for h in e1]+[r['metrics'][h] for h in items]+[','.join(r['issues'])])
write('pools.csv',buf.getvalue())
coverage=[];original=[];current=[];burden=[];diagnostics=[]
for k in (10,20,50):
 for g,name in [('qwen','Qwen'),('deepseek','DeepSeek')]:
  z=[r for r in rows if r['gen']==g and r['k']==k];prefix=[k,name]
  assert len(z)==70
  total=lambda field:sum(r[field] for r in z)
  ct=Counter(r['origin'] for r in z)
  coverage.append(prefix+[70-ct['empty'],sum(not r['draws'] for r in z),sum(r['draws']>0 and not r['n'] for r in z),ct['E28'],ct['share10'],ct['E27']])
  ec=sum((Counter(r['e1']) for r in z),Counter())
  original.append(prefix+[total(h) for h in ('draws','valid','duplicates','n')]+[ec[h] for h in e1])
  current.append(prefix+[total(h) for h in ('config_fallback','timeout','current_pass','known','unknown','wrong')]+[sum(r['saved']<0 for r in z)])
  burden.append(prefix+[num(total('b0_ns')/1e9),num(total('b3_ns')/1e9),num(total('saved')),f"{total('fee'):.4f}"])
  diagnostics.extend([r for r in z if r['issues']])
assert len(diagnostics)==2
robust={'main':'全部非空池','new':'仅 E28 新测','equal':'缺陷等权','qwen':'仅 Qwen','deepseek':'仅 DeepSeek','k10':'仅 10 次','k20':'仅 20 次'}
for p in ['Codec','Csv','Gson','JacksonCore']:robust['omit_'+p]='去掉 '+p
rtable=[[t,a[j]['n'],a[j]['bugs'],est(j)] for j,t in robust.items()]
effects=[[label,est('main',f),est('historical',f)] for f,label in items.items()]
pass_rows=[r for r in rows if r['k']<50 and r['e1'].get('passed')]
assert (len(pass_rows),len(set(r['bug'] for r in pass_rows)))==(42,17)
K='#182F40';B='#165C88';T='#006658';C='#586878';L='#C9D5DD';R='#993C19'
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="762" viewBox="0 0 1120 762"><title>E31 生成指标与验证节时的条件关联</title><desc>编译失败占比的主区间跨零。不同来源及档位的系数方向不一致。</desc><rect width="1120" height="762" fill="white"/><g font-family="Microsoft YaHei,Noto Sans CJK SC,sans-serif">']
def text(x,y,v,sz=19,col=K,align='start',wt='normal'):
 svg.append(f'<text x="{x}" y="{y}" font-size="{sz}" fill="{col}" text-anchor="{align}" font-weight="{wt}">{escape(str(v))}</text>')
def line(x,y,w,v,c=L,thick=1):
 svg.append(f'<path d="M{x} {y} L{w} {v}" stroke="{c}" stroke-width="{thick}"/>')
X=lambda v:251+49*(v+7)
def axis(top,bot):
 for j in range(-7,4):
  line(X(j),top,X(j),bot,C if j==0 else L,1.8 if j==0 else 1)
  text(X(j),bot+24,str(j).replace('-','−'),17,C,'middle')
def marks(tag,k,y,t,col,bold):
 q=a[tag];lo,hi=q['ci'][k];v=q['point'][k]
 assert -7<lo<v<hi<3
 text(26,y+7,t,20,col if bold else K,wt='bold' if bold else 'normal')
 line(X(lo),y,X(hi),y,col,3)
 for f in (lo,hi):line(X(f),y-7,X(f),y+7,col,2)
 svg.append(f'<circle cx="{X(v)}" cy="{y}" r="6" stroke="{col}" stroke-width="2" fill="{col if bold else "white"}"/>')
 text(1075,y+7,est(tag,k),19,col,'end',wt='bold' if bold else 'normal')
text(26,40,'比例每高 10 个百分点，整批节约时间的估计差（秒）',26,K,wt='bold')
text(1075,39,'10 次和 20 次档',19,C,'end')
line(25,64,1092,64,K,2)
text(26,100,'(a)  分别拟合五项指标',22,B,wt='bold');text(1075,100,'系数与 95% 区间',19,C,'end')
axis(121,352)
for j,(f,t) in enumerate(items.items()):marks('main',f,145+j*46,t,B if j==0 else C,j==0)
line(25,401,1092,401)
text(26,444,'(b)  编译失败占比在不同样本与权重下的估计',22,T,wt='bold')
axis(463,612)
for j,t in enumerate(['main','new','equal']):marks(t,'compile',489+j*48,robust[t],T,j==0)
text(516,670,'节约时间差（秒）',19,K,'middle')
text(26,709,'正值表示节约更多。区间按项目分层，以缺陷为单位重采样。各模型控制候选数、项目及来源与档位组合。',17,C)
text(26,741,'实心点为预登记主估计。通过占比来自早期执行记录，无法在候选验证前直接观测。',17,R)
v='\n'.join(svg+['</g></svg>'])+'\n';ET.fromstring(v);write('associations.svg',v)
out=f"""# E31　生成质量与候选错误构成能否解释验证节时差异

**目前没有观察到编译失败占比与整批节时之间方向稳定的关联。** 在 10、20 次档的 259 个非空候选池中，控制候选数、项目以及生成器与档位的组合后，E1 编译失败占比每高 10 个百分点，整批平均多节约 0.12 秒，95% 区间为 [−1.48, 1.69] 秒。只看 Qwen 的估计为 +0.76 秒，只看 DeepSeek 为 −0.57 秒。两档单独拟合也出现相反方向，主判据未通过。

补充分析中，E1 通过占比每高 10 个百分点，整批平均少节约 2.72 秒，95% 区间为 [−6.69, −0.32] 秒。259 个非空池中，只有 42 个池、涉及 17 个不同缺陷的 E1 通过占比大于零。这一观察与通过项仍需完整测试、提前终止机会较少的机制相符。通过比例来自历史执行，无法直接用于验证前决策。仅凭这组关联无法确认因果关系或预测新项目的收益。

![节约秒数的条件关联及配对区间](associations.svg)

## 1　主分析和历史参照

每个系数来自一个单独的回归。解释量提高 10 个百分点时，正值表示 B0 减 B3 的节约秒数更多。方括号为按项目分层、以缺陷为单位重采样 5,000 次的 95% 区间。多个补充指标用于描述，未作多重检验校正。

{table('指标|10 与 20 次合并，秒|50 次历史参照，秒',effects)}
编译失败、测试失败和通过占比由 E1 冻结分类与各档去重候选编号确定。测试超时保留在分母中，未并入测试失败。解析成功率和重复率以实际生成次数为分母，重复数为解析成功数减去重候选数。50 次非空池均有 50 次尝试，因此解析成功率与重复率之差恒等于候选数除以 50。控制候选数后，两者历史系数相同。这两项不构成两份独立证据。各项比例反映同一候选池的组成变化，不能相加为总贡献。

同一池的两臂验证路径使用相同的完整清单与轻量顺序。B0 对每个候选独立检出并编译，编译成功后执行完整测试。B3 在编译前加整批语法预检，编译成功后先运行首个触发测试，通过后仍需全测。结果量直接使用两臂墙钟秒数之差，含预检、编译、测试、回退和清理，没有使用候选计数构造节时率或单位候选时间。两臂评分费用相同，在差值中相消。

## 2　编译失败占比的方向检查

{table('范围|非空池|涉及缺陷|秒数差及已登记区间',rtable)}
表内分生成器、分档和去项目结果按计划只报告点估计。主模型每个非空池等权。缺陷等权时，每个有效池按所在缺陷的非空池数倒数加权。控制项包含去重候选数的一次项、二次项，项目固定效应以及生成器与尝试次数的组合固定效应。只取新测按计时来源划分，保留本轮全部超时和回退。来源与档位的点估计方向有别，尚未检验斜率之间的差异。

## 3　覆盖与缺失

{table('次数|来源|非空池|未生成|已生成但空池|新测|共用 10 次|复用 E27',coverage)}
主分析覆盖全部 70 个开发缺陷中的 68 个。两档 280 条来源、缺陷和档位组合中，14 条未生成，7 条有生成但无可用候选。21 个空池验证用时记零，候选错误构成没有分母，保留在 [逐池记录](pools.csv) 中，不进入非空池回归。若有实际生成，解析成功率和重复率照常记录。抽样框仍包含全部 70 个缺陷，同一缺陷的所有生成器、档位和复用路径共同抽取。主分析的 259 个非空池对应 249 对不同计时，其中 E28 新测 246 对、历史复用 3 对。Csv-12 的两个来源与两个档位共用同一对计时，按各自的候选编号、标签和费用计入，随缺陷整组抽取。重复路径不会产生新的独立样本。

### 早期分类与生成质量

{table('次数|来源|生成|解析|重复|去重|编译失败|测试失败|通过|测试超时',original)}
### 验证路径的实测成本

{table('次数|来源|B0 合计秒|B3 合计秒|节约秒|每臂冻结评分费合计秒',burden)}
### 不利记录与正确性证据

{table('次数|来源|配置回退|超时|通过|已知正确|未知|已知错误|变慢池',current)}
DeepSeek 在 20 次档的 JacksonCore-3 候选 3 上发生标准全测超时，B3 的首个触发测试失败。50 次历史档同一候选另有一次超时，原计时及所有费用均保留。早期 E1 的分类与两次计时的事件分别记录。当前两臂完整测试通过和已知正确的候选身份一致。未知与已知错误分别计数。未通过完整测试的候选不计入通过后的正确性分类。

## 4　结论范围

新增统计使用既有开发数据，原始 E28 的两来源联合判据仍未达到。50 次来自历史会话，100 次没有同协议记录。每个新配对的两臂各执行一次，区间仅描述开发缺陷的抽样波动。空池、候选间相关性以及项目构建开销可能影响关联。未引入独立样本或可匹配的传统 APR 生成器，无法将现象归为 LLM 独有优势。固定双预检的整批收益也不能归于语义排序或执行反馈。

[预登记](PLAN.md) · [分析输出](summary.json) · [独立复算](audit.json) · [E28 计时与身份记录](../e28/RESULTS.md)
"""
write('RESULTS.md',out)
print('E31 report, 420 pool rows and vector figure verified')

