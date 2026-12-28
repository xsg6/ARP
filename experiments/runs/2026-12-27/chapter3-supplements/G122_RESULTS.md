# 第三章 G122　RepairLLaMA 完整十候选池的覆盖与标注边界

2026 年 12 月 28 日。在[作者 IR4 × OR2 配置](https://github.com/ASSERT-KTH/repairllama/blob/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f/results/3_martin/evaluation_defects4j_repairllama_ir4_or2_martin.jsonl)中，488 个基准缺陷有 480 个提供候选。4,800 条原始位置经同缺陷字符串去重后保留 4,798 条。**144 个缺陷有至少一条测试通过且带有作者正向匹配标志的候选**，均有其他状态的竞争候选。这个范围可以用于评价同一生成配置下首个已知目标的名次。

> **标注口径修正**　直接查末态字段有 84 个缺陷同时包含正向与未匹配的通过项。作者程序对已有自动匹配的缺陷整组跳过人工分析。未匹配可能只表示默认假值。84 仅为字段共现数，不作为人工确认的正负对照数。以下保留原始清点，进一步的逐阶段复核见 [G124](G124_PLAN.md)。

## 一　生成和状态

[作者论文第 6 页](https://arxiv.org/pdf/2312.15698#page=6)说明使用束搜索，每个缺陷保留 10 个候选。固定[作者版本](https://github.com/ASSERT-KTH/repairllama/tree/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f)中的单个配置，按[外部复现实验所列来源](https://github.com/SOLAR-group/apr-overfitting-benchmark/blob/main/datasets/repairllama/README.md)定位。未应用该复现实验为与传统工具对比而做的缺陷过滤。

| 原始范围 | 候选 | 编译未过 | 编译后测试未过 | 测试通过 | 作者文本标记 | 另有 AST 标记 | 另有语义标记 | 未匹配 | 争议 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 发布顺序 | 4,800 | 1,294 | 2,959 | 547 | 158 | 30 | 32 | 323 | 4 |
| 严格去重 | 4,798 | 1,293 | 2,958 | 547 | 158 | 30 | 32 | 323 | 4 |

后五列互斥，相加为测试通过数。196 个缺陷有通过项。220 条通过项有正向标志，涉及 144 个缺陷。4 条争议来自同一个缺陷。另有 2 个缺陷缺原代码，共 20 条候选，无通过项。名单与提供候选之间缺少的 8 个编号分别来自 Closure 2、Jsoup 4 和 Math 2，均保留在 488 的覆盖分母。原生成序列与评价序列 4,800 个位置的候选字符串一一相符，重复项之间没有标志冲突。

## 二　与旧分区的关系

| 历史六项目分区 | 原名单交集 | 有结果 | 去重候选 | 通过 | 正向标志数 | 含正向标志的缺陷 | 两类末态字段共现缺陷 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 拟合 | 95 | 93 | 929 | 64 | 31 | 20 | 13 |
| 验证 | 29 | 29 | 290 | 16 | 7 | 7 | 3 |
| 旧目标 | 130 | 128 | 1279 | 194 | 78 | 46 | 29 |
| 不在旧名册中 | 234 | 230 | 2300 | 273 | 104 | 71 | 39 |
| 全来源 | 488 | 480 | 4798 | 547 | 220 | 144 | 84 |

旧名册中有 73 个缺陷包含作者正向标志，名册以外还有 71 个。名册外的范围仍需检查项目、候选和其他训练资料的重合。新来源与原七项目主实验分表报告，144 不能加到原 15 或 7 个已知命中缺陷上。

## 三　为什么需要额外核验

[转换脚本](https://github.com/ASSERT-KTH/repairllama/blob/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f/src/patch_analysis/convert_format.py#L85-L120)为普通通过项留下初始假值。[首轮](https://github.com/ASSERT-KTH/repairllama/blob/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f/src/patch_analysis/manual_patch_analysis.py#L165-L188)和[合并步骤](https://github.com/ASSERT-KTH/repairllama/blob/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f/src/patch_analysis/manual_patch_analysis_merge.py#L36-L61)在缺陷已有自动命中时直接跳过该组。[分歧处理](https://github.com/ASSERT-KTH/repairllama/blob/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f/src/patch_analysis/manual_patch_analysis_martin.py#L171-L195)还会检查已有正向语义结果。G122 先按原末态清点的 286 个正向与未匹配的同缺陷配对中，去掉正向自动匹配项后只剩 5 个缺陷的 14 对。两组数字均须按逐条依据再作解释。生成字段还带有工具标记，文本匹配标志与发布字符串相同是两个不同的检查项目。

两条程序分别用直接分组和内存关系表复核全部位置、去重及 23 个总体和交叉范围。原始文件身份、程序摘要及字段交叉数保留在[匿名汇总](G122_FIELDS.json)。归档字段 unmatched 对应普通未匹配的通过项，原始数值保持不变。[原方案](G122_PLAN.md) · [字段规则](G122_RULES.md) · [候选复原](G123_COMMENTS.md) · [判定复核](G124_PLAN.md)
