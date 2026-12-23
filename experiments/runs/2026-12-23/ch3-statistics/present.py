"""Generate an offline Chinese report and CSV from the checked tables."""
from pathlib import Path
import json,io,csv,html
D=Path(__file__).resolve().parent
result=json.loads((D/'results.json').read_bytes())
prior=list(csv.DictReader(io.StringIO((D/'heldout.csv').read_text('utf8'))))
a=result['tests']
kind={'auc':'判别 AUC','mrr':'原目标集 MRR','topk':'原目标集 Top-k','lopo':'留一项目 MRR','seconds':'冷启动秒数','coverage':'已知正确缺陷覆盖率'}
names={'A':'全池十位置加权','S':'全池单末位','M':'全池十位置平均','P':'通过集十位置加权','Q':'通过集单末位','F':'全池五位置加权','G':'全池五位置平均','B':'全池二位置加权','C':'全池二位置平均','E':'全池十位置加权（去除 1.5B）','N':'全池十位置加权（去除排序损失）','ComPass':'ComPass 适配','gen':'生成分数'}
scopes={'passing':'通过测试','compilable':'可编译','all_known':'全池已知标签'}
def desc(v):
    if v['family']=='auc':return scopes[v['contrast']]+'｜十位置加权，全池训练 − 通过集训练'
    key,_,k=v['contrast'].partition('@')
    return ('Top-'+k+'｜' if k else '')+' − '.join(names[x] for x in key.split('-'))
def num(x,p=4):
    if x is None:return '—'
    return f'{x:.{p}f}'.rstrip('0').rstrip('.') if x else '0'
def val(x):return '—' if x is None else num(x,6)
def par(a):return '，'.join(f'{x:.4f}' for x in a)
buf=io.StringIO()
w=csv.writer(buf,lineterminator='\n')
w.writerow(['项目','比较（左减右）','配对单位','数量','差值','区间下界','区间上界','双侧p','分组Holm','全47项Holm','正差','持平','负差','单位'])
units={'coverage':'比例差','topk':'比例差','seconds':'秒/缺陷','auc':'AUC 差'}
for v in a:
    f=v['family']
    w.writerow([kind[f],desc(v),'项目' if f=='lopo' else '缺陷',v['n'],v['delta'],*(v['ci'] or ('','')),v['p'],v['holm'],v['holm47'],*v.get('wtl',['','','']),units.get(f,'MRR 差')])
(D/'table-zh.csv').write_bytes(buf.getvalue().encode('utf-8-sig'))
paper=[]
def text(x,y,s,size=17,weight=400,color='#1b3345',anchor='start'):
    paper.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{html.escape(s)}</text>')
def line(x,y,z,t,color='#d8e1e7',width=1):
    paper.append(f'<path d="M{x} {y} L{z} {t}" stroke="{color}" stroke-width="{width}" fill="none"/>')
text(26,34,'第三章  /  配对效应与区间估计',23,700)
text(26,60,'横线表示逐项 95% 配对自助区间。纵线为零差值。各分区横轴单位单独标注。',15,400,'#526a78')
def panel(y,title,rows,scale,marks):
    text(26,y,title,18,700,'#005969')
    text(920,y,'差值 [95% 区间]',16,600,anchor='middle')
    text(1165,y,'组内 Holm p',16,600,anchor='end')
    line(26,y+11,1165,y+11,'#6c8798')
    x=lambda v:385+368*(v-scale[0])/(scale[1]-scale[0])
    bot=y+len(rows)*39+22
    for pos in marks:
        line(x(pos),y+12,x(pos),bot,'#688799' if pos==0 else '#e3ebef',1.7 if pos==0 else 1)
        text(x(pos),bot+20,str(pos),14,400,'#526a78','middle')
    for j,(name,d,lo,hi,p) in enumerate(rows):
        q=y+35+j*39;col='#175c81' if d>=0 else '#994327'
        text(26,q+6,name,16)
        line(x(lo),q,x(hi),q,col,2.6)
        for xx in (lo,hi):line(x(xx),q-5,x(xx),q+5,col,1.7)
        paper.append(f'<circle cx="{x(d)}" cy="{q}" r="5.4" fill="{col}"/>')
        text(920,q+6,f'{d:+.4f}  [{lo:.4f}, {hi:.4f}]',16,400,anchor='middle')
        text(1165,q+6,num(p,5),16,600,anchor='end')
    return bot+58
