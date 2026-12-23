"""E30 tables, paired rows and figure. Standard library."""
import csv,io,json,hashlib
from pathlib import Path
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
D=Path(__file__).resolve().parent
def write(name,s):
 p=D/name
 if not p.exists():
  with p.open('xb') as f:f.write(s.encode())
 assert p.read_bytes()==s.encode()
assert hashlib.sha256((D/'summary.json').read_bytes()).hexdigest()=='c00be4f2b9531c651d28e16b0a379979ea4c7b8b121a346a3f7d02c0a4a3b5d0'
s=json.loads((D/'summary.json').read_bytes());a=s['groups'];allrows=a['all']
G={'qwen':'Qwen','deepseek':'DeepSeek'};K=['10','20','50']
labels=dict(all='全部缺陷',common='两档共同非空',fresh='八臂同会话新测',both10='同档双方非空',both20='同档双方非空',both50='同档双方非空')
def fmt(t):return f'{t:.2f}'.replace('-','−')
def interval(r,k):return fmt(r['point'][k])+' ['+', '.join(map(fmt,r['intervals'][k]))+']'
def table(headers,rows):
 return '|'+headers+'|\n|'+'---|'*(headers.count('|')+1)+'\n'+''.join('|'+'|'.join(map(str,r))+'|\n' for r in rows)
raw=io.StringIO(newline='');w=csv.writer(raw,lineterminator='\n')
w.writerow(['bug','attempts','generator','origin','both_at_level','both_at_10_and_20','fresh_at_10_and_20','n','B0_ns','B3_ns','fee_s','passed','known','unknown','wrong','configuration_fallback','terminal_timeouts','timeout_flags','issues'])
for b,rec in s['rows'].items():
 for k in K:
  for g in G:
   v=rec[g+k]
   w.writerow([b,k,g,v['origin'],*[int(b in s['sets'][tag]) for tag in ['both'+k,'common','fresh']],v['n'],*v['ns'],*[v[h] for h in ['fee','passed','known','unknown','wrong','fallback','timeouts','timeout_flags']],','.join(v['issues'])])
write('pairs.csv',raw.getvalue())
trends=[];cross=[];main=[];margins=[];behavior=[];supply=[]
for k in K:
 cov=s['coverage'][k]
 supply.append([k]+[cov.get(u,0) for u in ('both','qwen_only','deepseek_only','empty')])
 for tag in ['all','both'+k]:
  r=a[tag];name=labels[tag]
  cross.append([k,name,r['n'],*[fmt(r['point'][g+k+'_pct']) for g in G],interval(r,'gap'+k+'_pct'),interval(r,'gap'+k+'_s')])
 for g,title in G.items():
  e=allrows['totals'][g+k];x=e['origins']
  main.append([k,title,e['n'],*[fmt(e[stat]) for stat in ('b0','b3','saved')],fmt(allrows['point'][g+k+'_s']),fmt(allrows['point'][g+k+'_pct']),f"{e['fee']:.4f}",fmt(e['fee_rate'])])
  behavior.append([k,title,' / '.join(str(x.get(y,0)) for y in ['E28','share10','E27']),e['slower'],e['fallback'],e['timeouts'],e['timeout_flags'],e['passed'],e['known'],e['unknown'],e['wrong']])
for tag in ['all','common','fresh']:
 r=a[tag];trends.append([labels[tag],r['n'],*[interval(r,g+'_change_pct') for g in G],interval(r,'gap_change_pct'),interval(r,'gap_change_s')])
 for g,name in G.items():
  m=r['mean_change'][g];margins.append([labels[tag],name,fmt(m['n']),fmt(m['b0']),fmt(m['b3']),interval(r,g+'_change_s')])
B='#18598A';T='#006B5E';K0='#1E3548';G0='#496275';L='#C7D5DF';R='#963F19'
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1140" height="888" viewBox="0 0 1140 888"><title>E30 生成器间的节时率配对差</title><desc>同档节时率以 DeepSeek 较高。10 次到 20 次的增幅差在三个范围的区间均跨零。</desc><rect width="100%" height="100%" fill="white"/><g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']
def tx(x,y,msg,sz=19,col=K0,align='start',bold=False):
 wt='bold' if bold else 'normal'
 svg.append(f'<text x="{x}" y="{y}" font-size="{sz}" text-anchor="{align}" fill="{col}" font-weight="{wt}">{escape(str(msg))}</text>')
