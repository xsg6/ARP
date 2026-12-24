# 第三章补充基准 Bears 的名册核查

2026 年 12 月 25 日。按[核查方案](BEARS_SCOPE_PLAN.md)核对了 Bears 的两份官方名册。**当前名册有 118 个编号，按项目名称初筛后，52 个编号分布于 37 个尚未匹配到同名来源的项目。** 这 52 项仍需核对项目身份、代码与训练材料重合、构建和复现条件。新增独立确认样本为 0。

## 两版名册

| 核对项 | [2019 年版](https://github.com/bears-bugs/bears-benchmark/blob/f69ba79793e8dc05888e588660d8e3bb74538d79/scripts/data/bug_id_and_branch_2019.json) | [当前版](https://github.com/bears-bugs/bears-benchmark/blob/f69ba79793e8dc05888e588660d8e3bb74538d79/scripts/data/bug_id_and_branch.json) |
|---|---:|---:|
| 登记编号 | 251 | 118 |
| 不同编号 | 251 | 118 |
| 不同分支 | 251 | 118 |
| 不同项目名称前缀 | 72 | 39 |
| 不能按两个构建号结尾直接解析 | 0 | 2 |
| 核对兼容性后缀后仍无法解析 | 0 | 0 |

当前版全部 118 个编号均见于旧版。116 个编号的分支名称完全相同，另 2 个名称增加了兼容性后缀 `-with-workaround`。初次解析将这两个分支标为异常，核实后仅在提取项目名称时识别该后缀。比较版本及后续检出时保留原始分支名。名称相同也不能保证分支提交不变。

旧版另有 133 个编号。[作者说明](https://github.com/bears-bugs/bears-benchmark/blob/f69ba79793e8dc05888e588660d8e3bb74538d79/README.md#data)提及依赖消失及版本问题。133 是名单差额。本次未对这些编号执行复现测试。后续准入按当前版全体 118 项记录，旧版用于说明版本差异。

## 与已有来源的重叠

比较时保留项目名中的连字符，统一大小写，并对照已有登记的原始名和已知改名。Defects4J 参照 17 个项目，GitBug-Java 参照全部 55 个项目。两类名称命中没有交集。

| 项目名初筛 | 2019 年版编号数 | 当前版编号数 | 当前版项目名数 |
|---|---:|---:|---:|
| 与 Defects4J 的 Jackson Databind 同名 | 26 | 24 | 1 |
| 与 GitBug-Java 的 Traccar 同名 | 42 | 42 | 1 |
| 未匹配到同名来源 | 183 | 52 | 37 |
| 合计 | 251 | 118 | 39 |

[GitBug-Java 项目分布核查](ROSTER_PRECISION.md)发现待准入层的 170 项中有 81 项来自 Traccar。Bears 当前版的 42 个同名项目记录应单列，不能直接作为新的跨项目证据。另 37 个未命中同名来源的项目中，27 个各有 1 项，6 个各有 2 项，3 个各有 3 项，1 个有 4 项。项目名不能区分全部别名、分叉及历史迁移，连字符连接的名称也可能存在归属歧义。

[官方说明](https://github.com/bears-bugs/bears-benchmark/blob/f69ba79793e8dc05888e588660d8e3bb74538d79/README.md#prerequisites)采用 Java 8，并给出 Maven 示例。[基准仓库许可](https://github.com/bears-bugs/bears-benchmark/blob/f69ba79793e8dc05888e588660d8e3bb74538d79/LICENSE)与具体缺陷项目的许可须分别核查。后续还需要固定每个缺陷分支的实际提交，确认借用测试变更的边界，隔离参考修复及测试结果。Bears 单列为历史 Java 基准，不能证明模型未见过相关修复。

## 复算

先按 JSON 解析原始名册并核对版本，另用独立字段提取、从右侧拆分分支名和既有基准名册复算。两次均核对全部编号。原始名册的 Git 文件对象标识与下载内容一致。未检出项目、读取候选或执行测试。两份原始名册及处理程序保留在受控区。

[统计汇总](bears-scope.json) · [复核摘要](bears-scope-check.json) · [固定版本](https://github.com/bears-bugs/bears-benchmark/tree/f69ba79793e8dc05888e588660d8e3bb74538d79)