held=[(q['generator']+'　十位置加权 − 单末位',*[float(q[k]) for k in ('delta','lower95','upper95','holm_primary')]) for q in prior if q['primary']=='1']
def get(f,c,label):
    v=next(v for v in a if v['family']==f and v['contrast']==c)
    return (label,v['delta'],*v['ci'],v['holm'])
y=panel(100,'A　七个留出项目 · 轻量组合，MRR 差',held,[-.12,.18],[-.1,-.05,0,.05,.1,.15])
y=panel(y,'B　原目标集 · 三路融合，MRR 差',[get('mrr',c,d) for c,d in [('A-S','十位置加权 − 单末位'),('M-S','十位置平均 − 单末位'),('A-M','十位置加权 − 十位置平均'),('A-F','十位置加权 − 五位置加权'),('A-E','加入 1.5B 分支'),('A-N','加入排序损失')]],[-.30,.15],[-.3,-.2,-.1,0,.1])
y=panel(y,'C　冷启动 · 相对生成分数的耗时差（秒/缺陷）',[get('seconds',c+'-gen',names[c]) for c in ['A','P','S','ComPass']],[-20,36],[-20,-10,0,10,20,30])
text(26,y-8,'A、B 中正值表示排序改善。C 中正值表示耗时增加。分组校正分别覆盖 2、11、4 项，B 仅展示其中 6 项。',15,400,'#425c6b')
text(26,y+17,'A 按生成器分别有 15 和 7 个可评价缺陷。B 为 23 个缺陷。C 为 197 个缺陷，先在每个缺陷内平均两轮时间。',15,400,'#425c6b')
svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {y+36}" width="1200" height="{y+36}"><rect width="100%" height="100%" fill="white"/><g font-family="Arial,Microsoft YaHei,Noto Sans CJK SC,sans-serif">'+'\n'.join(paper)+'</g></svg>'
(D/'effects.svg').write_bytes(svg.encode())
def tr(values,head=False):
    tag='th' if head else 'td'
    return '<tr>'+''.join('<'+tag+'>'+html.escape(str(v))+'</'+tag+'>' for v in values)+'</tr>'