def line(x,y,x2,y2,col=L,w=1):
 svg.append(f'<path d="M{x} {y} L{x2} {y2}" stroke="{col}" stroke-width="{w}"/>')
X=lambda u:298+8.4*(u+45)
def axis(y,end):
 for u in range(-40,21,10):
  line(X(u),y,X(u),end,G0 if u==0 else L,1.8 if u==0 else 1)
  tx(X(u),end+27,str(u).replace('-','−'),18,G0,'middle')
def mark(y,group,key,color,openmark=False):
 h=a[group];v=h['point'][key];lo,hi=h['intervals'][key]
 assert -45<lo<=v<=hi<20
 line(X(lo),y,X(hi),y,color,3)
 for j in [lo,hi]:line(X(j),y-7,X(j),y+7,color,2)
 fill='white' if openmark else color
 svg.append(f'<circle cx="{X(v)}" cy="{y}" r="6" stroke="{color}" stroke-width="2.5" fill="{fill}"/>')
 tx(1102,y+7,interval(h,key),19,K0,'end')
tx(26,40,'相同缺陷上的节时率差值',27,K0,bold=True)
tx(1100,40,'Qwen 减 DeepSeek  ·  单位为百分点',20,G0,'end')
line(25,62,1110,62,K0,2)
tx(26,103,'(a)  同一生成次数下的差值',22,B,bold=True);tx(1102,103,'点估计与 95% 区间',18,G0,'end')
axis(124,441)
for i,k in enumerate(K):
 y=151+i*108
 tx(26,y+28,k+' 次',20,K0,bold=True)
 for j,tag in enumerate(('all','both'+k)):
  tx(116,y+j*46+7,('全部' if not j else '双方非空')+f"（{a[tag]['n']}）",18,G0)
  mark(y+j*46,tag,'gap'+k+'_pct',B,bool(j))
 if i<2:line(25,y+77,1110,y+77)
line(25,493,1110,493,K0)
tx(26,534,'(b)  从 10 次到 20 次，两种生成器的节时率增幅之差',22,T,bold=True)
axis(557,716)
for i,tag in enumerate(('all','common','fresh')):
 y=586+51*i
 tx(26,y+7,labels[tag]+f"（{a[tag]['n']}）",19,K0)
 mark(y,tag,'gap_change_pct',T,i>0)
