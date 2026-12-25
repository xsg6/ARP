# 第三章补充数据核查 · PraPatch 与 Defects4J 的版本对应

2026 年 12 月 25 日。**拟合范围内有 1 个缺陷已因重复被 Defects4J 停用，对应 4 条 PraPatch 记录。** 这 4 条保留在原始分母中，从当前版本的后续应用检查中排除。其余 79 个缺陷对应 485 条记录，所核对的缺陷修订号和修复修订号均相同。新增可评价缺陷为 0。

## 比较范围

[上轮公开名册核查](https://github.com/xsg6/ARP/blob/ee5441b775e66dfeef1d0ffde35fec46ab183f3e/experiments/runs/2026-12-24/aris-priority/PRAPATCH_SCOPE.md)在旧拟合范围与开发范围分别找到了 60 和 20 个与 PraPatch 同编号的缺陷。此次只核对这 80 个缺陷。两个范围的原分配数为 158 和 70。未接触留出集、模型分数或评审判定。

[Yang 等人的论文第 3 节](https://lingming.cs.illinois.edu/publications/fse2023b.pdf#page=3)按 Defects4J V1.2 和 V2.0 区分最初的项目与新增项目。本次依照 [PraPatch 发布版](https://doi.org/10.5281/zenodo.8267827)的来源目录，分别选取 Defects4J 的 [v1.2.0](https://github.com/rjust/defects4j/tree/29d84487b1d3828a4ba7bdd0ed8110099c821883) 和 [v2.0.0](https://github.com/rjust/defects4j/tree/01f13c69425fb8a0db290d12b1d48da1641bf6a9) 为公开比对点，核对本研究固定的 [v2.0.1](https://github.com/rjust/defects4j/tree/a83e47921152721569cb95d6d7b91c4be277d940)。这两个对照点无法确定原作者实际安装的精确提交。

## 版本字段核对

| 范围 | 同编号缺陷 | 公开条目 | 两个修订号均相同的缺陷 | 对应条目 | 本版已停用缺陷 | 对应条目 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 旧拟合 | 60 | 315 | 59 | 311 | 1 | 4 |
| 开发 | 20 | 174 | 20 | 174 | 0 | 0 |
| 合计 | 80 | 489 | 79 | 485 | 1 | 4 |

[旧版的登记说明](https://github.com/rjust/defects4j/blob/29d84487b1d3828a4ba7bdd0ed8110099c821883/framework/core/Vcs.pm#L132-L142)和[现用版的登记说明](https://github.com/rjust/defects4j/blob/a83e47921152721569cb95d6d7b91c4be277d940/framework/core/Vcs.pm#L129-L143)都将项目内缺陷编号、缺陷修订和修复修订分别记录。按项目和十进制编号配对，对两侧修订逐字段比较完整 Git 标识。先按名称直接检索，再以独立构建的条目集合和关系表连接复算。14 份公开版本表的文件内容与各自 Git 对象标识一致。两次核对的缺陷及条目计数一致。

拟合范围有一项出现在旧版的 [Closure 登记表](https://github.com/rjust/defects4j/blob/29d84487b1d3828a4ba7bdd0ed8110099c821883/framework/projects/Closure/commit-db)，现用版的[活跃清单](https://github.com/rjust/defects4j/blob/a83e47921152721569cb95d6d7b91c4be277d940/framework/projects/Closure/active-bugs.csv)未收录。进一步核对[官方停用清单](https://github.com/rjust/defects4j/blob/a83e47921152721569cb95d6d7b91c4be277d940/framework/projects/Closure/deprecated-bugs.csv)，该项自 2.0.0 起因重复停用。按[官方编号说明](https://github.com/rjust/defects4j/blob/a83e47921152721569cb95d6d7b91c4be277d940/README.md#L32-L43)保留原编号，不将它映射到别的缺陷。历史拟合清单与已完成实验不变。

## 后续使用边界

[旧版检出流程](https://github.com/rjust/defects4j/blob/29d84487b1d3828a4ba7bdd0ed8110099c821883/framework/core/Project.pm#L327-L391)和[现用版检出流程](https://github.com/rjust/defects4j/blob/a83e47921152721569cb95d6d7b91c4be277d940/framework/core/Project.pm#L412-L478)都先检出修复版本，再经处理和源码差异还原缺陷版本。修订号相同还不能证明两次检出得到完全相同的文件。GitHub 文件接口无法列出差异文件目录，公开目录接口请求遇到访问限额，文件对象核查另列待办。本轮没有读取或执行任何补丁正文。

485 条为两个修订号一致的公开记录，仍须核对基准差异、源码位置、实际应用、训练重复和标记冲突。[上轮跨来源冲突与待核关系](https://github.com/xsg6/ARP/blob/711bef90b342cec5d7a02fa86e2fd80eb28e54d4/experiments/runs/2026-12-24/aris-priority/PRAPATCH_LINKS.md)继续隔离。这里没有扣减可能重叠的冲突组，也没有把拟合、开发记录纳入独立统计。