doc="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>第三章 配对检验</title>
<style>body{color:#1b3345;font:16px/1.75 "Microsoft YaHei",sans-serif;max-width:1190px;margin:auto;padding:2.5vw}h1{font-size:1.8em}h2{color:#075366;font-size:1.25em}small{color:#526a78}svg{width:100%;height:auto}section{overflow:auto;margin:1em 0}table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.5;font-variant-numeric:tabular-nums}td,th{padding:9px;text-align:right;white-space:nowrap;border-bottom:1px solid #dce4ec}td:first-child,th:first-child{text-align:left}th{background:#eff4f6}select{padding:6px;color:#075366;font-size:15px}article{padding:1em 1.4em;border-left:4px solid #075366;background:#f2f6f7}p{margin:.5em 0}@media print{select,label{display:none}table{font-size:10px}tr,svg{break-inside:avoid}tbody tr{display:table-row!important}section{overflow:visible}td,th{white-space:normal}}</style>
<small>2026 年 12 月 23 日　·　Defects4J　·　冻结候选与评分器</small>
<h1>第三章　补丁排序与冷启动成本的显著性检验</h1>
<article><b>七个留出项目的两项主比较均未达到 0.05。</b> 首个已知正确补丁的名次仅在 Qwen 的 5 个缺陷和 DeepSeek 的 2 个缺陷上发生变化。固定这些非平局数，原双侧检验能得到的最小 p 值分别为 0.0625 和 0.50。<p>新增 47 项比较中有 46 项可以计算 p 值。统一校正后，唯一低于 0.05 的是三路全池十位置加权相对生成分数的冷启动耗时增加。每个缺陷多用 19.74 秒，95% 区间为 6.89 至 31.97 秒，校正 p 约为 0.0317。</p></article>
<h2>一、七项目主比较复核</h2>
<section><table>"""+tr(['候选来源','有效缺陷','十位置加权 MRR','单末位 MRR','差值','胜 / 平 / 负','双侧 p','两项 Holm p'],True)
for q in prior:
    if q['primary']=='1':
        doc+=tr([q['generator'],q['eligible'],*[f"{float(q[k]):.4f}" for k in ['left_mrr','right_mrr','delta']], ' / '.join(q[k] for k in ['win','tie','loss']),q['p'],q['holm_primary']])
doc+='</table></section><p>主标签要求测试通过且与参考修改匹配。候选来自相同的 323 个缺陷，两组不合并。去掉 JacksonDatabind 后 Qwen 的差值为 −0.0275，去掉 Jsoup 后 DeepSeek 的差值为 −0.0022。所有项目均保留在主结果中。</p>'+svg
doc+='<h2>二、六个项目的新增检验</h2><p>原目标集和留一项目实验使用既有开发材料。下表是事后比较，分组与统一校正同时给出。结果方向按左侧减右侧。MRR、AUC、覆盖率和命中率越高越好，时间越低越好。Top-k 和覆盖率均为比例差。</p><label>查看分组　<select onchange="for(let row of document.querySelectorAll(&quot;#new tr[data-group]&quot;))row.hidden=!!this.value &amp;&amp; row.dataset.group!==this.value"><option value="">全部 47 项</option>'+''.join(f'<option value="{k}">{v}</option>' for k,v in kind.items())+'</select></label>'
doc+='<section><table id="new"><thead>'+tr(['比较','分组','n','差值','逐项 95% 区间','双侧 p','分组 Holm','47 项 Holm'],True)+'</thead><tbody>'
for f in kind:
    for v in a:
        if v['family']!=f:continue
        line=tr([desc(v),kind[f],v['n'],f"{v['delta']:+.4f}",'['+par(v['ci'])+']' if v['ci'] else '—',val(v['p']),val(v['holm']),val(v['holm47'])])
        doc+=line.replace('<tr>',f'<tr data-group="{f}">')
doc+="""</tbody></table></section><h2>三、统计范围与限制</h2>
<p><b>判别。</b> n 为包含已知标签的缺陷数。通过测试、可编译、完整已知标签的候选数分别为 73、961、4,370。通过测试的 15 个已知负例来自同一个缺陷，AUC 区间只描述 1,000 次重采样中的 644 次有效结果，p 值不可估。其他两项使用逐缺陷删除的标准误和 t 近似。</p>
<p><b>排序。</b> 原目标集 197 个缺陷共 4,493 个候选，未知候选保留名次。23 个缺陷含已知正确候选。MRR 采用缺陷内双侧精确交换，Top-k 和覆盖率采用精确 McNemar。留一项目按 6 个项目等权交换，覆盖 395 个缺陷，41 个可评价。六个项目均为单末位 MRR 较高，Time 仅 1 个可评价缺陷。各折训练数据重叠。</p>
<p><b>成本。</b> 197 个缺陷、5 种方法、2 轮实测共 1,970 项任务，含重试。每个缺陷内先平均再比较，199,999 次配对随机符号翻转。全池十位置加权与生成分数各保留 56/58 个已知正确补丁，双方各有 2 个独有。覆盖 23 与 22 个缺陷，McNemar p = 1。两种方法采用不同的验证上限，冷启动差值衡量整体策略。</p>
<p><b>校正。</b> 新增比较按判别 3、MRR 11、Top-k 22、留一项目 3、冷启动 4、覆盖率 4 项分别校正，另把 47 项放在一起作 Holm 校正。无法估计项占一个名额。横线表示未计算或无法估计。区间是逐项区间，不能替代校正检验。</p></html>"""
(D/'report.html').write_bytes(doc.encode())