tx(571,778,'差值（百分点）',19,K0,'middle')
tx(26,821,'括号中为缺陷数。横线为分项目配对重采样的 95% 区间。50 次档来自 E27 历史计时。',18,G0)
tx(26,858,'正值表示 Qwen 对应统计量较高。DeepSeek 20 次档有一次标准全测超时，计入所有适用范围。',18,R)
v='\n'.join(svg+['</g></svg>'])+'\n';ET.fromstring(v);write('paired.svg',v)
out=f"""# E30　同一缺陷上的生成规模与验证收益

**在 70 个开发缺陷上，DeepSeek 两个新档位的整批节时率均较高。生成次数从 10 次增加到 20 次时，Qwen 的节时率增幅比 DeepSeek 高 4.81 个百分点，95% 配对区间为 [−4.86, 14.38]。** 区间同时包含两种方向，现有数据无法确定哪种生成器随规模增加获益更多。

E30 对 [E28 计时](../e28/RESULTS.md) 作配对分析。两个来源共享 70 个缺陷，计时和评分沿用原记录。每个来源在每个生成档分别计算标准验证 B0 与双预检 B3 的总时间差，再除以 B0 的总时间。两流程的排序与候选名单保持一致。跨来源按缺陷配对。所有差值按 Qwen 减 DeepSeek 计算，变化量按 20 次减 10 次计算。

![跨来源配对差及变化量](paired.svg)

## 1　增幅差的主分析

下表前两列数值为各来源的节时率增幅，后两列给出对应增幅的跨来源差。比率的单位为百分点，秒数按每缺陷平均。方括号表示配对 95% 区间。每个项目内重采样缺陷，随同一缺陷一起抽取两个来源、两个档位和两种验证流程。共 5,000 次，种子 20261223。

{table('范围|缺陷|Qwen 增幅|DeepSeek 增幅|增幅差（百分点）|每缺陷节约秒数的增量差',trends)}
两档共同非空要求每个缺陷在 10、20 次档的两种来源均有候选。八臂同会话新测进一步要求两来源、两档、两流程均为 E28 当次实测。两组补充结果均取固定交集。逐一留出项目后，增幅差点估计为{'、'.join(p+' '+fmt(t) for p,t in allrows['omit_project'].items())} 个百分点。各点估计同向，三个区间均跨零。

**主判据未通过。** 除区间跨零外，DeepSeek 的 JacksonCore-3 候选 3 在 20 次档标准全测超时，双预检在触发测试时拒绝，两个终态无法逐项确认一致。超时和相关费用全部计入。50 次档另有一次同候选的历史超时。两次事件分属不同会话。

## 2　相同生成次数下的差值

{table('次数|范围|缺陷|Qwen %|DeepSeek %|节时率差（百分点）|每缺陷节约秒数差',cross)}
10 次和 20 次档的节时率差分别为 −22.15 和 −17.34 个百分点。两档的每缺陷节约秒数差区间均跨零。节时率以各自标准流程的合计用时为分母，跨来源的分母和有效候选数不同。50 次档来自 E27 历史会话，未纳入增幅差。100 次缺少同协议数据。分档结果用于描述，不能据此推断生成器本身导致差异。

{table('次数|双方有候选|仅 Qwen|仅 DeepSeek|双方空池',supply)}
空池的执行时间和费用为零，在全体每缺陷均值中保留。逐档双方非空的样本构成可能不同，增幅分析始终使用同一组缺陷。

## 3　实际用时和收费口径

下表含全部缺陷。B0 和 B3 为完整路径实测，单位为秒，含预检、验证、回退和清理。主口径不含生成、评分与落盘。加费口径按每个非空池向两臂各计入相同的冻结评分费。两种口径的绝对节约秒数相同。

{table('次数|来源|候选|B0|B3|总节约|每缺陷节约|节时率 %|每臂评分合计|加费节时率 %',main)}
### 每缺陷从 10 次到 20 次的平均变化

{table('范围|来源|去重候选增量|B0 增量秒|B3 增量秒|节约秒数增量及区间',margins)}
增加生成次数后，两来源的验证总时间均上升。双预检降低了相同档位内相对标准流程的成本。候选数量、构成和标准用时的变化同时存在，无法从本表单独识别某一因素的贡献。

## 4　身份与不利记录

来源分解依次为 E28 新测、共用本轮 10 次档和复用 E27 的非空池数。每档列 B3 更慢的池数、因配置不适用而回退的候选数、B0 全测超时及对应阶段诊断。终态与诊断分别记录，同一事件只计一次。通过、已知正确、未知和已知错误均以通过完整测试的候选为统计对象。

{table('次数|来源|新测 / 共用 / 历史|变慢池|配置回退|超时终态|阶段超时标记|通过|已知正确|未知|已知错误',behavior)}
完整清单通过与已知正确候选身份相同。180 和 600 秒的计时前缀未丢失相应缺陷，但通过候选数仍可能减少。前缀来自回放。E28 记录中，10、20 次档的首次已知正确等待在 Qwen 各有 6/7 个命中缺陷变长，DeepSeek 各有 4/4 个变长。整批节时不能单独说明首次等待缩短。

[逐缺陷表](pairs.csv) · [全部估计](summary.json) · [按原始计时独立复算](audit.json) · [预登记](PLAN.md)。每个新配对的每臂只执行一次。上述区间刻画项目内缺陷重采样的波动，未估计机器负载和重复执行的变异。本轮沿用同一批开发数据，未进行独立确认，未测量传统生成器。后续需在独立样本上核验标准验证超时与触发测试拒绝的判定差异。
"""
write('RESULTS.md',out)
print('paired report and SVG match')

