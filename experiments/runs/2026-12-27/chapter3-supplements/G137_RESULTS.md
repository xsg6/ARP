# 第三章 G137　同一 Qwen 生成器下的补丁来源与评价覆盖

2026 年 12 月 29 日。按[登记方案](G137_PLAN.md)复查 Sadnan Nafis 的 [G1 公开实验](https://arxiv.org/abs/2611.23287)。**488 个分配缺陷中，486 个可还原原方法，31 个含参考匹配类，24 个的首位命中可能因排序而改变，9 个的前五命中可能改变。** 这批记录适合做同生成模型的补充对照。其缺陷与已有 Defects4J 批次重合，统计时逐批报告。

![候选类、证据与可比较的缺陷数](G137_FIGURE.svg)

## 一　候选来自哪里

[G1 协议](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/protocols/PROTOCOL_G1_FRESH_CAMPAIGN.md)用 Qwen2.5-Coder-7B-Instruct 读取有缺陷的方法，要求生成完整方法。按[运行元数据](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/results/g1/generation_meta.json)，量化为 4 位 NF4，计算精度为 BF16，温度 0.8，核采样参数 0.95，每个缺陷 10 次。批次与本文使用的生成模型同名，采用单独的提示和采样配置。外部作者完成生成与测试，本次独立还原数据与证据。

- 原始输出共 4,880 项。4,808 项提取自 Java 代码块，其余 72 项按完整输出截取。按缺陷内完整输出及截取文本分别去重，两个总数均为 2,646。缺原方法的两项共 20 次生成，18 个不同文本，包含全部两条空输出。它们保留在分配统计中。35 项触及最大输出额度设置上限 2,048 个标记，档案未提供每条的停止原因，不能从上限推算实际截断数。
- 486 项可用输入对应 4,860 次生成、2,628 个不同候选文本。按作者[解析缓存](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/results/g1/parser_cache.tsv)和[归并规则](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/analysis_tools/v4/g1_pools.py)，语法树相同的候选归为一类，未解析项按原文本保留。共 1,904 类，其中 1,639 类可解析，265 类使用原文本。76 个缺陷只有一类。每个文本均有[自然度](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/results/g1/naturalness.jsonl)和 [CodeT5 相似度](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/results/g1/codet5_similarity.jsonl)。
- 依[输入构造](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/lib/build_validation_contract_step1.py)逐项核对 14 份[上游归档](https://github.com/ASSERT-KTH/repairllama/tree/b7e22bf1632d6df9a718f2498a5cf29a39ba7d87/results/3_martin)。379 个缺陷有多份原方法。按移除空白后的长度及上下文标识依序确定输入，488 个编号、原文、上下文标识和生成次序全部吻合。对同一原方法，仅取唯一对应的上游修复。与 [G122](G122_RESULTS.md) 采用的[提交相比](https://github.com/ASSERT-KTH/repairllama/compare/b7e22bf1632d6df9a718f2498a5cf29a39ba7d87...cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f)，两项新增文件均为仓库元数据，14 份上游结果逐个核验 Git 对象一致。

## 二　标签与判据

|依据|候选类|解释|
|---|---:|---|
|参考匹配|31|去首尾空白后文本相同或语法树相同|
|无改动|340|语法树与原方法相同|
|编译命令失败两次|473|对照可编译，另可将此项改作未知进行敏感性复核|
|触发测试失败|836|具备有效对照的触发测试失败|
|触发测试通过|136|语义未决，保留为未知|
|其他运行证据不足|73|缺少可用触发测试、对照、重复、定位或一致证据|
|未直接执行的其他类|15|保留为未知|

共 60 个文本命中参考，13 个与参考文本相同，58 个与参考语法树相同，有交集。按 [G123 的保留字面量和运算符的词元检查](G123_COMMENTS.md)，61 个文本与参考词元一致，其中 2 个没有上述参考匹配。后两项保持原判据。11 个文本存在词法保留条件，未用于严格词元推断。两项参考文本在解析缓存中缺少对应条目，这两项的 20 次输出全部解析失败，且均与参考文本不同，参考匹配类数不受影响。

根据作者[执行口径](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/analysis_tools/v4/g1_analysis.py)，逐一核查 545 份作业记录、1,518 个实际执行的类代表及其最早采样位置。运行覆盖 409 个缺陷，主比较 299 类，其余 1,219 类，作者记录分别累计约 4.63、15.40 容器小时。候选类经过选择，执行失败比例不外推到全体。按该证据层，1,649 类归入负向，224 类未决，涉及 100 个缺陷。63 个缺陷至少有一项通过触发测试，其中 50 个没有参考匹配。触发测试通过只用于行为分析。这里只重建 G-E0 和 G-E1，未将另行生成测试的推断写入标签。

## 三　可比较的范围

31 个缺陷各含一个参考匹配类。其中 18 个还含已知负向类，14 个还含未决类，两组可以重叠。只有 24 个缺陷能改变首位命中，另 7 个只有一个候选类。在前五预算下，至少 22 个缺陷无论如何排序都会命中。所有 31 个均属于 [G122](G122_RESULTS.md) 已有结果的 480 个缺陷内，余下 8 个缺陷在这批新增记录中没有参考匹配。旧名册外含参考匹配的缺陷为 12 个。项目划分、生成批次和可评价缺陷分开报告。

两种实现按原始样本和按候选类分别复核了 488 次身份对应、全部 2,628 条双基线分数、每条来源位置、1,518 条执行证据及 24 个汇总面板。原始生成记录按 Git 版 LF 换行和发布清单 CRLF 换行分别验算，后者与[作者清单](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/SHA256SUMS.json)完全一致。复算仅使用公开的数据和方法说明。

数据署名为 Sadnan Nafis，[G1 复现包](https://github.com/SNaf1/decided-or-open/blob/8622f9ed3de1d4081f007ea9ccb7b3cb3d59c90f/README.md)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本页为独立重组、计算与中文图示。上游材料遵循各自条款。见[汇总与核验参数](G137_SUMMARY.json)和[矢量图](G137_FIGURE.svg)。
